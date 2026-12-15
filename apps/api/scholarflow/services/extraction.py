"""Text extraction + cleaning for PDFs and plain-text documents."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from ..core.errors import AppError
from .textutil import sanitize_untrusted


class ExtractionError(AppError):
    code = "extraction_failed"
    status_code = 422


@dataclass
class Page:
    number: int
    text: str


PDF_MAGIC = b"%PDF-"
TEXT_EXTS = {".txt", ".md", ".markdown", ".text"}


def detect_kind(filename: str, data: bytes) -> str:
    """Return 'pdf' or 'text' based on content (magic bytes), cross-checked with extension. Raises on mismatch."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    is_pdf = data[:1024].lstrip().startswith(PDF_MAGIC)
    if ext == ".pdf":
        if not is_pdf:
            raise ExtractionError("File has a .pdf extension but is not a valid PDF.")
        return "pdf"
    if ext in TEXT_EXTS:
        if is_pdf:
            raise ExtractionError("File content is a PDF but the extension says text.")
        if b"\x00" in data[:8192]:
            raise ExtractionError("File looks binary, not text.")
        return "text"
    raise ExtractionError(f"Unsupported file type '{ext or 'unknown'}'. Upload PDF, TXT or Markdown.")


# ---------- cleaning ----------
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_PAGE_NUM = re.compile(r"^\s*(page\s+)?\d{1,4}(\s*(/|of)\s*\d{1,4})?\s*$", re.I)
_WS = re.compile(r"[ \t ]+")


def clean_page_text(text: str) -> str:
    text = sanitize_untrusted(text).replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    lines = [_WS.sub(" ", ln).strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if not _PAGE_NUM.match(ln)]
    # join hard-wrapped lines inside a paragraph; blank line = paragraph break; keep headings/list items on own line
    out: list[str] = []
    buf: list[str] = []

    def flush():
        if buf:
            out.append(" ".join(buf))
            buf.clear()

    for ln in lines:
        if not ln:
            flush()
            out.append("")
        elif _is_heading(ln) or re.match(r"^([-*•]|\d+[.)])\s+", ln) or ln.startswith("|"):
            flush()
            out.append(ln)
        else:
            buf.append(ln)
    flush()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def _is_heading(line: str) -> bool:
    if line.startswith("#"):
        return True
    if len(line) > 90 or line.endswith((".", ",", ";", ":")) or len(line.split()) > 12:
        return False
    if re.match(r"^\d+(\.\d+)*\.?\s+[A-Z]", line):
        return True
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and len(line.split()) <= 8 and (line.isupper() and len(letters) > 3)


def is_heading(line: str) -> bool:
    return _is_heading(line)


def strip_repeated_margins(raw_pages: list[list[str]]) -> list[list[str]]:
    """Remove running headers/footers: lines near the page edge that repeat on >= 50% of pages (>= 4 pages)."""
    n = len(raw_pages)
    if n < 4:
        return raw_pages

    def key(ln: str) -> str:
        return re.sub(r"\d+", "#", ln.strip().lower())

    counts: Counter[str] = Counter()
    for lines in raw_pages:
        nonempty = [ln for ln in lines if ln.strip()]
        edge = nonempty[:2] + nonempty[-2:]
        for k in {key(ln) for ln in edge}:
            if k:
                counts[k] += 1
    repeated = {k for k, c in counts.items() if c >= max(3, n * 0.5)}
    result = []
    for lines in raw_pages:
        nonempty_idx = [i for i, ln in enumerate(lines) if ln.strip()]
        edge_idx = set(nonempty_idx[:2] + nonempty_idx[-2:])
        result.append([ln for i, ln in enumerate(lines) if not (i in edge_idx and key(ln) in repeated)])
    return result


def extract_pdf(data: bytes, max_pages: int) -> list[Page]:
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise ExtractionError("Could not open PDF (corrupt or unsupported).") from e
    with doc:
        if doc.needs_pass:
            raise ExtractionError("PDF is password-protected.")
        if doc.page_count > max_pages:
            raise ExtractionError(f"PDF has {doc.page_count} pages; the limit is {max_pages}.")
        raw: list[list[str]] = []
        for i in range(doc.page_count):
            page = doc.load_page(i)
            blocks = page.get_text("blocks", sort=True)
            lines: list[str] = []
            for b in blocks:
                if b[6] != 0:  # skip image blocks
                    continue
                lines.extend(b[4].split("\n"))
                lines.append("")
            raw.append(lines)
    raw = strip_repeated_margins(raw)
    pages = [Page(i + 1, clean_page_text("\n".join(lines))) for i, lines in enumerate(raw)]
    if sum(len(p.text) for p in pages) < 40:
        raise ExtractionError("No extractable text found. Scanned/image-only PDFs need OCR, which is not supported.")
    return pages


def extract_text(data: bytes, target_chars: int = 3000) -> list[Page]:
    """Plain text is split into pseudo-pages ("sections") of roughly target_chars at paragraph boundaries."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    text = clean_page_text(text)
    if len(text.strip()) < 20:
        raise ExtractionError("Document contains no usable text.")
    paras = text.split("\n\n")
    pages: list[Page] = []
    cur: list[str] = []
    size = 0
    for p in paras:
        if size + len(p) > target_chars and cur:
            pages.append(Page(len(pages) + 1, "\n\n".join(cur)))
            cur, size = [], 0
        cur.append(p)
        size += len(p) + 2
    if cur:
        pages.append(Page(len(pages) + 1, "\n\n".join(cur)))
    return pages
