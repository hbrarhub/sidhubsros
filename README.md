# Sidhu Brothers Invoice Generator (SQLite + Pixel-Perfect PDF)

This app renders a print-ready PDF to match your Excel invoice template layout, using SQLite (no PostgreSQL).

## Quick start (local)

**Python:** use **Python 3.12 or 3.13**. (Python 3.14 may fail to install ReportLab/Pillow wheels.)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# required
export SECRET_KEY='put-a-long-random-string-here'

# first time only (creates DB + default invoice settings)
flask --app app.app init-db

# run
flask --app app.app run --port 8000
```

Open: http://127.0.0.1:8000

## First-time Setup (NO seeded logins)

1. Visit `/setup`
2. Create the first **Owner** account (only once)
3. Login, then (Owner only) create additional users from **Users** page.

## Roles

- **Owner**: full access (create invoices, settings, users, delete invoices)
- **Accountant**: read-only invoice list + PDF download

## SMTP (optional)

To enable password reset emails, set:

- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USERNAME`
- `SMTP_PASSWORD`
- `SMTP_FROM`
- optional: `SMTP_TLS=1`

If SMTP is missing, the UI will show exactly which variables are missing.

## Resetting / migrating database

If you previously ran older versions and get missing-column or missing-table errors:
- Stop the server
- Delete `instance/app.sqlite`
- Run `flask --app app.app init-db` again
# sidhubsros
# sidhubsros
# sidhubsros
# sidhubros
# sidhubros
# sidhubros
# sidhubros
