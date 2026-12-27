# ASCII Studio
Desktop app (PySide6) that turns images and GIF animations into ASCII art.

## Features
| Area | Details |
|---|---|
| Input | PNG, JPG, BMP, WEBP, GIF; button or drag and drop |
| Tuning | size, brightness, contrast, charsets (incl. custom), invert, colour |
| Export | TXT, PNG, HTML (animated), GIF |

## Run (Windows, Python 3.12+)
```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python main.py
```
Tests: `.\.venv\Scripts\python -m pytest`

Build EXE:
```powershell
.\.venv\Scripts\python -m pip install pyinstaller
.\.venv\Scripts\python -m PyInstaller --onefile --windowed --name ASCIIStudio main.py
```
