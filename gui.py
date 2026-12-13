"""Desktop GUI for Hebrew Audiobook Generator (CustomTkinter, EN / Hebrew UI)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Dict, Optional

import customtkinter as ctk

from src.config import (
    AppConfig,
    load_config,
    load_pronunciation_overrides,
    save_config,
)
from src.extractor import (
    ExtractionError,
    ScannedPDFError,
    clean_text,
    extract_text_from_file,
    is_image_file,
)
from src.translator import (
    TranslationError,
    is_mostly_hebrew,
    ocr_and_translate_with_gemini,
    translate_to_hebrew,
)
from src.tts import TTSError, estimate_mp3_duration_seconds, synthesize_hebrew_mp3


UI_TEXT: Dict[str, Dict[str, str]] = {
    "en": {
        "window_title": "Hebrew Audiobook Generator",
        "title": "Hebrew Audiobook Generator",
        "subtitle": "Translate PDF, EPUB, DOCX, TXT, or pasted text into natural Israeli Hebrew MP3 + Transcript",
        "tab_file": "Document File",
        "tab_text": "Paste Text",
        "file_prompt": "Choose a .pdf, .epub, .docx, .txt, .md, or image (.png/.jpg) file (or drag one onto hebrew-audio.exe):",
        "file_placeholder": "No file selected yet...",
        "browse_file": "Browse File...",
        "file_tip": "Tip: Text PDFs, EPUBs, Word docs, and text files work offline; scanned PDFs & page photos work with a free Gemini key.",
        "paste_clipboard": "Paste from Clipboard",
        "clear": "Clear",
        "voice_label": "Hebrew Voice:",
        "voice_male": "Male (Avri)",
        "voice_female": "Female (Hila)",
        "speed_prefix": "Speed:",
        "translator_label": "Translator:",
        "eng_auto": "Auto",
        "eng_google": "Google (Free)",
        "eng_gemini": "Gemini API",
        "already_hebrew": "Already Hebrew",
        "auto_fallback": "Auto-fallback to Google",
        "gemini_key_label": "Gemini Key (opt.):",
        "gemini_key_placeholder": "Leave blank for zero-config free Google Translate (optional free key from aistudio.google.com)",
        "show": "Show",
        "hide": "Hide",
        "save_defaults": "Save Defaults",
        "output_name_label": "Output Name:",
        "output_name_placeholder": "Auto-filled from file name",
        "output_folder_label": "Output Folder:",
        "convert_btn": "Translate & Generate Hebrew MP3",
        "working_btn": "Working...",
        "ready_status": "Ready. Choose a file or paste text, then click Translate & Generate Hebrew MP3.",
        "open_folder": "Open Output Folder",
        "play_mp3": "Play MP3",
        "open_txt": "Open Hebrew .txt",
        "help_title": "Get a Free Gemini API Key",
        "help_body": (
            "A free Gemini API key gives much more natural Israeli Hebrew translation.\n\n"
            "How to get yours (takes ~30 seconds, no credit card needed):\n"
            "1. Open Google AI Studio (aistudio.google.com/apikey)\n"
            "2. Sign in with your Google account and click 'Create API key'\n"
            "3. Copy the key, paste it into the Gemini Key box here, and click 'Save Defaults'\n\n"
            "Open Google AI Studio in your browser now?"
        ),
        "saved_defaults": "Saved default settings to {path}",
        "selected_file": "Selected: {name} ({kb:,.1f} KB)",
        "no_file_title": "No File Selected",
        "no_file_msg": "Please choose a document file or switch to the Paste Text tab.",
        "not_found_title": "File Not Found",
        "not_found_msg": "Could not find file:\n{path}",
        "no_text_title": "No Text Entered",
        "no_text_msg": "Please paste some text to translate.",
        "missing_key_title": "Missing Gemini API Key",
        "missing_key_msg": (
            "You selected Gemini API, but the Gemini Key box is empty.\n\n"
            "Either paste your free Gemini API key (click '?' for instructions) or switch Translator to 'Auto' / 'Google (Free)'."
        ),
        "done_prefix": "Done! ",
        "done_fallback_prefix": "Done (used Google Translate fallback)! ",
        "saved_summary": "{prefix}Saved {name} ({mb:.2f} MB, ~{dur})",
        "fallback_popup_title": "Used Free Fallback",
        "fallback_popup_body": "{warn}\n\nYour MP3 and transcript were still generated successfully.",
        "failed_status": "Failed — see error details.",
    },
    "he": {
        "window_title": "מחולל ספרי שמע בעברית",
        "title": "מחולל ספרי שמע בעברית",
        "subtitle": "תרגום קובצי PDF, EPUB, DOCX, TXT או טקסט מודבק לעברית טבעית + קובץ MP3 ותמלול",
        "tab_file": "קובץ מסמך",
        "tab_text": "הדבקת טקסט",
        "file_prompt": "בחר קובץ .pdf, .epub, .docx, .txt, .md או תמונה (.png/.jpg) (או גרור קובץ על hebrew-audio.exe):",
        "file_placeholder": "לא נבחר קובץ...",
        "browse_file": "בחר קובץ...",
        "file_tip": "טיפ: מסמכים רגילים עובדים מיד; קובצי PDF סרוקים ותמונות של עמודים נתמכים עם מפתח Gemini חינמי.",
        "paste_clipboard": "הדבק מהלוח",
        "clear": "נקה",
        "voice_label": "קול בעברית:",
        "voice_male": "גבר (אברי)",
        "voice_female": "אישה (הילה)",
        "speed_prefix": "מהירות:",
        "translator_label": "מנוע תרגום:",
        "eng_auto": "אוטומטי",
        "eng_google": "גוגל (חינם)",
        "eng_gemini": "Gemini API",
        "already_hebrew": "כבר בעברית",
        "auto_fallback": "מעבר אוטומטי לגוגל",
        "gemini_key_label": "מפתח Gemini:",
        "gemini_key_placeholder": "אופציונלי — השאר ריק לתרגום חינמי בגוגל, או הדבק מפתח חינמי מ-aistudio.google.com",
        "show": "הצג",
        "hide": "הסתר",
        "save_defaults": "שמור הגדרות",
        "output_name_label": "שם קובץ פלט:",
        "output_name_placeholder": "ממולא אוטומטית משם הקובץ",
        "output_folder_label": "תיקיית פלט:",
        "convert_btn": "תרגם וצור קובץ MP3 בעברית",
        "working_btn": "מעבד...",
        "ready_status": "מוכן. בחר קובץ או הדבק טקסט, ולחץ על 'תרגם וצור קובץ MP3 בעברית'.",
        "open_folder": "פתח תיקיית פלט",
        "play_mp3": "נגן MP3",
        "open_txt": "פתח תמלול .txt",
        "help_title": "איך להשיג מפתח Gemini חינמי",
        "help_body": (
            "מפתח Gemini חינמי נותן תרגום טבעי ומדויק הרבה יותר לעברית ישראלית.\n\n"
            "איך להשיג מפתח (לוקח כ-30 שניות, ללא כרטיס אשראי):\n"
            "1. פתח את Google AI Studio (aistudio.google.com/apikey)\n"
            "2. התחבר עם חשבון הגוגל שלך ולחץ על 'Create API key'\n"
            "3. העתק את המפתח, הדבק אותו כאן בשדה 'מפתח Gemini' ולחץ 'שמור הגדרות'\n\n"
            "לפתוח את Google AI Studio בדפדפן עכשיו?"
        ),
        "saved_defaults": "ההגדרות נשמרו אל {path}",
        "selected_file": "נבחר: {name} ({kb:,.1f} KB)",
        "no_file_title": "לא נבחר קובץ",
        "no_file_msg": "אנא בחר קובץ מסמך או עבור ללשונית 'הדבקת טקסט'.",
        "not_found_title": "הקובץ לא נמצא",
        "not_found_msg": "לא ניתן למצוא את הקובץ:\n{path}",
        "no_text_title": "לא הוזן טקסט",
        "no_text_msg": "אנא הדבק טקסט לתרגום.",
        "missing_key_title": "חסר מפתח Gemini API",
        "missing_key_msg": (
            "בחרת במנוע Gemini API, אבל שדה המפתח ריק.\n\n"
            "הדבק מפתח Gemini חינמי (לחץ על '?' להסבר) או שנה את מנוע התרגום ל-'אוטומטי' / 'גוגל (חינם)'."
        ),
        "done_prefix": "הושלם! ",
        "done_fallback_prefix": "הושלם (בוצע מעבר אוטומטי לגוגל)! ",
        "saved_summary": "{prefix}נשמר {name} ({mb:.2f} MB, ~{dur})",
        "fallback_popup_title": "בוצע מעבר לתרגום חינמי",
        "fallback_popup_body": "{warn}\n\nקובץ ה-MP3 והתמלול עדיין נוצרו בהצלחה.",
        "failed_status": "נכשל — ראה פרטי שגיאה.",
    },
}


def _inject_windows_ssl() -> None:
    try:
        import truststore

        truststore.inject_into_ssl()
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


def _rate_to_int(rate_str: str) -> int:
    m = re.search(r"([+-]?\d+)", rate_str or "0")
    val = int(m.group(1)) if m else 0
    return max(-20, min(30, val))


def _int_to_rate(val: int) -> str:
    v = int(round(val / 5) * 5)
    return f"+{v}%" if v >= 0 else f"{v}%"


class HebrewAudiobookApp(ctk.CTk):
    def __init__(self, initial_file: Optional[Path] = None) -> None:
        super().__init__()

        self.cfg: AppConfig = load_config()
        self.ui_lang: str = self.cfg.ui_lang if self.cfg.ui_lang in UI_TEXT else "en"
        self.active_mode: str = "file"  # "file" | "text"
        self.voice_code: str = "female" if self.cfg.voice.lower() == "female" else "male"
        self.engine_code: str = self.cfg.engine if self.cfg.engine in {"auto", "google", "gemini"} else "auto"

        self.selected_file: Optional[Path] = None
        self.last_mp3_path: Optional[Path] = None
        self.last_txt_path: Optional[Path] = None
        self.is_running: bool = False
        self._show_key: bool = False

        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")

        self.geometry("770x725")
        self.minsize(690, 660)

        self._build_ui()
        self._load_initial_values(initial_file)
        self._apply_language(self.ui_lang)

    def report_callback_exception(self, exc, val, tb) -> None:
        messagebox.showerror("Application Error", f"{val}")

    def _t(self, key: str) -> str:
        return UI_TEXT[self.ui_lang][key]

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header + top-right EN | עברית switch
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=20, pady=(16, 6), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(
            header,
            text="",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        self.title_label.grid(row=0, column=0, sticky="w")

        self.lang_var = ctk.StringVar(value="עברית" if self.ui_lang == "he" else "EN")
        self.lang_switch = ctk.CTkSegmentedButton(
            header,
            values=["EN", "עברית"],
            variable=self.lang_var,
            width=110,
            command=self._on_language_switch,
        )
        self.lang_switch.grid(row=0, column=1, sticky="e", padx=(10, 0))

        self.subtitle_label = ctk.CTkLabel(
            header,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
        )
        self.subtitle_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))

        # Input Mode Switcher + Container (replaces CTkTabview so tab labels translate cleanly)
        input_card = ctk.CTkFrame(self)
        input_card.grid(row=1, column=0, padx=20, pady=(4, 8), sticky="nsew")
        input_card.grid_columnconfigure(0, weight=1)
        input_card.grid_rowconfigure(1, weight=1)

        self.mode_var = ctk.StringVar()
        self.mode_seg = ctk.CTkSegmentedButton(
            input_card,
            values=["Document File", "Paste Text"],
            variable=self.mode_var,
            command=self._on_mode_change,
        )
        self.mode_seg.grid(row=0, column=0, pady=(10, 6))

        # --- File Frame ---
        self.file_frame = ctk.CTkFrame(input_card, fg_color="transparent")
        self.file_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))
        self.file_frame.grid_columnconfigure(0, weight=1)

        self.file_prompt_label = ctk.CTkLabel(
            self.file_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray35", "gray75"),
        )
        self.file_prompt_label.grid(row=0, column=0, columnspan=2, sticky="w", padx=4, pady=(8, 6))

        self.file_entry = ctk.CTkEntry(self.file_frame, height=36)
        self.file_entry.grid(row=1, column=0, sticky="ew", padx=(4, 8), pady=4)

        self.browse_file_btn = ctk.CTkButton(
            self.file_frame,
            text="",
            width=130,
            height=36,
            command=self._browse_file,
        )
        self.browse_file_btn.grid(row=1, column=1, padx=(0, 4), pady=4)

        self.file_info_label = ctk.CTkLabel(
            self.file_frame,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("gray45", "gray65"),
        )
        self.file_info_label.grid(row=2, column=0, columnspan=2, sticky="w", padx=4, pady=(6, 4))

        # --- Paste Text Frame ---
        self.text_frame = ctk.CTkFrame(input_card, fg_color="transparent")
        self.text_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))
        self.text_frame.grid_columnconfigure(0, weight=1)
        self.text_frame.grid_rowconfigure(0, weight=1)

        self.textbox = ctk.CTkTextbox(self.text_frame, height=130, wrap="word")
        self.textbox.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=4, pady=(4, 6))

        btn_row = ctk.CTkFrame(self.text_frame, fg_color="transparent")
        btn_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=4, pady=(0, 2))
        self.paste_btn = ctk.CTkButton(
            btn_row,
            text="",
            width=150,
            height=28,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._paste_clipboard,
        )
        self.paste_btn.pack(side="left", padx=(0, 8))
        self.clear_btn = ctk.CTkButton(
            btn_row,
            text="",
            width=80,
            height=28,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=lambda: self.textbox.delete("1.0", "end"),
        )
        self.clear_btn.pack(side="left")

        # Settings Card
        opts = ctk.CTkFrame(self)
        opts.grid(row=2, column=0, padx=20, pady=6, sticky="ew")
        opts.grid_columnconfigure(1, weight=1)
        opts.grid_columnconfigure(3, weight=1)

        # Row 0: Voice + Speed
        self.voice_title_label = ctk.CTkLabel(opts, text="", font=ctk.CTkFont(weight="bold"))
        self.voice_title_label.grid(row=0, column=0, padx=(14, 8), pady=(12, 6), sticky="w")

        self.voice_var = ctk.StringVar()
        self.voice_seg = ctk.CTkSegmentedButton(
            opts,
            values=["Male (Avri)", "Female (Hila)"],
            variable=self.voice_var,
            command=self._on_voice_change,
        )
        self.voice_seg.grid(row=0, column=1, padx=(0, 14), pady=(12, 6), sticky="w")

        self.speed_label = ctk.CTkLabel(opts, text="", font=ctk.CTkFont(weight="bold"))
        self.speed_label.grid(row=0, column=2, padx=(8, 8), pady=(12, 6), sticky="w")

        self.speed_slider = ctk.CTkSlider(
            opts,
            from_=-20,
            to=30,
            number_of_steps=10,
            command=self._on_speed_change,
        )
        self.speed_slider.grid(row=0, column=3, padx=(0, 14), pady=(12, 6), sticky="ew")

        # Row 1: Engine + Checkboxes
        self.translator_title_label = ctk.CTkLabel(opts, text="", font=ctk.CTkFont(weight="bold"))
        self.translator_title_label.grid(row=1, column=0, padx=(14, 8), pady=6, sticky="w")

        self.engine_var = ctk.StringVar()
        self.engine_seg = ctk.CTkSegmentedButton(
            opts,
            values=["Auto", "Google (Free)", "Gemini API"],
            variable=self.engine_var,
            command=self._on_engine_change,
        )
        self.engine_seg.grid(row=1, column=1, padx=(0, 14), pady=6, sticky="w")

        self.skip_translate_var = ctk.BooleanVar(value=False)
        self.auto_fallback_var = ctk.BooleanVar(value=True)

        checks_frame = ctk.CTkFrame(opts, fg_color="transparent")
        checks_frame.grid(row=1, column=2, columnspan=2, padx=(8, 14), pady=6, sticky="w")
        self.already_hebrew_cb = ctk.CTkCheckBox(
            checks_frame,
            text="",
            variable=self.skip_translate_var,
        )
        self.already_hebrew_cb.pack(side="left", padx=(0, 12))
        self.auto_fallback_cb = ctk.CTkCheckBox(
            checks_frame,
            text="",
            variable=self.auto_fallback_var,
        )
        self.auto_fallback_cb.pack(side="left")

        # Row 2: Optional Gemini API Key + ? helper
        self.gemini_key_title_label = ctk.CTkLabel(opts, text="", font=ctk.CTkFont(weight="bold"))
        self.gemini_key_title_label.grid(row=2, column=0, padx=(14, 8), pady=6, sticky="w")

        key_frame = ctk.CTkFrame(opts, fg_color="transparent")
        key_frame.grid(row=2, column=1, columnspan=3, padx=(0, 14), pady=6, sticky="ew")
        key_frame.grid_columnconfigure(0, weight=1)

        self.api_key_entry = ctk.CTkEntry(key_frame, show="*")
        self.api_key_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            key_frame,
            text="?",
            width=32,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._show_api_key_help,
        ).grid(row=0, column=1, padx=(0, 6))

        self.toggle_key_btn = ctk.CTkButton(
            key_frame,
            text="",
            width=56,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._toggle_api_key_visibility,
        )
        self.toggle_key_btn.grid(row=0, column=2, padx=(0, 6))

        self.save_defaults_btn = ctk.CTkButton(
            key_frame,
            text="",
            width=105,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._save_defaults_clicked,
        )
        self.save_defaults_btn.grid(row=0, column=3)

        # Row 3: Output Name & Folder
        self.output_name_title_label = ctk.CTkLabel(opts, text="", font=ctk.CTkFont(weight="bold"))
        self.output_name_title_label.grid(row=3, column=0, padx=(14, 8), pady=(6, 12), sticky="w")
        self.name_entry = ctk.CTkEntry(opts)
        self.name_entry.grid(row=3, column=1, padx=(0, 14), pady=(6, 12), sticky="ew")

        self.output_folder_title_label = ctk.CTkLabel(opts, text="", font=ctk.CTkFont(weight="bold"))
        self.output_folder_title_label.grid(row=3, column=2, padx=(8, 8), pady=(6, 12), sticky="w")

        out_frame = ctk.CTkFrame(opts, fg_color="transparent")
        out_frame.grid(row=3, column=3, padx=(0, 14), pady=(6, 12), sticky="ew")
        out_frame.grid_columnconfigure(0, weight=1)

        self.out_dir_entry = ctk.CTkEntry(out_frame)
        self.out_dir_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(
            out_frame,
            text="...",
            width=36,
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._browse_output_dir,
        ).grid(row=0, column=1)

        # Primary Convert Button
        self.convert_btn = ctk.CTkButton(
            self,
            text="",
            height=44,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._start_conversion,
        )
        self.convert_btn.grid(row=3, column=0, padx=20, pady=(8, 6), sticky="ew")

        # Progress & Result Panel
        status_card = ctk.CTkFrame(self)
        status_card.grid(row=4, column=0, padx=20, pady=(4, 16), sticky="ew")
        status_card.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            status_card,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=12),
        )
        self.status_label.grid(row=0, column=0, padx=14, pady=(10, 6), sticky="ew")

        self.progress_bar = ctk.CTkProgressBar(status_card)
        self.progress_bar.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")
        self.progress_bar.set(0)

        self.result_label = ctk.CTkLabel(
            status_card,
            text="",
            anchor="w",
            justify="left",
            font=ctk.CTkFont(size=12),
            text_color=("gray30", "gray80"),
        )
        self.result_label.grid(row=2, column=0, padx=14, pady=(0, 6), sticky="ew")

        actions = ctk.CTkFrame(status_card, fg_color="transparent")
        actions.grid(row=3, column=0, padx=14, pady=(0, 12), sticky="w")

        self.open_folder_btn = ctk.CTkButton(
            actions,
            text="",
            width=160,
            state="disabled",
            command=self._open_output_folder,
        )
        self.open_folder_btn.pack(side="left", padx=(0, 8))

        self.play_mp3_btn = ctk.CTkButton(
            actions,
            text="",
            width=110,
            state="disabled",
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._play_mp3,
        )
        self.play_mp3_btn.pack(side="left", padx=(0, 8))

        self.open_txt_btn = ctk.CTkButton(
            actions,
            text="",
            width=135,
            state="disabled",
            fg_color=("gray75", "gray30"),
            text_color=("gray10", "gray95"),
            hover_color=("gray65", "gray40"),
            command=self._open_txt,
        )
        self.open_txt_btn.pack(side="left")

        self._show_active_input_frame()

    def _load_initial_values(self, initial_file: Optional[Path]) -> None:
        speed_int = _rate_to_int(self.cfg.rate)
        self.speed_slider.set(speed_int)
        self.auto_fallback_var.set(self.cfg.auto_fallback)

        if self.cfg.gemini_api_key:
            self.api_key_entry.insert(0, self.cfg.gemini_api_key)

        self.out_dir_entry.insert(0, str(self.cfg.resolved_output_dir))

        if initial_file is not None and initial_file.is_file():
            self._set_selected_file(initial_file)

    def _apply_language(self, lang: str) -> None:
        self.ui_lang = lang
        self.cfg.ui_lang = lang
        t = UI_TEXT[lang]

        self.title(t["window_title"])
        self.title_label.configure(text=t["title"])
        self.subtitle_label.configure(text=t["subtitle"])

        # Mode switcher
        mode_vals = [t["tab_file"], t["tab_text"]]
        self.mode_seg.configure(values=mode_vals)
        self.mode_var.set(t["tab_file"] if self.active_mode == "file" else t["tab_text"])

        # File tab
        self.file_prompt_label.configure(text=t["file_prompt"])
        if not self.file_entry.get():
            self.file_entry.configure(placeholder_text=t["file_placeholder"])
        self.browse_file_btn.configure(text=t["browse_file"])
        if self.selected_file is not None and self.selected_file.is_file():
            size_kb = self.selected_file.stat().st_size / 1024
            self.file_info_label.configure(
                text=t["selected_file"].format(name=self.selected_file.name, kb=size_kb)
            )
        else:
            self.file_info_label.configure(text=t["file_tip"])

        # Paste tab
        self.paste_btn.configure(text=t["paste_clipboard"])
        self.clear_btn.configure(text=t["clear"])

        # Voice & speed
        self.voice_title_label.configure(text=t["voice_label"])
        voice_vals = [t["voice_male"], t["voice_female"]]
        self.voice_seg.configure(values=voice_vals)
        self.voice_var.set(t["voice_female"] if self.voice_code == "female" else t["voice_male"])
        self._on_speed_change(self.speed_slider.get())

        # Translator & checkboxes
        self.translator_title_label.configure(text=t["translator_label"])
        eng_vals = [t["eng_auto"], t["eng_google"], t["eng_gemini"]]
        self.engine_seg.configure(values=eng_vals)
        eng_label_map = {"auto": t["eng_auto"], "google": t["eng_google"], "gemini": t["eng_gemini"]}
        self.engine_var.set(eng_label_map.get(self.engine_code, t["eng_auto"]))

        self.already_hebrew_cb.configure(text=t["already_hebrew"])
        self.auto_fallback_cb.configure(text=t["auto_fallback"])

        # API key & output fields
        self.gemini_key_title_label.configure(text=t["gemini_key_label"])
        if not self.api_key_entry.get():
            self.api_key_entry.configure(placeholder_text=t["gemini_key_placeholder"])
        self.toggle_key_btn.configure(text=t["hide"] if self._show_key else t["show"])
        self.save_defaults_btn.configure(text=t["save_defaults"])

        self.output_name_title_label.configure(text=t["output_name_label"])
        if not self.name_entry.get():
            self.name_entry.configure(placeholder_text=t["output_name_placeholder"])
        self.output_folder_title_label.configure(text=t["output_folder_label"])

        # Primary button & bottom actions
        self.convert_btn.configure(text=t["working_btn"] if self.is_running else t["convert_btn"])
        if not self.is_running and self.last_mp3_path is None:
            self.status_label.configure(text=t["ready_status"])
        self.open_folder_btn.configure(text=t["open_folder"])
        self.play_mp3_btn.configure(text=t["play_mp3"])
        self.open_txt_btn.configure(text=t["open_txt"])

    def _on_language_switch(self, chosen: str) -> None:
        new_lang = "he" if chosen == "עברית" else "en"
        self._apply_language(new_lang)
        try:
            save_config(self._sync_cfg_from_ui())
        except Exception:
            pass

    def _on_mode_change(self, chosen: str) -> None:
        self.active_mode = "text" if chosen == self._t("tab_text") else "file"
        self._show_active_input_frame()

    def _show_active_input_frame(self) -> None:
        if self.active_mode == "text":
            self.file_frame.grid_remove()
            self.text_frame.grid()
        else:
            self.text_frame.grid_remove()
            self.file_frame.grid()

    def _on_voice_change(self, chosen: str) -> None:
        self.voice_code = "female" if chosen == self._t("voice_female") else "male"

    def _on_engine_change(self, chosen: str) -> None:
        t = UI_TEXT[self.ui_lang]
        if chosen == t["eng_google"]:
            self.engine_code = "google"
        elif chosen == t["eng_gemini"]:
            self.engine_code = "gemini"
        else:
            self.engine_code = "auto"

    def _on_speed_change(self, value: float) -> None:
        rate_str = _int_to_rate(int(round(value)))
        self.speed_label.configure(text=f"{self._t('speed_prefix')} {rate_str}")

    def _toggle_api_key_visibility(self) -> None:
        self._show_key = not self._show_key
        self.api_key_entry.configure(show="" if self._show_key else "*")
        self.toggle_key_btn.configure(text=self._t("hide") if self._show_key else self._t("show"))

    def _show_api_key_help(self) -> None:
        url = "https://aistudio.google.com/apikey"
        open_now = messagebox.askyesno(self._t("help_title"), self._t("help_body"))
        if open_now:
            webbrowser.open(url)

    def _browse_file(self) -> None:
        path_str = filedialog.askopenfilename(
            title=self._t("browse_file"),
            filetypes=[
                ("Supported Files", "*.pdf *.epub *.docx *.txt *.md *.png *.jpg *.jpeg *.webp"),
                ("PDF Files", "*.pdf"),
                ("Images (requires Gemini key)", "*.png *.jpg *.jpeg *.webp"),
                ("EPUB Books", "*.epub"),
                ("Word Documents", "*.docx"),
                ("Text Files", "*.txt *.md"),
                ("All Files", "*.*"),
            ],
        )
        if path_str:
            self._set_selected_file(Path(path_str))

    def _set_selected_file(self, path: Path) -> None:
        self.selected_file = path
        self.active_mode = "file"
        self._show_active_input_frame()
        self.file_entry.delete(0, "end")
        self.file_entry.insert(0, str(path))
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, path.stem)
        size_kb = path.stat().st_size / 1024
        self.file_info_label.configure(
            text=self._t("selected_file").format(name=path.name, kb=size_kb)
        )

    def _paste_clipboard(self) -> None:
        try:
            clip = self.clipboard_get()
        except Exception:
            return
        if clip:
            self.textbox.delete("1.0", "end")
            self.textbox.insert("1.0", clip)

    def _browse_output_dir(self) -> None:
        chosen = filedialog.askdirectory(
            title=self._t("output_folder_label"),
            initialdir=self.out_dir_entry.get().strip() or str(self.cfg.resolved_output_dir),
        )
        if chosen:
            self.out_dir_entry.delete(0, "end")
            self.out_dir_entry.insert(0, chosen)

    def _sync_cfg_from_ui(self) -> AppConfig:
        self.cfg.voice = self.voice_code
        self.cfg.rate = _int_to_rate(int(round(self.speed_slider.get())))
        self.cfg.engine = self.engine_code
        self.cfg.auto_fallback = self.auto_fallback_var.get()
        self.cfg.ui_lang = self.ui_lang
        self.cfg.gemini_api_key = self.api_key_entry.get().strip()
        out_str = self.out_dir_entry.get().strip()
        if out_str:
            self.cfg.output_dir = Path(out_str)
        return self.cfg

    def _save_defaults_clicked(self) -> None:
        cfg = self._sync_cfg_from_ui()
        path = save_config(cfg)
        self.status_label.configure(text=self._t("saved_defaults").format(path=path))

    def _set_status(self, text: str, progress: Optional[float] = None) -> None:
        def _apply() -> None:
            self.status_label.configure(text=text)
            if progress is not None:
                self.progress_bar.set(max(0.0, min(1.0, progress)))

        self.after(0, _apply)

    def _start_conversion(self) -> None:
        if self.is_running:
            return

        cfg = self._sync_cfg_from_ui()
        input_file: Optional[Path] = None
        pasted_text: Optional[str] = None

        if self.active_mode == "file":
            raw_path = self.file_entry.get().strip().strip('"').strip("'")
            if not raw_path:
                messagebox.showwarning(self._t("no_file_title"), self._t("no_file_msg"))
                return
            input_file = Path(raw_path)
            if not input_file.is_file():
                messagebox.showerror(
                    self._t("not_found_title"),
                    self._t("not_found_msg").format(path=input_file),
                )
                return
            default_name = input_file.stem
        else:
            pasted_text = self.textbox.get("1.0", "end").strip()
            if not pasted_text:
                messagebox.showwarning(self._t("no_text_title"), self._t("no_text_msg"))
                return
            default_name = f"pasted_{datetime.now().strftime('%Y%m%d_%H%M')}"

        base_name = _sanitize_filename(self.name_entry.get().strip() or default_name)
        skip_translate = self.skip_translate_var.get()

        if cfg.engine == "gemini" and not cfg.gemini_api_key:
            messagebox.showwarning(self._t("missing_key_title"), self._t("missing_key_msg"))
            return

        try:
            save_config(cfg)
        except Exception:
            pass

        self.is_running = True
        self.convert_btn.configure(state="disabled", text=self._t("working_btn"))
        self.open_folder_btn.configure(state="disabled")
        self.play_mp3_btn.configure(state="disabled")
        self.open_txt_btn.configure(state="disabled")
        self.result_label.configure(text="")
        self.progress_bar.set(0.02)

        thread = threading.Thread(
            target=self._run_worker,
            args=(cfg, input_file, pasted_text, base_name, skip_translate),
            daemon=True,
        )
        thread.start()

    def _run_worker(
        self,
        cfg: AppConfig,
        input_file: Optional[Path],
        pasted_text: Optional[str],
        base_name: str,
        skip_translate: bool,
    ) -> None:
        try:
            out_dir = cfg.resolved_output_dir
            out_dir.mkdir(parents=True, exist_ok=True)
            txt_path = out_dir / f"{base_name}_hebrew.txt"
            mp3_path = out_dir / f"{base_name}_hebrew.mp3"

            fallback_warning = ""
            used_gemini_ocr = False
            hebrew_text = ""

            self._set_status("Reading and cleaning text..." if self.ui_lang == "en" else "קורא ומנקה טקסט...", 0.05)
            if input_file is not None and is_image_file(input_file):
                if not cfg.gemini_api_key:
                    raise ExtractionError(
                        "Reading images requires a free Gemini API key (click '?' next to Gemini Key)."
                        if self.ui_lang == "en"
                        else "קריאת תמונות דורשת מפתח Gemini חינמי (לחץ על '?' ליד שדה המפתח)."
                    )
                used_gemini_ocr = True
            elif input_file is not None:
                try:
                    source_text = extract_text_from_file(input_file)
                except ScannedPDFError:
                    if not cfg.gemini_api_key:
                        raise ExtractionError(
                            f"'{input_file.name}' is a scanned/image-only PDF. "
                            "Add a free Gemini API key (click '?') to read scanned PDFs automatically."
                            if self.ui_lang == "en"
                            else f"הקובץ '{input_file.name}' הוא PDF סרוק כתמונה. "
                            "הוסף מפתח Gemini חינמי (לחץ על '?') כדי לקרוא אותו אוטומטית."
                        )
                    used_gemini_ocr = True
            else:
                source_text = clean_text(pasted_text or "")
                if not source_text:
                    raise ExtractionError("No readable text found.")

            if used_gemini_ocr and input_file is not None:
                ocr_init = (
                    f"Reading scanned pages/image via Gemini ({cfg.gemini_model})..."
                    if self.ui_lang == "en"
                    else f"קורא עמודים סרוקים/תמונה באמצעות Gemini ({cfg.gemini_model})..."
                )
                self._set_status(ocr_init, 0.10)

                def on_ocr(done: int, total: int) -> None:
                    frac = 0.10 + 0.42 * (done / max(1, total))
                    if self.ui_lang == "he":
                        self._set_status(f"מפענח ומתרגם עמודים סרוקים... ({done}/{total})", frac)
                    else:
                        self._set_status(f"Reading & translating scanned pages... ({done}/{total} batches)", frac)

                hebrew_text = ocr_and_translate_with_gemini(
                    input_file,
                    gemini_api_key=cfg.gemini_api_key,
                    gemini_model=cfg.gemini_model,
                    already_hebrew=skip_translate,
                    progress_cb=on_ocr,
                )
            else:
                words = len(source_text.split())
                if skip_translate or is_mostly_hebrew(source_text):
                    msg = (
                        f"Extracted ~{words:,} words (already Hebrew — skipping translation)..."
                        if self.ui_lang == "en"
                        else f"חולצו ~{words:,} מילים (כבר בעברית — מדלג על תרגום)..."
                    )
                    self._set_status(msg, 0.50)
                    hebrew_text = source_text
                else:
                    engine = cfg.resolved_engine
                    engine_name = f"Gemini ({cfg.gemini_model})" if engine == "gemini" else "Google Translate"
                    init_msg = (
                        f"Extracted ~{words:,} words. Translating via {engine_name}..."
                        if self.ui_lang == "en"
                        else f"חולצו ~{words:,} מילים. מתרגם באמצעות {engine_name}..."
                    )
                    self._set_status(init_msg, 0.10)

                    def on_trans(done: int, total: int) -> None:
                        frac = 0.10 + 0.42 * (done / max(1, total))
                        if self.ui_lang == "he":
                            prefix = "מעבר לגוגל תרגום" if fallback_warning else f"מתרגם ({engine_name})"
                            self._set_status(f"{prefix}... ({done}/{total})", frac)
                        else:
                            prefix = "Fallback (Google Translate)" if fallback_warning else f"Translating via {engine_name}"
                            self._set_status(f"{prefix}... ({done}/{total} chunks)", frac)

                    def on_warn(msg: str) -> None:
                        nonlocal fallback_warning
                        fallback_warning = msg
                        self._set_status(f"Warning: {msg}")

                    hebrew_text = translate_to_hebrew(
                        source_text,
                        engine=engine,
                        gemini_api_key=cfg.gemini_api_key,
                        gemini_model=cfg.gemini_model,
                        auto_fallback=cfg.auto_fallback,
                        cache_dir=out_dir / ".cache",
                        progress_cb=on_trans,
                        warning_cb=on_warn,
                    )

            txt_path.write_text(hebrew_text, encoding="utf-8-sig")

            overrides = load_pronunciation_overrides(cfg.app_dir)
            voice_id = cfg.resolved_voice_id
            tts_init = (
                f"Generating Hebrew audio ({voice_id}, {cfg.rate})..."
                if self.ui_lang == "en"
                else f"יוצר שמע בעברית ({voice_id}, {cfg.rate})..."
            )
            self._set_status(tts_init, 0.55)

            def on_tts(done: int, total: int) -> None:
                frac = 0.55 + 0.43 * (done / max(1, total))
                if self.ui_lang == "he":
                    self._set_status(f"יוצר שמע בעברית... ({done}/{total})", frac)
                else:
                    self._set_status(f"Generating Hebrew audio... ({done}/{total} chunks)", frac)

            synthesize_hebrew_mp3(
                hebrew_text,
                mp3_path,
                voice=voice_id,
                rate=cfg.rate,
                pronunciation_overrides=overrides,
                progress_cb=on_tts,
            )

            size_mb = mp3_path.stat().st_size / (1024 * 1024)
            duration_str = _format_duration(estimate_mp3_duration_seconds(mp3_path))

            self.after(
                0,
                lambda: self._on_success(
                    mp3_path, txt_path, size_mb, duration_str, fallback_warning
                ),
            )
        except (ExtractionError, TranslationError, TTSError) as exc:
            self.after(0, lambda err=str(exc): self._on_error(err))
        except Exception as exc:
            self.after(0, lambda err=str(exc): self._on_error(f"Unexpected error: {err}"))

    def _on_success(
        self,
        mp3_path: Path,
        txt_path: Path,
        size_mb: float,
        duration_str: str,
        fallback_warning: str = "",
    ) -> None:
        self.is_running = False
        self.last_mp3_path = mp3_path
        self.last_txt_path = txt_path
        self.progress_bar.set(1.0)
        self.convert_btn.configure(state="normal", text=self._t("convert_btn"))
        prefix = self._t("done_fallback_prefix") if fallback_warning else self._t("done_prefix")
        self.status_label.configure(
            text=self._t("saved_summary").format(
                prefix=prefix, name=mp3_path.name, mb=size_mb, dur=duration_str
            )
        )
        warn_line = f"Warning: {fallback_warning}\n" if fallback_warning else ""
        self.result_label.configure(
            text=f"{warn_line}MP3: {mp3_path}\nTranscript: {txt_path}"
        )
        self.open_folder_btn.configure(state="normal")
        self.play_mp3_btn.configure(state="normal")
        self.open_txt_btn.configure(state="normal")
        if fallback_warning:
            messagebox.showwarning(
                self._t("fallback_popup_title"),
                self._t("fallback_popup_body").format(warn=fallback_warning),
            )

    def _on_error(self, message: str) -> None:
        self.is_running = False
        self.progress_bar.set(0)
        self.convert_btn.configure(state="normal", text=self._t("convert_btn"))
        self.status_label.configure(text=self._t("failed_status"))
        messagebox.showerror("Error", message)

    def _open_output_folder(self) -> None:
        if self.last_mp3_path and self.last_mp3_path.is_file() and sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{self.last_mp3_path}"])
        elif self.last_mp3_path:
            os.startfile(str(self.last_mp3_path.parent))

    def _play_mp3(self) -> None:
        if self.last_mp3_path and self.last_mp3_path.is_file():
            os.startfile(str(self.last_mp3_path))

    def _open_txt(self) -> None:
        if self.last_txt_path and self.last_txt_path.is_file():
            os.startfile(str(self.last_txt_path))


def main() -> int:
    _inject_windows_ssl()
    initial_file: Optional[Path] = None
    if len(sys.argv) > 1:
        candidate = Path(sys.argv[1])
        if candidate.is_file():
            initial_file = candidate

    app = HebrewAudiobookApp(initial_file=initial_file)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
