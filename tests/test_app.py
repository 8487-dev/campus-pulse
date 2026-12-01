import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch


class CampusPulseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {"DB_FILE": str(Path(cls.temp.name) / "test.db"),
                                          "SECRET_KEY": "test-only-secret-" + "x" * 32,
                                          "APP_ENV": "test"})
        cls.env.start()
        import app
        cls.module = app
        app.init_db()
        app.app.config.update(TESTING=True)
        app.create_club("club@example.test", "club-test-password", "Test Club")
        app.create_club("other@example.test", "other-test-password", "Other Club")

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        __import__('gc').collect()
        cls.temp.cleanup()

    def csrf(self, client, path):
        client.get(path)
        with client.session_transaction() as s:
            return s["csrf"]

    def post(self, client, path, data, token_path):
        return client.post(path, data={**data, "csrf": self.csrf(client, token_path)})

    def login(self, client, email, password):
        return self.post(client, "/login", {"email": email, "password": password}, "/login")

    def test_booking_checkin_and_ownership(self):
        app = self.module
        club = app.app.test_client()
        self.assertEqual(self.login(club, "club@example.test", "club-test-password").status_code, 302)
        event = self.post(club, "/club/new", {"title": "Workshop", "category": "Tech",
            "venue": "Lab", "starts": (datetime.now()+timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
            "capacity": "1", "description": "Sample event"}, "/club/new")
        self.assertEqual(event.status_code, 302)
        manage = event.headers["Location"]
        eid = int(manage.rsplit("/", 1)[1])
        student = app.app.test_client()
        second = app.app.test_client()
        for client, email in [(student,"student@example.test"), (second,"second@example.test")]:
            self.assertEqual(self.post(client,"/register",{"name":"Student","email":email,"password":"student-test-password"},"/register").status_code,302)
            self.login(client,email,"student-test-password")
        route = f"/events/{eid}"
        self.assertEqual(student.post(route+"/rsvp").status_code,400)
        self.assertEqual(self.post(student,route+"/rsvp",{},route).status_code,302)
        self.assertEqual(self.post(student,route+"/rsvp",{},route).status_code,302)
        self.assertEqual(self.post(second,route+"/rsvp",{},route).status_code,302)
        self.assertEqual(student.get(manage).status_code,403)
        with app.app.app_context():
            rows = app.db().execute("SELECT code FROM rsvps WHERE event_id=?",(eid,)).fetchall()
            self.assertEqual(len(rows),1)
            code = rows[0]["code"]
        other = app.app.test_client()
        self.login(other,"other@example.test","other-test-password")
        self.assertEqual(other.get(manage).status_code,404)
        token = self.csrf(club,manage)
        for expected in (True,False):
            response = club.post(manage+"/checkin",json={"code":code},headers={"X-CSRF":token})
            self.assertEqual(response.get_json()["ok"],expected)
        self.assertEqual(club.get(manage+"/guests.csv").status_code,200)
        self.assertEqual(self.post(student,route+"/cancel",{},"/tickets").status_code,302)
        with app.app.app_context():
            self.assertEqual(app.seats_taken(eid),1)

    def test_club_creation_does_not_replace_account(self):
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.module.create_club("club@example.test", "another-test-password", "Duplicate")
