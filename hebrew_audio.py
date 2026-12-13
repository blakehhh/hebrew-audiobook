"""Hebrew Audiobook Generator — CLI, drag-and-drop, and interactive Windows .exe."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn
from rich.prompt import Prompt

from src.config import AppConfig, VOICE_MAP, load_config, load_pronunciation_overrides
from src.extractor import ExtractionError, SUPPORTED_EXTENSIONS, clean_text, extract_text_from_file
from src.translator import TranslationError, is_mostly_hebrew, translate_to_hebrew
from src.tts import TTSError, estimate_mp3_duration_seconds, synthesize_hebrew_mp3


def _configure_stdio() -> None:
    try:
        import truststore

        truststore.inject_into_ssl()
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned[:80] or "audiobook"


def _format_duration(seconds: float) -> str:
    total_sec = max(1, int(round(seconds)))
    hrs, rem = divmod(total_sec, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f"{hrs}h {mins:02d}m {secs:02d}s"
    if mins:
        return f"{mins}m {secs:02d}s"
    return f"{secs}s"


def _normalize_rate(rate: str) -> str:
    r = rate.strip()
    if not r:
        return "+0%"
    if not r.endswith("%"):
        r += "%"
    if not r.startswith(("+", "-")):
        r = "+" + r
    return r


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hebrew-audio",
        description=(
            "Translate English text (PDF, EPUB, DOCX, TXT, or pasted text) into "
            "natural Israeli Hebrew and generate a single MP3 audiobook + Hebrew .txt transcript."
        ),
    )
    parser.add_argument(
        "input_file",
        nargs="?",
        help="Path to a .pdf, .epub, .docx, .txt, or .md file (or drag-and-drop onto the .exe).",
    )
    parser.add_argument(
        "--text",
        help="Translate inline text directly instead of reading a file.",
    )
    parser.add_argument(
        "--voice",
        choices=["male", "female"],
        help="Hebrew narrator voice: male (Avri) or female (Hila).",
    )
    parser.add_argument(
        "--rate",
        help="Speech speed adjustment, e.g. +0%%, +10%%, -10%%.",
    )
    parser.add_argument(
        "--engine",
        choices=["auto", "google", "gemini"],
        help="Translation engine (auto = Gemini if API key is set, else free Google Translate).",
    )
    parser.add_argument(
        "--output-dir",
        help="Directory to save the generated MP3 and Hebrew .txt files.",
    )
    parser.add_argument(
        "--name",
        help="Base filename for outputs (without extension).",
    )
    parser.add_argument(
        "--skip-translate",
        action="store_true",
        help="Skip translation and read the input directly as Hebrew.",
    )
    parser.add_argument(
        "--force-translate",
        action="store_true",
        help="Always translate even if the input already contains Hebrew.",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Do not open Windows Explorer after finishing.",
    )
    parser.add_argument(
        "--no-pause",
        action="store_true",
        help="Exit immediately without waiting for Enter (useful in scripts).",
    )
    return parser


def _prompt_interactive(console: Console, cfg: AppConfig) -> tuple[Optional[Path], Optional[str], str, str, str]:
    """Interactive menu when double-clicked or launched with no arguments."""
    engine_label = (
        f"Gemini ({cfg.gemini_model})"
        if cfg.resolved_engine == "gemini"
        else "Google Translate (zero-config)"
    )
    console.print(
        Panel.fit(
            "[bold cyan]Hebrew Audiobook Generator[/bold cyan]\n"
            f"[dim]Engine:[/dim] {engine_label}   "
            f"[dim]Voice:[/dim] {cfg.voice} ({cfg.resolved_voice_id})   "
            f"[dim]Rate:[/dim] {cfg.rate}\n"
            f"[dim]Output folder:[/dim] {cfg.resolved_output_dir}",
            border_style="cyan",
        )
    )

    console.print("\n[bold]How do you want to provide text?[/bold]")
    console.print("  [cyan]1[/cyan] — File path (.pdf, .epub, .docx, .txt, .md — you can drag a file into this window)")
    console.print("  [cyan]2[/cyan] — Paste text directly")
    choice = Prompt.ask("Select", choices=["1", "2"], default="1")

    input_path: Optional[Path] = None
    pasted_text: Optional[str] = None
    base_name = ""

    if choice == "1":
        raw_path = Prompt.ask("\nEnter or drag file path here").strip().strip('"').strip("'")
        input_path = Path(raw_path)
        base_name = input_path.stem
    else:
        console.print(
            "\n[bold]Paste your text below.[/bold] When finished, type [cyan]END[/cyan] on a new line and press Enter:"
        )
        lines = []
        while True:
            try:
                line = input()
            except EOFError:
                break
            if line.strip() == "END":
                break
            lines.append(line)
        pasted_text = "\n".join(lines).strip()
        default_name = f"pasted_{datetime.now().strftime('%Y%m%d_%H%M')}"
        base_name = Prompt.ask("Output filename (no extension)", default=default_name).strip()

    voice = Prompt.ask("Voice", choices=["male", "female"], default=cfg.voice if cfg.voice in VOICE_MAP else "male")
    rate = Prompt.ask("Speech speed (e.g. +0%, +10%, -10%)", default=cfg.rate)
    return input_path, pasted_text, base_name, voice, _normalize_rate(rate)


def run_pipeline(
    console: Console,
    cfg: AppConfig,
    *,
    input_file: Optional[Path],
    raw_text: Optional[str],
    base_name: str,
    skip_translate: bool = False,
    force_translate: bool = False,
    open_folder: bool = True,
) -> tuple[Path, Path]:
    # 1. Extract source text
    if input_file is not None:
        console.print(f"[cyan]Reading:[/cyan] {input_file}")
        source_text = extract_text_from_file(input_file)
    else:
        source_text = clean_text(raw_text or "")
        if not source_text:
            raise ExtractionError("No text provided.")

    word_count = len(source_text.split())
    console.print(
        f"[green]Extracted[/green] {len(source_text):,} characters (~{word_count:,} words)."
    )

    out_dir = cfg.resolved_output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_base = _sanitize_filename(base_name)
    txt_path = out_dir / f"{safe_base}_hebrew.txt"
    mp3_path = out_dir / f"{safe_base}_hebrew.mp3"

    # 2. Translate to Hebrew (unless already Hebrew or skipped)
    already_hebrew = is_mostly_hebrew(source_text)
    if skip_translate or (already_hebrew and not force_translate):
        reason = "--skip-translate" if skip_translate else "input is already in Hebrew"
        console.print(f"[yellow]Skipping translation[/yellow] ({reason}).")
        hebrew_text = source_text
    else:
        engine = cfg.resolved_engine
        engine_desc = (
            f"Gemini ({cfg.gemini_model})" if engine == "gemini" else "Google Translate (free)"
        )
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task(f"Translating via {engine_desc}...", total=1)

            def on_trans_progress(done: int, total: int) -> None:
                progress.update(task_id, completed=done, total=total)

            hebrew_text = translate_to_hebrew(
                source_text,
                engine=engine,
                gemini_api_key=cfg.gemini_api_key,
                gemini_model=cfg.gemini_model,
                cache_dir=out_dir / ".cache",
                progress_cb=on_trans_progress,
            )

    # Save Hebrew transcript with UTF-8 BOM so Windows Notepad & mobile viewers render cleanly
    txt_path.write_text(hebrew_text, encoding="utf-8-sig")
    console.print(f"[green]Saved Hebrew transcript:[/green] {txt_path}")

    # 3. Synthesize Hebrew MP3
    overrides = load_pronunciation_overrides(cfg.app_dir)
    if overrides:
        console.print(f"[dim]Loaded {len(overrides)} pronunciation override(s) from pronunciation.json[/dim]")

    voice_id = cfg.resolved_voice_id
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task_id = progress.add_task(f"Generating Hebrew audio ({voice_id}, {cfg.rate})...", total=1)

        def on_tts_progress(done: int, total: int) -> None:
            progress.update(task_id, completed=done, total=total)

        synthesize_hebrew_mp3(
            hebrew_text,
            mp3_path,
            voice=voice_id,
            rate=cfg.rate,
            pronunciation_overrides=overrides,
            progress_cb=on_tts_progress,
        )

    size_mb = mp3_path.stat().st_size / (1024 * 1024)
    duration_str = _format_duration(estimate_mp3_duration_seconds(mp3_path))

    console.print(
        Panel.fit(
            f"[bold green]Done![/bold green]\n"
            f"[bold]MP3:[/bold] {mp3_path}\n"
            f"[bold]Transcript:[/bold] {txt_path}\n"
            f"[bold]Size:[/bold] {size_mb:.2f} MB   [bold]Est. length:[/bold] ~{duration_str}",
            border_style="green",
        )
    )

    if open_folder and sys.platform == "win32":
        try:
            subprocess.Popen(["explorer", f"/select,{mp3_path}"])
        except OSError:
            pass

    return txt_path, mp3_path


def main() -> int:
    _configure_stdio()
    console = Console()
    parser = _build_parser()
    args = parser.parse_args()

    cfg = load_config()
    if args.engine:
        cfg.engine = args.engine
    if args.voice:
        cfg.voice = args.voice
    if args.rate:
        cfg.rate = _normalize_rate(args.rate)
    if args.output_dir:
        cfg.output_dir = Path(args.output_dir)

    interactive = args.input_file is None and args.text is None
    should_pause = (getattr(sys, "frozen", False) or interactive) and not args.no_pause

    try:
        if interactive:
            input_path, pasted_text, base_name, voice, rate = _prompt_interactive(console, cfg)
            cfg.voice = voice
            cfg.rate = rate
        else:
            input_path = Path(args.input_file) if args.input_file else None
            pasted_text = args.text
            if args.name:
                base_name = args.name
            elif input_path is not None:
                base_name = input_path.stem
            else:
                base_name = f"text_{datetime.now().strftime('%Y%m%d_%H%M')}"

        run_pipeline(
            console,
            cfg,
            input_file=input_path,
            raw_text=pasted_text,
            base_name=base_name,
            skip_translate=args.skip_translate,
            force_translate=args.force_translate,
            open_folder=cfg.open_folder and not args.no_open,
        )
        exit_code = 0
    except (ExtractionError, TranslationError, TTSError) as exc:
        console.print(f"\n[bold red]Error:[/bold red] {exc}")
        exit_code = 1
    except KeyboardInterrupt:
        console.print("\n[yellow]Cancelled by user.[/yellow] Any translation progress is cached for resume.")
        exit_code = 130
    except Exception as exc:
        console.print(f"\n[bold red]Unexpected error:[/bold red] {exc}")
        exit_code = 1

    if should_pause:
        try:
            input("\nPress Enter to close...")
        except EOFError:
            pass
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
