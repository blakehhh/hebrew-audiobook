"""Extract and clean audio-friendly text from PDF, EPUB, DOCX, TXT, and MD files."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import List


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf", ".epub", ".docx"} | IMAGE_EXTENSIONS


def is_image_file(file_path: Path) -> bool:
    return Path(file_path).suffix.lower() in IMAGE_EXTENSIONS


def split_pdf_into_page_batches(file_path: Path, pages_per_batch: int = 5) -> List[bytes]:
    """Split a PDF into smaller PDF byte chunks (for scanned PDF OCR via Gemini)."""
    import io
    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(str(file_path))
    total_pages = len(reader.pages)
    if total_pages == 0:
        raise ExtractionError(f"PDF '{file_path.name}' has 0 pages.")

    batches: List[bytes] = []
    for start in range(0, total_pages, pages_per_batch):
        writer = PdfWriter()
        for page in reader.pages[start : start + pages_per_batch]:
            writer.add_page(page)
        buf = io.BytesIO()
        writer.write(buf)
        batches.append(buf.getvalue())
    return batches


class ExtractionError(RuntimeError):
    """Raised when a document cannot be read or contains no extractable text."""


class ScannedPDFError(ExtractionError):
    """Raised when a PDF appears to be scanned images with no text layer."""


def extract_text_from_file(file_path: Path) -> str:
    """Extract and clean text from a supported document file."""
    path = Path(file_path)
    if not path.is_file():
        raise ExtractionError(f"File not found: {path}")

    ext = path.suffix.lower()
    if ext in {".txt", ".md"}:
        raw = _read_text_file(path)
    elif ext == ".pdf":
        raw = _extract_pdf(path)
    elif ext == ".epub":
        raw = _extract_epub(path)
    elif ext == ".docx":
        raw = _extract_docx(path)
    else:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ExtractionError(
            f"Unsupported file type '{ext}'. Supported types: {supported}"
        )

    cleaned = clean_text(raw)
    if not cleaned:
        raise ExtractionError(f"No readable text found in '{path.name}'.")
    return cleaned


def _read_text_file(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1255", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _extract_pdf(path: Path) -> str:
    pages: List[str] = []

    try:
        import fitz  # PyMuPDF

        with fitz.open(str(path)) as doc:
            for page in doc:
                text = page.get_text("text") or ""
                pages.append(text)
    except ImportError:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ExtractionError(
                "No PDF library available (install pymupdf or pypdf)."
            ) from exc

        reader = PdfReader(str(path))
        for page in reader.pages:
            pages.append(page.extract_text() or "")

    total_chars = sum(len(p.strip()) for p in pages)
    if pages and total_chars < 20:
        raise ScannedPDFError(
            f"'{path.name}' appears to be a scanned/image-only PDF ({len(pages)} pages, "
            "no text layer). Run OCR on it first, or provide a text-based PDF/EPUB/DOCX."
        )

    pages = _strip_repeated_headers_footers(pages)
    return "\n\n".join(pages)


def _strip_repeated_headers_footers(pages: List[str]) -> List[str]:
    """Remove repeated running headers/footers and standalone page numbers."""
    if len(pages) < 3:
        return [_strip_standalone_page_numbers(p) for p in pages]

    first_lines: Counter[str] = Counter()
    last_lines: Counter[str] = Counter()

    split_pages: List[List[str]] = []
    for p in pages:
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        split_pages.append(lines)
        if lines:
            first_lines[lines[0]] += 1
            last_lines[lines[-1]] += 1

    threshold = max(3, int(len(pages) * 0.4))
    repeated_headers = {ln for ln, count in first_lines.items() if count >= threshold and len(ln) < 120}
    repeated_footers = {ln for ln, count in last_lines.items() if count >= threshold and len(ln) < 120}

    cleaned_pages: List[str] = []
    for lines in split_pages:
        if not lines:
            continue
        if lines and lines[0] in repeated_headers:
            lines = lines[1:]
        if lines and lines[-1] in repeated_footers:
            lines = lines[:-1]
        cleaned_pages.append(_strip_standalone_page_numbers("\n".join(lines)))
    return cleaned_pages


def _strip_standalone_page_numbers(text: str) -> str:
    lines = text.splitlines()
    kept = []
    for ln in lines:
        s = ln.strip()
        if re.fullmatch(r"(?:page\s*)?\d{1,4}(?:\s*/\s*\d{1,4})?", s, flags=re.IGNORECASE):
            continue
        if re.fullmatch(r"[-–—]\s*\d{1,4}\s*[-–—]", s):
            continue
        kept.append(ln)
    return "\n".join(kept)


def _extract_epub(path: Path) -> str:
    import ebooklib
    from bs4 import BeautifulSoup
    from ebooklib import epub

    book = epub.read_epub(str(path), options={"ignore_ncx": True})
    sections: List[str] = []

    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        soup = BeautifulSoup(item.get_content(), "html.parser")
        for tag in soup(["script", "style", "nav"]):
            tag.decompose()

        blocks: List[str] = []
        for elem in soup.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
            txt = elem.get_text(" ", strip=True)
            if txt:
                blocks.append(txt)

        if blocks:
            sections.append("\n\n".join(blocks))

    return "\n\n".join(sections)


def _extract_docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def clean_text(text: str) -> str:
    """Normalize extracted text so translation and spoken narration flow naturally."""
    if not text:
        return ""

    # Normalize line endings and remove null/control characters (keep \n and \t)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Rejoin hyphenated line breaks across lines (common in PDFs)
    text = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])", "", text)

    # Strip raw URLs so TTS doesn't spell them out
    text = re.sub(r"https?://\S+|www\.\S+", "", text)

    # Collapse single newlines inside paragraphs while keeping blank-line paragraph breaks
    raw_paragraphs = re.split(r"\n\s*\n+", text)
    paragraphs: List[str] = []
    for para in raw_paragraphs:
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        if not lines:
            continue
        joined = " ".join(lines)
        joined = re.sub(r"[ \t]{2,}", " ", joined).strip()
        if joined:
            paragraphs.append(joined)

    return "\n\n".join(paragraphs)
