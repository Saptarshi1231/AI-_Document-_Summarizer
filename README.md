# AI Document Summarizer

Upload a PDF, DOCX or TXT file (or paste text) and get an extractive summary. Sentences are scored with TF-IDF and TextRank, then the most relevant sentences are returned in their original order.

The app also includes an authenticated **Chat with PDFs** RAG feature at `/chat`. Users upload documents, ask questions in natural language, get answers grounded in retrieved document passages, and see source file/page references.

Stack: HTML, CSS, JavaScript, FastAPI, SQLite, scikit-learn, NumPy, PyMuPDF, python-docx, LangChain, Gemini embeddings/chat and ChromaDB.

## Accounts and history
Sign up and log in with email and password. Passwords are hashed (PBKDF2-SHA256 with a random salt), sessions use an HttpOnly cookie, and repeated failed logins are rate limited. Summaries and document-chat history are saved per user. Document APIs require authentication and retrieval filters by both the signed-in user and document ID.

The database path is `data/app.db`, or the `DB_PATH` environment variable. For persistent deployment, attach a persistent disk and point `DB_PATH` to it.

## Run locally
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export GOOGLE_API_KEY="your-google-ai-studio-key"
python -m uvicorn backend.main:app --reload
```
Open http://127.0.0.1:8000 for summarization and http://127.0.0.1:8000/chat for document chat. API docs are at `/docs`.

## RAG configuration
The default embedding model is `gemini-embedding-001`, using LangChain's `RETRIEVAL_DOCUMENT` and `RETRIEVAL_QUERY` task types. The default chat model is `gemini-3.8-flash`. Override with:
- `GEMINI_EMBEDDING_MODEL`
- `GEMINI_CHAT_MODEL`
- `RAG_VECTOR_DIR` (defaults to `data/chroma`)

Never put the API key in frontend code or commit it to Git. Configure `GOOGLE_API_KEY` in your local environment and your Render service environment settings. Gemini API usage may be subject to quotas and billing limits.

## Deploy on Render
Build: `pip install -r requirements.txt`
Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
Set `PYTHON_VERSION=3.11.9` and `GOOGLE_API_KEY` in the Render dashboard.

Attach persistent storage and set both `DB_PATH=/var/data/app.db` and `RAG_VECTOR_DIR=/var/data/chroma`. The Render free filesystem is ephemeral; user accounts, uploaded-document indexes and conversations can reset on deploy/restart without persistent storage.

## Limits and notes
- Upload size: 10 MB; document split limit: 500 chunks.
- PDF, DOCX and TXT are supported. PDFs need selectable text; scanned-PDF OCR is not included.
- DOCX and TXT citations use page 1 because these formats do not have reliable PDF-style page layout.
- RAG answers are generated from retrieved chunks and can still be wrong; verify important claims against the cited source pages.
