import io

import docx
import fitz  # PyMuPDF

ALLOWED = {".pdf", ".docx", ".txt"}


def extract_pages(filename: str, data: bytes) -> list[dict]:
    """Extract selectable text while preserving PDF page numbers for citations."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            return [{"page": i + 1, "text": page.get_text("text")}
                    for i, page in enumerate(pdf)]
    if ext == ".docx":
        document = docx.Document(io.BytesIO(data))
        text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
        return [{"page": 1, "text": text}]
    if ext == ".txt":
        return [{"page": 1, "text": data.decode("utf-8", errors="ignore")}]
    raise ValueError("Unsupported file type. Upload a PDF, DOCX or TXT file.")


def extract_text(filename: str, data: bytes) -> str:
    """Backward-compatible extraction for the existing summarization endpoint."""
    return "\n".join(page["text"] for page in extract_pages(filename, data))
