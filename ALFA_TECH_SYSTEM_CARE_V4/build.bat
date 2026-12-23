@echo off
cd /d "%~dp0"
if not exist .venv py -m venv .venv
call .venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pyinstaller --noconfirm --clean --onefile --windowed --uac-admin --name "ALFA_TECH_SYSTEM_CARE" --icon="assets\lobo_python.ico" --add-data "assets\lobo_python.ico;assets" main.py
echo EXE generado en dist\\ALFA_TECH_SYSTEM_CARE.exe
pause
