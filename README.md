# HumanType

A tiny always-on-top Windows tool: paste text in, click where you want it typed,
press **Ctrl+Alt+B**, and it types the text like a person — uneven rhythm, pauses
at punctuation and line breaks, the occasional "thinking" pause, and optional
typos that get noticed and backspaced.

## Install as an app

```
build.bat                                         # -> dist\HumanType.exe (needs: pip install pyinstaller pillow)
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` copies the exe to `%LOCALAPPDATA%\Programs\HumanType` and adds
Start menu + desktop shortcuts (no admin). Uninstall: delete that folder and
the two `HumanType` shortcuts. Opening it a second time just brings the
existing window forward.

## Run from source

Needs Python 3.8+ on Windows (stdlib only: tkinter + ctypes).

```
pythonw humantype.pyw
```

Or double-click `HumanType.bat` (edit the Python path inside it to match your machine).
`make_icon.py` regenerates `humantype.ico` (needs Pillow).

## Controls

| | |
|---|---|
| **Ctrl+Alt+B** | Start typing into the focused window (press again to stop) |
| **Esc** | Stop typing |
| Speed slider | 15–160 WPM (default 70) |
| Typos slider | 0–10% of letters (default 2) |
| Shift+Enter for new lines | For chat apps where Enter sends |
| On top | Toggle always-on-top |

## Notes

- Characters are sent as Unicode keystrokes (`SendInput`), so emoji and accents work.
- Code editors with auto-indent / auto-close brackets may add their own characters.
- If another app already owns Ctrl+Alt+B, the status line says so.
