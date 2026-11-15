# AI Document Summarizer

Upload a PDF, DOCX or TXT file (or paste text) and get an extractive summary.
No external AI API: sentences are scored with TF-IDF and TextRank (a graph
ranking algorithm), then the top sentences are returned in their original order.

Stack: HTML, CSS, JavaScript, FastAPI, SQLite, scikit-learn, NumPy, PyMuPDF, python-docx.

## Accounts and history
Sign up and log in with email and password. Passwords are hashed (PBKDF2-SHA256 with a random salt), sessions use an HttpOnly cookie, and repeated failed logins are rate limited. Summaries made while logged in are saved to SQLite (newest 100 per user) and can be reopened or deleted. Guests can still summarize but nothing is saved.

The database path is `data/app.db`, or the `DB_PATH` environment variable. On Render's free plan the disk is erased on every deploy and restart, so accounts reset. For permanent data, attach a Render persistent disk (paid plan) and set `DB_PATH=/var/data/app.db`.

## Run locally
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```
Open http://127.0.0.1:8000 (API docs at /docs).

## Deploy on Render
Build: `pip install -r requirements.txt`
Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
Env var: `PYTHON_VERSION=3.11.9`

## Limits
Summaries are extractive: they select existing sentences and do not rewrite them.
Scanned PDFs without selectable text are not supported.
