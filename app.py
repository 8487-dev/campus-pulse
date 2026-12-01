import csv, io, os, secrets, sqlite3, sys
from datetime import datetime
from functools import wraps
from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "pulse.db")
KEY_FILE = os.path.join(BASE, ".secret_key")
CATEGORIES = ["Tech", "Cultural", "Sports", "Workshop", "Social", "Career"]

app = Flask(__name__)
if not os.path.exists(KEY_FILE):
    with open(KEY_FILE, "w") as f:
        f.write(secrets.token_hex(32))
app.config["SECRET_KEY"] = open(KEY_FILE).read().strip()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
  pw TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student');
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, club_id INTEGER NOT NULL REFERENCES users(id),
  title TEXT NOT NULL, category TEXT NOT NULL, venue TEXT NOT NULL,
  starts TEXT NOT NULL, capacity INTEGER NOT NULL, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rsvps(
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id), code TEXT UNIQUE NOT NULL,
  checked_in TEXT, UNIQUE(event_id, user_id));
"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB, isolation_level=None)   # manual transactions
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()

def init_db():
    with sqlite3.connect(DB) as c:
        c.executescript(SCHEMA)

@app.before_request
def load_user():
    g.user = None
    if "uid" in session:
        g.user = db().execute("SELECT * FROM users WHERE id=?", (session["uid"],)).fetchone()

@app.before_request
def csrf_protect():
    if request.method == "POST":
        sent = request.form.get("csrf") or request.headers.get("X-CSRF")
        if not sent or sent != session.get("csrf"):
            abort(400, "Invalid form token. Go back and try again.")

@app.context_processor
def inject():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return dict(csrf=session["csrf"], CATEGORIES=CATEGORIES)

@app.template_filter("pretty")
def pretty(s):
    return datetime.fromisoformat(s).strftime("%a %d %b, %I:%M %p")

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not g.user:
            return redirect(url_for("login"))
        return f(*a, **k)
    return w

def club_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if g.user["role"] != "club":
            abort(403)
        return f(*a, **k)
    return w

def seats_taken(eid):
    return db().execute("SELECT COUNT(*) FROM rsvps WHERE event_id=?", (eid,)).fetchone()[0]

def own_event(eid):
    ev = db().execute("SELECT * FROM events WHERE id=? AND club_id=?", (eid, g.user["id"])).fetchone()
    if not ev:
        abort(404)
    return ev

# ---------- public ----------
@app.route("/")
def home():
    cat, q = request.args.get("category", ""), request.args.get("q", "").strip()
    sql = ["""SELECT e.*, u.name AS club,
              (SELECT COUNT(*) FROM rsvps r WHERE r.event_id=e.id) AS taken
              FROM events e JOIN users u ON u.id=e.club_id WHERE e.starts >= ?"""]
    args = [datetime.now().strftime("%Y-%m-%dT%H:%M")]
    if cat in CATEGORIES:
        sql.append("AND e.category=?"); args.append(cat)
    if q:
        sql.append("AND (e.title LIKE ? OR e.venue LIKE ? OR u.name LIKE ?)"); args += [f"%{q}%"] * 3
    sql.append("ORDER BY e.starts")
    return render_template("home.html", events=db().execute(" ".join(sql), args).fetchall(),
                           f=dict(category=cat, q=q))

@app.route("/events/<int:eid>")
def event(eid):
    ev = db().execute("""SELECT e.*, u.name AS club FROM events e
                         JOIN users u ON u.id=e.club_id WHERE e.id=?""", (eid,)).fetchone()
    if not ev:
        abort(404)
    ticket = None
    if g.user:
        ticket = db().execute("SELECT * FROM rsvps WHERE event_id=? AND user_id=?", (eid, g.user["id"])).fetchone()
    past = ev["starts"] < datetime.now().strftime("%Y-%m-%dT%H:%M")
    return render_template("event.html", ev=ev, taken=seats_taken(eid), ticket=ticket, past=past)

# ---------- auth ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:60]
        email = request.form.get("email", "").strip().lower()[:120]
        pw = request.form.get("password", "")
        if not name or "@" not in email or len(pw) < 8:
            flash("Enter your name, a valid email and a password of at least 8 characters.")
        elif db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            flash("That email is already registered. Sign in instead.")
        else:
            db().execute("INSERT INTO users(name,email,pw) VALUES(?,?,?)", (name, email, generate_password_hash(pw)))
            flash("Account created. Sign in to RSVP.")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=?", (request.form.get("email", "").strip().lower(),)).fetchone()
        if u and check_password_hash(u["pw"], request.form.get("password", "")):
            session.clear()
            session["uid"] = u["id"]
            return redirect(url_for("club_home" if u["role"] == "club" else "tickets"))
        flash("Wrong email or password.")
    return render_template("login.html")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# ---------- student ----------
@app.post("/events/<int:eid>/rsvp")
@login_required
def rsvp(eid):
    if g.user["role"] != "student":
        abort(403)
    c = db()
    c.execute("BEGIN IMMEDIATE")                     # lock so two people can't take the last seat
    ev = c.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
    msg = "Event not found."
    if ev:
        if ev["starts"] < datetime.now().strftime("%Y-%m-%dT%H:%M"):
            msg = "This event has already started."
        elif c.execute("SELECT 1 FROM rsvps WHERE event_id=? AND user_id=?", (eid, g.user["id"])).fetchone():
            msg = "You already have a ticket."
        elif seats_taken(eid) >= ev["capacity"]:
            msg = "Sorry, this event is full."
        else:
            c.execute("INSERT INTO rsvps(event_id,user_id,code) VALUES(?,?,?)",
                      (eid, g.user["id"], secrets.token_urlsafe(9)))
            msg = "You're in! Your ticket is under My tickets."
    c.execute("COMMIT")
    flash(msg)
    return redirect(url_for("event", eid=eid))

@app.post("/events/<int:eid>/cancel")
@login_required
def cancel(eid):
    db().execute("DELETE FROM rsvps WHERE event_id=? AND user_id=? AND checked_in IS NULL", (eid, g.user["id"]))
    flash("Ticket cancelled.")
    return redirect(url_for("tickets"))

@app.route("/tickets")
@login_required
def tickets():
    rows = db().execute("""SELECT r.*, e.title, e.venue, e.starts FROM rsvps r
                           JOIN events e ON e.id=r.event_id WHERE r.user_id=? ORDER BY e.starts""",
                        (g.user["id"],)).fetchall()
    return render_template("tickets.html", rows=rows)

# ---------- club ----------
@app.route("/club")
@club_required
def club_home():
    rows = db().execute("""SELECT e.*, (SELECT COUNT(*) FROM rsvps WHERE event_id=e.id) AS taken,
                           (SELECT COUNT(*) FROM rsvps WHERE event_id=e.id AND checked_in IS NOT NULL) AS came
                           FROM events e WHERE club_id=? ORDER BY starts DESC""", (g.user["id"],)).fetchall()
    return render_template("club.html", rows=rows)

@app.route("/club/new", methods=["GET", "POST"])
@club_required
def new_event():
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in ("title", "category", "venue", "starts", "capacity", "description")}
        try:
            datetime.fromisoformat(f["starts"])
            cap = int(f["capacity"])
            ok = all(f.values()) and f["category"] in CATEGORIES and 1 <= cap <= 5000
        except ValueError:
            ok = False
        if not ok:
            flash("Fill in every field with a valid date and a capacity between 1 and 5000.")
        else:
            cur = db().execute("""INSERT INTO events(club_id,title,category,venue,starts,capacity,description)
                                  VALUES(?,?,?,?,?,?,?)""",
                               (g.user["id"], f["title"][:80], f["category"], f["venue"][:80],
                                f["starts"][:16], cap, f["description"][:1500]))
            flash("Event published.")
            return redirect(url_for("manage", eid=cur.lastrowid))
    return render_template("new_event.html")

@app.route("/club/events/<int:eid>")
@club_required
def manage(eid):
    ev = own_event(eid)
    guests = db().execute("""SELECT r.*, u.name, u.email FROM rsvps r JOIN users u ON u.id=r.user_id
                             WHERE event_id=? ORDER BY u.name""", (eid,)).fetchall()
    return render_template("manage.html", ev=ev, guests=guests)

@app.post("/club/events/<int:eid>/checkin")
@club_required
def checkin(eid):
    own_event(eid)
    code = (request.form.get("code") or (request.get_json(silent=True) or {}).get("code") or "").strip()
    r = db().execute("""SELECT r.*, u.name FROM rsvps r JOIN users u ON u.id=r.user_id
                        WHERE r.event_id=? AND r.code=?""", (eid, code)).fetchone()
    if not r:
        res = dict(ok=False, msg="Invalid ticket for this event.")
    elif r["checked_in"]:
        res = dict(ok=False, msg=f"{r['name']} already checked in at {r['checked_in'][11:16]}.")
    else:
        db().execute("UPDATE rsvps SET checked_in=? WHERE id=?", (datetime.now().isoformat(timespec="seconds"), r["id"]))
        res = dict(ok=True, msg=f"Welcome, {r['name']}! Checked in.")
    if request.is_json:
        return jsonify(res)
    flash(res["msg"])
    return redirect(url_for("manage", eid=eid))

@app.post("/club/events/<int:eid>/delete")
@club_required
def delete_event(eid):
    own_event(eid)
    db().execute("DELETE FROM events WHERE id=?", (eid,))
    flash("Event deleted.")
    return redirect(url_for("club_home"))

@app.route("/club/events/<int:eid>/guests.csv")
@club_required
def guests_csv(eid):
    own_event(eid)
    safe = lambda v: "'" + str(v) if str(v)[:1] in "=+-@" else str(v)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Name", "Email", "Ticket", "Checked in"])
    for r in db().execute("""SELECT u.name, u.email, r.code, r.checked_in FROM rsvps r
                             JOIN users u ON u.id=r.user_id WHERE event_id=? ORDER BY u.name""", (eid,)):
        w.writerow([safe(r["name"]), safe(r["email"]), r["code"], r["checked_in"] or ""])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=event-{eid}-guests.csv"})

# CLI: python app.py makeclub email password "Club name"
if __name__ == "__main__":
    init_db()
    if len(sys.argv) >= 4 and sys.argv[1] == "makeclub":
        name = sys.argv[4] if len(sys.argv) > 4 else "Student Club"
        with sqlite3.connect(DB) as c:
            c.execute("INSERT OR REPLACE INTO users(name,email,pw,role) VALUES(?,?,?, 'club')",
                      (name, sys.argv[2].lower(), generate_password_hash(sys.argv[3])))
        print("Club account ready:", sys.argv[2])
    else:
        app.run(debug=False, port=5000)
