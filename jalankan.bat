@echo off
setlocal
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Virtual environment tidak ditemukan di .venv
  echo Buat dulu dengan: python -m venv .venv
  echo Lalu install: .venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)

echo Menyiapkan database...
"%PY%" manage.py migrate --noinput
if errorlevel 1 (
  echo Gagal menjalankan migrasi.
  pause
  exit /b 1
)

echo.
echo SENTINEL berjalan di http://127.0.0.1:8000/
echo Akses dari jaringan lokal: http://IP-KOMPUTER:8000/
echo Tekan Ctrl+C untuk menghentikan server.
echo.
"%PY%" manage.py runserver 0.0.0.0:8000

pause
