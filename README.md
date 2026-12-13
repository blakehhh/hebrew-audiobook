# Hebrew Audiobook Generator (`hebrew-audio.exe`)

Desktop GUI app (and CLI) that translates English text (`.pdf`, `.epub`, `.docx`, `.txt`, `.md`, pasted text, or scanned PDFs/page images) into natural Israeli Hebrew and turns it into a single `.mp3` audiobook plus a Hebrew `.txt` transcript — completely free, no `ffmpeg` required.

## Quick Start (GUI)
- **Download** the latest Windows `.exe` from **Releases** (or build it yourself with `.\build_exe.ps1`).
- **Double-click** `hebrew-audio.exe` to open the desktop app (includes a top-right **`EN | עברית`** UI language switch).
- **Or drag & drop** any `.pdf`, `.epub`, `.docx`, `.txt`, `.png`, or `.jpg` file onto `hebrew-audio.exe` to pre-load it automatically.
- Pick **Male (Avri)** or **Female (Hila)** voice, adjust speed (`-20%` to `+30%`), and click **Translate & Generate Hebrew MP3**.
- When finished, click **Open Output Folder**, **Play MP3**, or **Open Hebrew .txt**.

## Optional: Free Gemini API Key (Better Hebrew + Scanned PDFs/Images)
By default, the app works **zero-config** using free Google Translate.
For much more natural, everyday Israeli Hebrew — plus automatic OCR on scanned PDFs and photos of book pages:
1. Click the **`?`** button next to **Gemini Key (opt.)** inside the app (or visit [Google AI Studio](https://aistudio.google.com/apikey)).
2. Paste your free key into **Gemini Key (opt.)** and click **Save Defaults** (saves to `config.ini` next to `hebrew-audio.exe`).
3. Keep **Auto-fallback to Google** ticked so if Gemini ever hits a rate limit, it warns you and finishes automatically with free Google Translate.

## Optional: Fixing Hebrew Pronunciation
If the voice ever mispronounces a specific name or Hebrew homograph:
1. Copy `pronunciation.example.json` to `pronunciation.json` next to `hebrew-audio.exe`.
2. Add word mappings (e.g., vowelized with nikud or phonetic spelling):
```json
{
  "ספר": "סֵפֶר"
}
```
This only affects spoken audio — the saved `.txt` transcript stays clean.

## CLI Mode (Optional)
You can still run the terminal CLI directly with Python:
```powershell
.\.venv\Scripts\python.exe hebrew_audio.py "article.pdf" --voice female --rate +10%
```

## Rebuilding the `.exe`
```powershell
.\build_exe.ps1
```
