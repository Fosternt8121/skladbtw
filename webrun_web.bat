@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
  echo [!] Python не найден в PATH.
  pause
  exit /b 1
)
python -c "import flask, waitress" 2>nul
if errorlevel 1 (
  echo Устанавливаю зависимости...
  python -m pip install -r requirements.txt
)
echo Запускаю веб-сервер CYBERX...
start "" http://localhost:8000
python app.py
pause