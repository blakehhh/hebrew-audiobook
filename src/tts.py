"""Hebrew neural TTS via edge-tts + zero-ffmpeg single-MP3 assembly."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional

import edge_tts

from src.translator import chunk_text


ProgressCallback = Callable[[int, int], None]


class TTSError(RuntimeError):
    """Raised when text-to-speech synthesis fails."""


def apply_pronunciation_overrides(text: str, overrides: Dict[str, str]) -> str:
    """Apply optional pronunciation.json replacements before TTS synthesis."""
    if not overrides:
        return text
    result = text
    # Longest keys first so multi-word phrases win over substrings
    for src in sorted(overrides.keys(), key=len, reverse=True):
        dst = overrides[src]
        pattern = re.compile(rf"(?<!\w){re.escape(src)}(?!\w)")
        result = pattern.sub(dst, result)
    return result


def _strip_id3v2_header(mp3_bytes: bytes) -> bytes:
    """Strip leading ID3v2 tag if present so concatenated MP3 chunks stay clean."""
    if len(mp3_bytes) >= 10 and mp3_bytes[:3] == b"ID3":
        # Synchsafe 28-bit integer size in bytes 6..9
        size = (
            ((mp3_bytes[6] & 0x7F) << 21)
            | ((mp3_bytes[7] & 0x7F) << 14)
            | ((mp3_bytes[8] & 0x7F) << 7)
            | (mp3_bytes[9] & 0x7F)
        )
        offset = 10 + size
        if offset < len(mp3_bytes):
            return mp3_bytes[offset:]
    return mp3_bytes


async def _synthesize_chunk(
    text: str,
    voice: str,
    rate: str,
    retries: int = 4,
) -> bytes:
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            buf = bytearray()
            async for message in communicate.stream():
                if message["type"] == "audio":
                    buf.extend(message["data"])
            if buf:
                return bytes(buf)
            raise TTSError("Edge TTS returned empty audio.")
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(1.5 * (2**attempt))
    raise TTSError(f"TTS chunk failed after {retries} retries: {last_err}")


async def _synthesize_all(
    chunks: List[str],
    voice: str,
    rate: str,
    concurrency: int = 3,
    progress_cb: Optional[ProgressCallback] = None,
) -> List[bytes]:
    sem = asyncio.Semaphore(concurrency)
    results: List[Optional[bytes]] = [None] * len(chunks)
    completed = 0
    total = len(chunks)

    async def worker(idx: int, chunk: str) -> None:
        nonlocal completed
        async with sem:
            data = await _synthesize_chunk(chunk, voice=voice, rate=rate)
            results[idx] = data
            completed += 1
            if progress_cb:
                progress_cb(completed, total)

    await asyncio.gather(*(worker(i, c) for i, c in enumerate(chunks)))
    return [r for r in results if r is not None]


def synthesize_hebrew_mp3(
    hebrew_text: str,
    output_mp3_path: Path,
    *,
    voice: str = "he-IL-AvriNeural",
    rate: str = "+0%",
    pronunciation_overrides: Optional[Dict[str, str]] = None,
    progress_cb: Optional[ProgressCallback] = None,
) -> Path:
    """Convert Hebrew text into a single MP3 file without requiring ffmpeg."""
    spoken_text = apply_pronunciation_overrides(
        hebrew_text, pronunciation_overrides or {}
    )
    chunks = chunk_text(spoken_text, max_chars=1800)
    if not chunks:
        raise TTSError("No text available to synthesize.")

    audio_parts = asyncio.run(
        _synthesize_all(
            chunks,
            voice=voice,
            rate=rate,
            concurrency=3,
            progress_cb=progress_cb,
        )
    )

    output_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    with output_mp3_path.open("wb") as out_f:
        for i, part in enumerate(audio_parts):
            frame_bytes = part if i == 0 else _strip_id3v2_header(part)
            out_f.write(frame_bytes)

    return output_mp3_path


def estimate_mp3_duration_seconds(mp3_path: Path, bitrate_kbps: int = 48) -> float:
    """Estimate duration of Edge TTS MP3 (48 kbps CBR mono)."""
    size_bytes = mp3_path.stat().st_size
    bytes_per_sec = (bitrate_kbps * 1000) / 8
    return size_bytes / bytes_per_sec
