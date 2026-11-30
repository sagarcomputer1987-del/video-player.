@echo off
REM Builds dist\VideoPlayer.exe on Windows. Run this from the project folder.
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconsole --onefile --clean --name VideoPlayer main.py
echo.
echo Done. Your app is at dist\VideoPlayer.exe
pause
