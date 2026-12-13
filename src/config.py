"""Configuration loading for Hebrew Audiobook Generator."""

from __future__ import annotations

import configparser
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict


VOICE_MAP = {
    "male": "he-IL-AvriNeural",
    "female": "he-IL-HilaNeural",
}


def get_app_dir() -> Path:
    """Return directory containing the .exe (when frozen) or project root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path) -> Dict[str, str]:
    """Minimal .env parser (avoids extra runtime dependency)."""
    values: Dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


@dataclass
class AppConfig:
    app_dir: Path
    engine: str = "auto"  # "auto" | "google" | "gemini"
    voice: str = "male"  # "male" | "female" or full edge-tts voice ID
    rate: str = "+0%"
    output_dir: Path = Path("output")
    open_folder: bool = True
    auto_fallback: bool = True
    ui_lang: str = "en"  # "en" | "he"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    @property
    def resolved_engine(self) -> str:
        if self.engine == "auto":
            return "gemini" if self.gemini_api_key else "google"
        return self.engine

    @property
    def resolved_voice_id(self) -> str:
        return VOICE_MAP.get(self.voice.lower(), self.voice)

    @property
    def resolved_output_dir(self) -> Path:
        if self.output_dir.is_absolute():
            return self.output_dir
        return self.app_dir / self.output_dir


def load_config() -> AppConfig:
    """Load config from config.ini, .env, and environment variables."""
    app_dir = get_app_dir()
    cfg = AppConfig(app_dir=app_dir)

    config_path = app_dir / "config.ini"
    if config_path.is_file():
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(config_path, encoding="utf-8-sig")

        if parser.has_section("general"):
            sec = parser["general"]
            cfg.engine = sec.get("engine", cfg.engine).strip().lower()
            cfg.voice = sec.get("voice", cfg.voice).strip()
            cfg.rate = sec.get("rate", cfg.rate).strip()
            out_dir = sec.get("output_dir", "output").strip()
            if out_dir:
                cfg.output_dir = Path(out_dir)
            cfg.open_folder = sec.getboolean("open_folder", fallback=cfg.open_folder)
            cfg.auto_fallback = sec.getboolean("auto_fallback", fallback=cfg.auto_fallback)
            lang = sec.get("ui_lang", cfg.ui_lang).strip().lower()
            if lang in {"en", "he"}:
                cfg.ui_lang = lang

        if parser.has_section("gemini"):
            gsec = parser["gemini"]
            cfg.gemini_api_key = gsec.get("api_key", "").strip()
            cfg.gemini_model = gsec.get("model", cfg.gemini_model).strip() or cfg.gemini_model

    # .env file next to .exe / script overrides empty key
    dotenv_vals = _load_dotenv_file(app_dir / ".env")
    if not cfg.gemini_api_key:
        cfg.gemini_api_key = dotenv_vals.get("GEMINI_API_KEY", "").strip()

    # Process environment variable takes precedence if set
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        cfg.gemini_api_key = env_key

    return cfg


def save_config(cfg: AppConfig) -> Path:
    """Persist current settings to config.ini next to the .exe / script."""
    config_path = cfg.app_dir / "config.ini"
    parser = configparser.ConfigParser(interpolation=None)
    parser["general"] = {
        "engine": cfg.engine,
        "voice": cfg.voice,
        "rate": cfg.rate,
        "output_dir": str(cfg.output_dir),
        "open_folder": str(cfg.open_folder).lower(),
        "auto_fallback": str(cfg.auto_fallback).lower(),
        "ui_lang": cfg.ui_lang,
    }
    parser["gemini"] = {
        "api_key": cfg.gemini_api_key,
        "model": cfg.gemini_model,
    }
    with config_path.open("w", encoding="utf-8") as fh:
        parser.write(fh)
    return config_path


def load_pronunciation_overrides(app_dir: Path | None = None) -> Dict[str, str]:
    """Load optional pronunciation.json word replacements for TTS."""
    base = app_dir or get_app_dir()
    path = base / "pronunciation.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        str(k): str(v)
        for k, v in data.items()
        if not str(k).startswith("_") and str(k).strip()
    }
