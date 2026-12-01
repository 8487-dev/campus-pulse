# Campus Pulse – Campus Event Management System

Campus Pulse is a small web application for discovering college events and booking seats. Students can reserve a ticket and clubs can manage their event attendance.

## Features

| Students | Club organizers |
| --- | --- |
| Register and sign in | Sign in with a provisioned club account |
| Browse upcoming events and search by event, venue or club | Publish events with date, venue and capacity |
| Reserve one seat per event | View booking and check-in counts |
| View personal QR ticket or ticket code | Check guests in by code or QR scanner |
| Cancel an unused ticket | Download guest CSV and delete own events |

## Technology

Python 3, Flask, SQLite, Jinja HTML templates, CSS and JavaScript. QR images use qrcodejs from a CDN. Browser camera scanning needs a compatible BarcodeDetector implementation, permission and HTTPS or localhost. Manual ticket entry is the fallback.

## Run locally (Windows Git Bash)

```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
python app.py makeclub tech@campus.edu
python app.py
```

Choose a unique club password (at least 16 characters) at the prompt and enter the club name. Create the account once; existing accounts are not replaced. On macOS/Linux activate with `source .venv/bin/activate` instead. Open http://127.0.0.1:5000. Students create their own accounts from Join.

## Project structure

```text
campus-pulse/
  app.py              Flask routes and SQLite schema
  wsgi.py             production entry point
  requirements.txt    Python dependencies
  .env.example        environment variable reference
  static/style.css    application styling
  templates/          HTML pages
  tests/              functional regression tests
  DEPLOYMENT_NOTES.md hosting setup and limitations
```

The local database (`pulse.db`) and local session secret (`.secret_key`) are generated on startup and excluded from Git. Never commit real credentials or database backups.

## Tests

With the environment activated and requirements installed:

```bash
python -m unittest discover -s tests -v
```

## Hosting

See [DEPLOYMENT_NOTES.md](DEPLOYMENT_NOTES.md) for the Gunicorn start command, secret environment variables and persistent storage requirements. A public deployment has not been configured by these source changes.

## Limitations

- SQLite and the development server are intended for a small college demonstration. Use Gunicorn for hosting on Linux and durable storage for actual records.
- Event dates use the server's local time; configure the intended campus timezone before deployment.
- The app has no online payment, email notification, password reset or separate administrator dashboard.
- Login rate limiting, institutional email verification and production monitoring are future improvements.
