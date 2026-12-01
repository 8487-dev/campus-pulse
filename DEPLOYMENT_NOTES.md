# Deployment notes

## Render or another Linux Python host

Create a web service connected to this repository. Use `pip install -r requirements.txt` for the build command and `gunicorn --workers 1 --bind 0.0.0.0:$PORT wsgi:app` for the start command. The host must supply PORT. The WSGI entry point initializes the database.

Configure environment variables in the host dashboard, not in Git:

- `APP_ENV=production` enables secure session cookies and requires a secret.
- `SECRET_KEY`: generate a private value with `python -c "import secrets; print(secrets.token_hex(32))"`.
- `CLUB_EMAIL`, `CLUB_PASSWORD` (16+ characters) and `CLUB_NAME`: optional first club setup. An existing club is not overwritten. Use a unique email and password. Keep values private.
- `DB_FILE`: path to the SQLite file, preferably on a durable mounted volume.
- Set the hosting process timezone to the campus timezone (for example Asia/Kolkata) if supported; the application uses local server dates.

`.env.example` is a reference only; no dotenv loader is included. If the host offers only temporary local storage, records can disappear on restart or redeployment. Confirm the host's current persistence options before storing real student data. A path alone does not make storage durable. Back up the database before deploying updates.

## Verify after deploying

1. Sign in as the configured club and publish an upcoming event.
2. Register a student and reserve a seat. Check the QR and manual code.
3. Check in with the club account; retry the same ticket and confirm rejection.
4. Confirm guest CSV, cancellation of unused tickets and event ownership restrictions.
5. Restart the service and confirm that intended durable data remains available.

Camera access depends on HTTPS, browser support and permission. Do not expose guest CSVs, ticket codes or real student data publicly. This application is a college demo and does not yet have login rate limiting or a full production security review.
