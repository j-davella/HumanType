@echo off
rem Builds dist\HumanType.exe. Needs: pip install pyinstaller pillow
setlocal
cd /d "%~dp0"
set PY=python
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not exist humantype.ico %PY% make_icon.py || exit /b 1
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name HumanType ^
  --icon humantype.ico --add-data "humantype.ico;." humantype.pyw || exit /b 1
echo.
echo Built dist\HumanType.exe
