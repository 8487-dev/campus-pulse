# Campus Pulse

Campus event hub built with **Python Flask + SQLite**.

- **Clubs** post events with a venue, date and seat limit, see who has booked, check guests in at the door (type the ticket code or scan the QR with the camera), and download the guest list as CSV.
- **Students** browse and search upcoming events, RSVP for a seat, get a personal QR ticket, and cancel if plans change.
- Seats can't be oversold, and each ticket works once. Passwords are hashed, every form has a CSRF token, and clubs can only manage their own events.

## Run locally
```bash
python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python app.py makeclub tech@campus.edu StrongPassword1 "Tech Club"
python app.py                      # http://127.0.0.1:5000
```
Students register on the site. Club accounts are created with `makeclub`.

QR images use the qrcodejs library from cdnjs (needs internet in the browser). Camera scanning uses the browser's BarcodeDetector (Chrome on Android/desktop); other browsers can type the code.
