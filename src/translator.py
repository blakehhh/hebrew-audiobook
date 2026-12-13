"""Hybrid English-to-Hebrew translator (free Google Translate + optional Gemini API)."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Callable, List, Optional


ProgressCallback = Callable[[int, int], None]
WarningCallback = Callable[[str], None]

GEMINI_SYSTEM_INSTRUCTION = (
    "You are a native Israeli translator adapting text for a Hebrew audiobook narrated by a "
    "neural text-to-speech voice. Follow these rules strictly:\n"
    "1. Translate into natural, smooth, everyday modern Israeli Hebrew that sounds great when "
    "read aloud. Avoid stiff literal 'translationese'.\n"
    "2. Write clean, standard unvowelized Hebrew (no nikud). Never drop letters or mix in "
    "non-Hebrew scripts.\n"
    "3. Always expand abbreviations, acronyms, and shorthand into full spoken Hebrew words "
    "(for example, 'Q1 and Q2' -> 'הרבעון הראשון והשני', 'ALLCON' -> 'לכל החברים', "
    "'e.g.' -> 'לדוגמה') so the narrator never clips or misreads them.\n"
    "4. Transliterate unfamiliar English names, codewords, or callsigns phonetically into "
    "clear Hebrew spelling so a Hebrew voice reads them naturally (e.g., 'Discord' -> 'דיסקורד', "
    "'Garryowen' -> 'גארי אואן').\n"
    "5. Preserve paragraph breaks and punctuation. Output ONLY the Hebrew translation — "
    "no explanations, no markdown formatting, no notes."
)


class TranslationError(RuntimeError):
    """Raised when translation fails."""


def is_mostly_hebrew(text: str) -> bool:
    """Return True if >50% of alphabetic characters in text are already Hebrew."""
    hebrew = len(re.findall(r"[\u0590-\u05FF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    total = hebrew + latin
    if total == 0:
        return False
    return (hebrew / total) > 0.5


def chunk_text(text: str, max_chars: int) -> List[str]:
    """Split text into chunks <= max_chars on paragraph/sentence/word boundaries."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if current:
            chunks.append("\n\n".join(current))
            current = []
            current_len = 0

    for para in paragraphs:
        if len(para) <= max_chars:
            added = len(para) + (2 if current else 0)
            if current and current_len + added > max_chars:
                flush()
            current.append(para)
            current_len += len(para) + (2 if len(current) > 1 else 0)
            continue

        # Long paragraph: flush current buffer, then split on sentences
        flush()
        sentences = re.split(r"(?<=[.!?])\s+", para)
        sent_buf: List[str] = []
        sent_len = 0

        for sent in sentences:
            if len(sent) <= max_chars:
                added = len(sent) + (1 if sent_buf else 0)
                if sent_buf and sent_len + added > max_chars:
                    chunks.append(" ".join(sent_buf))
                    sent_buf = []
                    sent_len = 0
                sent_buf.append(sent)
                sent_len += len(sent) + (1 if len(sent_buf) > 1 else 0)
            else:
                if sent_buf:
                    chunks.append(" ".join(sent_buf))
                    sent_buf = []
                    sent_len = 0
                # Very long sentence without punctuation: split by words
                words = sent.split()
                word_buf: List[str] = []
                word_len = 0
                for w in words:
                    if len(w) > max_chars:
                        if word_buf:
                            chunks.append(" ".join(word_buf))
                            word_buf = []
                            word_len = 0
                        for i in range(0, len(w), max_chars):
                            chunks.append(w[i : i + max_chars])
                        continue
                    added = len(w) + (1 if word_buf else 0)
                    if word_buf and word_len + added > max_chars:
                        chunks.append(" ".join(word_buf))
                        word_buf = []
                        word_len = 0
                    word_buf.append(w)
                    word_len += len(w) + (1 if len(word_buf) > 1 else 0)
                if word_buf:
                    chunks.append(" ".join(word_buf))

        if sent_buf:
            chunks.append(" ".join(sent_buf))

    flush()
    return chunks


def _tail_context(text: str, max_chars: int = 240) -> str:
    """Return the last 1-2 sentences of a chunk for translation continuity."""
    trimmed = text.strip()
    if len(trimmed) <= max_chars:
        return trimmed
    snippet = trimmed[-max_chars:]
    dot = snippet.find(". ")
    if 0 <= dot < len(snippet) - 20:
        return snippet[dot + 2 :].strip()
    return snippet.strip()


def translate_to_hebrew(
    text: str,
    *,
    engine: str = "google",
    gemini_api_key: str = "",
    gemini_model: str = "gemini-3.5-flash-lite",
    auto_fallback: bool = False,
    cache_dir: Optional[Path] = None,
    progress_cb: Optional[ProgressCallback] = None,
    warning_cb: Optional[WarningCallback] = None,
) -> str:
    """Translate text to Hebrew using 'google' (zero-config) or 'gemini' (free API key)."""
    if engine == "gemini":
        if not gemini_api_key:
            raise TranslationError(
                "Gemini engine selected, but no GEMINI_API_KEY was found. "
                "Add it to config.ini / .env, or use --engine google."
            )
        max_chars = 7500
    elif engine == "google":
        max_chars = 3200
    else:
        raise TranslationError(f"Unknown translation engine: {engine}")

    chunks = chunk_text(text, max_chars=max_chars)
    if not chunks:
        return ""

    # Resume cache so long books don't lose progress if interrupted
    cache_path: Optional[Path] = None
    cached: dict[str, str] = {}
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        key_material = f"{engine}|{gemini_model}|{text}".encode("utf-8")
        digest = hashlib.sha256(key_material).hexdigest()[:16]
        cache_path = cache_dir / f"trans_{digest}.json"
        if cache_path.is_file():
            try:
                loaded = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cached = {str(k): str(v) for k, v in loaded.items()}
            except Exception:
                cached = {}

    results: List[str] = []
    total = len(chunks)

    if engine == "google":
        import requests

        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0"})
        for idx, chunk in enumerate(chunks):
            key = str(idx)
            if key in cached:
                results.append(cached[key])
            else:
                translated = _translate_chunk_google(session, chunk)
                results.append(translated)
                cached[key] = translated
                _save_cache(cache_path, cached)
                if idx < total - 1:
                    time.sleep(0.25)
            if progress_cb:
                progress_cb(idx + 1, total)
    else:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=gemini_api_key)
        prev_hebrew = ""
        fallback_session = None
        fallback_chunks = 0
        for idx, chunk in enumerate(chunks):
            key = str(idx)
            if key in cached:
                translated = cached[key]
                results.append(translated)
                prev_hebrew = translated
            else:
                if fallback_session is None:
                    try:
                        translated = _translate_chunk_gemini(
                            client,
                            types,
                            gemini_model,
                            chunk,
                            prev_hebrew_context=_tail_context(prev_hebrew) if prev_hebrew else "",
                        )
                    except TranslationError as exc:
                        if not auto_fallback:
                            raise
                        import requests

                        fallback_session = requests.Session()
                        fallback_session.headers.update({"User-Agent": "Mozilla/5.0"})
                        if warning_cb:
                            warning_cb(
                                "Gemini rate-limited/unavailable — fell back to free Google Translate."
                            )
                        translated = _translate_chunk_google(fallback_session, chunk)
                        fallback_chunks += 1
                else:
                    translated = _translate_chunk_google(fallback_session, chunk)
                    fallback_chunks += 1

                results.append(translated)
                cached[key] = translated
                prev_hebrew = translated
                _save_cache(cache_path, cached)
                if idx < total - 1:
                    time.sleep(0.25 if fallback_session is not None else 0.5)
            if progress_cb:
                progress_cb(idx + 1, total)

    # Clean up cache after full success
    if cache_path is not None and cache_path.is_file():
        try:
            cache_path.unlink()
        except OSError:
            pass

    return "\n\n".join(part.strip() for part in results if part.strip())


def _save_cache(cache_path: Optional[Path], data: dict[str, str]) -> None:
    if cache_path is None:
        return
    try:
        cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _translate_chunk_google(session, chunk: str, retries: int = 4) -> str:
    url = "https://translate.googleapis.com/translate_a/single"
    params = {"client": "gtx", "sl": "auto", "tl": "he", "dt": "t"}
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            resp = session.post(url, params=params, data={"q": chunk}, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            parts = [seg[0] for seg in payload[0] if seg and seg[0]]
            out = "".join(parts).strip()
            if out:
                return out
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (2**attempt))
    raise TranslationError(f"Google Translate failed after {retries} retries: {last_err}")


def _translate_chunk_gemini(
    client,
    types,
    model: str,
    chunk: str,
    prev_hebrew_context: str = "",
    retries: int = 4,
) -> str:
    if prev_hebrew_context:
        prompt = (
            "Context from the end of the previous section (already translated — DO NOT re-translate):\n"
            f'"""\n{prev_hebrew_context}\n"""\n\n'
            "Now translate ONLY the following text into natural spoken Israeli Hebrew:\n"
            f'"""\n{chunk}\n"""'
        )
    else:
        prompt = (
            "Translate the following text into natural spoken Israeli Hebrew:\n"
            f'"""\n{chunk}\n"""'
        )

    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=GEMINI_SYSTEM_INSTRUCTION,
                    temperature=0.3,
                ),
            )
            text = (response.text or "").strip()
            if text:
                return text
        except Exception as exc:
            last_err = exc
            # Respect rate limits with exponential backoff
            time.sleep(2.0 * (2**attempt))
    raise TranslationError(f"Gemini translation failed after {retries} retries: {last_err}")


GEMINI_OCR_TRANSCRIBE_INSTRUCTION = (
    "You are an expert OCR assistant preparing Hebrew text for an audiobook narrator. "
    "Read and transcribe ALL readable body text from the provided document pages/image in "
    "natural reading order (fix multi-column layouts and ignore page numbers, running headers, "
    "footers, and watermarks). Output ONLY clean, standard unvowelized Hebrew text with "
    "preserved paragraph breaks — no explanations, no markdown formatting, no notes."
)

GEMINI_OCR_TRANSLATE_INSTRUCTION = (
    "You are a native Israeli translator and OCR expert adapting scanned pages/images into a "
    "Hebrew audiobook narrated by a neural text-to-speech voice. Follow these rules strictly:\n"
    "1. Read all body text from the pages/image in natural reading order (ignore page numbers, "
    "running headers, footers, and watermarks).\n"
    "2. If the text is in English (or another language), translate it into natural, smooth, "
    "everyday modern Israeli Hebrew suitable for audio narration. If it is already in Hebrew, "
    "transcribe it cleanly.\n"
    "3. Write clean, standard unvowelized Hebrew (no nikud). Expand abbreviations/acronyms into "
    "full spoken Hebrew words and transliterate unfamiliar English names phonetically into Hebrew.\n"
    "4. Preserve paragraph breaks. Output ONLY the Hebrew text — no explanations, no markdown."
)

_IMAGE_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def ocr_and_translate_with_gemini(
    file_path: Path,
    *,
    gemini_api_key: str,
    gemini_model: str = "gemini-3.5-flash-lite",
    already_hebrew: bool = False,
    pages_per_batch: int = 5,
    progress_cb: Optional[ProgressCallback] = None,
) -> str:
    """Read a scanned PDF or image via Gemini multimodal OCR (and translate to Hebrew)."""
    if not gemini_api_key:
        raise TranslationError(
            "Scanned PDFs and images require a free Gemini API key (click '?' in the app to get one)."
        )

    from google import genai
    from google.genai import types
    from src.extractor import is_image_file, split_pdf_into_page_batches

    path = Path(file_path)
    if is_image_file(path):
        mime = _IMAGE_MIME_MAP.get(path.suffix.lower(), "image/jpeg")
        batches = [(path.read_bytes(), mime)]
    elif path.suffix.lower() == ".pdf":
        pdf_batches = split_pdf_into_page_batches(path, pages_per_batch=pages_per_batch)
        batches = [(b, "application/pdf") for b in pdf_batches]
    else:
        raise TranslationError(f"OCR is only supported for scanned PDFs and images, not '{path.suffix}'.")

    client = genai.Client(api_key=gemini_api_key)
    sys_instruction = (
        GEMINI_OCR_TRANSCRIBE_INSTRUCTION if already_hebrew else GEMINI_OCR_TRANSLATE_INSTRUCTION
    )
    user_prompt = (
        "Transcribe the Hebrew text from these pages cleanly for audio narration."
        if already_hebrew
        else "Read the text from these pages and output the natural spoken Israeli Hebrew version."
    )

    results: List[str] = []
    total = len(batches)
    for idx, (raw_bytes, mime_type) in enumerate(batches):
        last_err: Optional[Exception] = None
        for attempt in range(4):
            try:
                part = types.Part.from_bytes(data=raw_bytes, mime_type=mime_type)
                response = client.models.generate_content(
                    model=gemini_model,
                    contents=[part, user_prompt],
                    config=types.GenerateContentConfig(
                        system_instruction=sys_instruction,
                        temperature=0.2,
                    ),
                )
                text = (response.text or "").strip()
                if text:
                    results.append(text)
                    break
            except Exception as exc:
                last_err = exc
                time.sleep(2.0 * (2**attempt))
        else:
            raise TranslationError(
                f"Gemini OCR failed on batch {idx + 1}/{total} after 4 retries: {last_err}"
            )

        if idx < total - 1:
            time.sleep(0.5)
        if progress_cb:
            progress_cb(idx + 1, total)

    combined = "\n\n".join(part.strip() for part in results if part.strip())
    if not combined:
        raise TranslationError("Gemini OCR could not find any readable text in this file.")
    return combined
