import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from backend import auth, database
from backend.document_processor import extract_text
from backend.summarizer import summarize

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
MAX_BYTES = 10 * 1024 * 1024
MIN_WORDS = 40
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="AI Document Summarizer", version="2.0.0", lifespan=lifespan)


# ---------- auth helpers ----------
class SignupIn(BaseModel):
    name: str
    email: str
    password: str

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        v = v.strip()
        if not 1 <= len(v) <= 60:
            raise ValueError("Enter your name (up to 60 characters).")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = v.strip().lower()
        if len(v) > 254 or not EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address.")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        if not 8 <= len(v) <= 128:
            raise ValueError("Password must be 8 to 128 characters.")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


def optional_user(session: str | None = Cookie(None)):
    return auth.user_from_token(session) if session else None


def required_user(user=Depends(optional_user)):
    if not user:
        raise HTTPException(401, "Log in to continue.")
    return user


def set_session_cookie(request: Request, response: Response, token: str) -> None:
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_SECONDS,
                        httponly=True, samesite="lax", secure=secure, path="/")


# ---------- auth routes ----------
@app.post("/api/auth/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response):
    try:
        user = auth.create_user(body.name, body.email, body.password)
    except auth.EmailTaken:
        raise HTTPException(409, "An account with this email already exists.")
    set_session_cookie(request, response, auth.create_session(user["id"]))
    return {"user": user}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    email = body.email.strip().lower()
    auth.check_rate_limit(email)
    user = auth.authenticate(email, body.password)
    if not user:
        auth.record_failure(email)
        raise HTTPException(401, "Incorrect email or password.")
    auth.clear_failures(email)
    set_session_cookie(request, response, auth.create_session(user["id"]))
    return {"user": user}


@app.post("/api/auth/logout")
def logout(response: Response, session: str | None = Cookie(None)):
    if session:
        auth.delete_session(session)
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(optional_user)):
    return {"user": user}


# ---------- summarizing ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/summarize")
async def summarize_endpoint(
    file: UploadFile | None = File(None),
    text: str = Form(""),
    length: str = Form("medium"),
    user=Depends(optional_user),
):
    started = time.perf_counter()
    name = "pasted text"
    if file is not None and file.filename:
        data = await file.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "File is too large. The limit is 10 MB.")
        try:
            content = await run_in_threadpool(extract_text, file.filename, data)
        except ValueError as e:
            raise HTTPException(415, str(e))
        except Exception:
            raise HTTPException(422, "Could not read this file. It may be damaged or password-protected.")
        name = file.filename
    else:
        content = text

    original_words = len(content.split())
    if original_words < MIN_WORDS:
        raise HTTPException(
            422,
            "Not enough text to summarize. Add at least 40 words"
            + (" (scanned PDFs without selectable text are not supported)." if file else "."),
        )

    length = length if length in ("short", "medium", "long") else "medium"
    result = await run_in_threadpool(summarize, content, length)
    summary = " ".join(result["sentences"])
    summary_words = len(summary.split())
    stats = {
        "original_words": original_words,
        "summary_words": summary_words,
        "reduction_pct": round(100 * (1 - summary_words / original_words), 1),
        "sentences_total": result["total_sentences"],
        "sentences_kept": len(result["sentences"]),
        "seconds": round(time.perf_counter() - started, 2),
    }
    saved_id = None
    if user:
        saved_id = await run_in_threadpool(
            database.save_summary, user["id"], name, length, result["sentences"], result["keywords"], stats
        )
    return {
        "source": name, "summary": summary, "sentences": result["sentences"],
        "keywords": result["keywords"], "stats": stats, "saved": saved_id is not None,
    }


# ---------- history ----------
@app.get("/api/history")
def history(user=Depends(required_user)):
    return {"items": database.list_history(user["id"])}


@app.get("/api/history/{item_id}")
def history_item(item_id: int, user=Depends(required_user)):
    item = database.get_summary(user["id"], item_id)
    if not item:
        raise HTTPException(404, "Summary not found.")
    return item


@app.delete("/api/history/{item_id}")
def history_delete(item_id: int, user=Depends(required_user)):
    if not database.delete_summary(user["id"], item_id):
        raise HTTPException(404, "Summary not found.")
    return {"ok": True}


@app.delete("/api/history")
def history_clear(user=Depends(required_user)):
    database.clear_history(user["id"])
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
