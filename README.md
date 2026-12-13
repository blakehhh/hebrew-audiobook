# Hebrew Audiobook Generator / מחולל ספרי שמע בעברית

[עברית](#עברית) | [English](#english)

---

<div dir="rtl">

## עברית

תוכנת שולחן עבודה ל-Windows שמתרגמת טקסטים, קובצי PDF, ספרים (EPUB), מסמכי Word, וכן **קובצי PDF סרוקים ותמונות של עמודים** לעברית ישראלית טבעית, והופכת אותם לקובץ MP3 אחד + קובץ תמלול (`.txt`) — בחינם וללא צורך בהתקנת `ffmpeg`.

### הורדה והפעלה מהירה
1. הורד את הגרסה האחרונה מ-[דף ההורדות (Releases)](https://github.com/blakehhh/hebrew-audiobook/releases/latest) (מומלץ להוריד את קובץ ה-`.zip` ולחלץ אותו).
2. לחץ פעמיים על `hebrew-audio.exe` (אפשר להחליף את שפת הממשק בין **עברית** ל-**EN** בפינה הימנית העליונה).
3. בחר קובץ (`.pdf`, `.epub`, `.docx`, `.txt`, `.png`, `.jpg`) או הדבק טקסט ישירות — או פשוט גרור קובץ ישירות על `hebrew-audio.exe`.
4. בחר קול (**גבר — אברי** או **אישה — הילה**) ומהירות (`-20%` עד `+30%`), ולחץ **תרגם וצור קובץ MP3 בעברית**.

### מומלץ: מפתח Gemini חינמי (עברית טבעית יותר + קריאת PDF סרוק ותמונות)
כברירת מחדל התוכנה עובדת מיד ללא הגדרה עם Google Translate בחינם.
לתרגום טבעי ומדויק הרבה יותר (כולל ראשי תיבות, שמות וביטויים) ולקריאה אוטומטית של קובצי PDF סרוקים ותמונות של עמודים:
1. לחץ על כפתור **`?`** ליד השדה **מפתח Gemini** בתוך התוכנה (או היכנס אל [Google AI Studio](https://aistudio.google.com/apikey)).
2. צור מפתח חינמי (ללא כרטיס אשראי), הדבק אותו בתוכנה ולחץ **שמור הגדרות**.
3. השאר את **מעבר אוטומטי לגוגל** מסומן — אם אי פעם תגיע למגבלת הקצב של Gemini, התוכנה תציג אזהרה ותשלים את התרגום אוטומטית עם גוגל חינם.

### אופציונלי: תיקון הגייה למילים ספציפיות
שנה את השם של `pronunciation.example.json` ל-`pronunciation.json` ליד `hebrew-audio.exe` והוסף צמדים של מילה ← הגייה רצויה. השינוי משפיע רק על השמע; קובץ ה-`.txt` נשאר נקי.

</div>

---

## English

Desktop GUI app (and CLI) for Windows that translates English (or Hebrew) text — `.pdf`, `.epub`, `.docx`, `.txt`, `.md`, pasted text, plus **scanned PDFs & page photos** — into natural Israeli Hebrew and generates a single `.mp3` audiobook plus a UTF-8 Hebrew `.txt` transcript. Completely free, no `ffmpeg` required.

### Quick Start (GUI)
1. **Download** the latest Windows build from **[Releases](https://github.com/blakehhh/hebrew-audiobook/releases/latest)** (recommended: download the `.zip` and extract it).
2. **Double-click** `hebrew-audio.exe` to open the desktop app (includes a top-right **`EN | עברית`** UI language switch).
3. **Or drag & drop** any `.pdf`, `.epub`, `.docx`, `.txt`, `.png`, or `.jpg` file onto `hebrew-audio.exe` to pre-load it automatically.
4. Pick **Male (Avri)** or **Female (Hila)** voice, adjust speed (`-20%` to `+30%`), and click **Translate & Generate Hebrew MP3**.
5. When finished, click **Open Output Folder**, **Play MP3**, or **Open Hebrew .txt**.

### Optional: Free Gemini API Key (Better Hebrew + Scanned PDFs/Images)
By default, the app works **zero-config** using free Google Translate.
For much more natural, everyday Israeli Hebrew — plus automatic OCR on scanned PDFs and photos of book pages:
1. Click the **`?`** button next to **Gemini Key (opt.)** inside the app (or visit [Google AI Studio](https://aistudio.google.com/apikey)).
2. Paste your free key into **Gemini Key (opt.)** and click **Save Defaults** (saves to `config.ini` next to `hebrew-audio.exe`).
3. Keep **Auto-fallback to Google** ticked so if Gemini ever hits a rate limit, it warns you and finishes automatically with free Google Translate.

### Optional: Fixing Specific Pronunciations
If the voice ever mispronounces a specific name or Hebrew homograph:
1. Rename `pronunciation.example.json` to `pronunciation.json` next to `hebrew-audio.exe`.
2. Add word mappings (e.g. vowelized with nikud or phonetic spelling):
```json
{
  "ספר": "סֵפֶר"
}
```
This only affects spoken audio — the saved `.txt` transcript stays clean.

### CLI Mode & Building From Source
```powershell
# Run CLI directly
.\.venv\Scripts\python.exe hebrew_audio.py "article.pdf" --voice female --rate +10%

# Build standalone Windows GUI .exe
.\build_exe.ps1
```

### License
[MIT](LICENSE)
