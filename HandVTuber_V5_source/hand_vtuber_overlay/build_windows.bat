@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onefile --name HandVTuber --collect-all pynput --collect-all aiohttp --add-data "assets;assets" main.py
 echo.
echo EXE готов: dist\HandVTuber.exe
pause
