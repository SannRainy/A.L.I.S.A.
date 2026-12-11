@echo off
REM ============================================================
REM A.L.I.S.A. Local AI Server + Cloudflare Tunnel (Windows)
REM ============================================================
REM Prasyarat:
REM   1. venv backend sudah ada (venv-backend) atau buat venv baru
REM   2. Style-Bert-VITS2 server jalan di http://127.0.0.1:5050
REM      (jalankan Style-Bert-VITS2\App.bat / server_fastapi.py)
REM   3. cloudflared terinstall (https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
REM ============================================================

setlocal
cd /d "%~dp0"

REM --- Konfigurasi (samakan LOCAL_AI_API_KEY dengan backend Render) ---
if "%LOCAL_AI_API_KEY%"=="" set LOCAL_AI_API_KEY=ganti-dengan-token-rahasia
if "%LOCAL_AI_PORT%"=="" set LOCAL_AI_PORT=8100
if "%SBV2_URL%"=="" set SBV2_URL=http://127.0.0.1:5050
if "%ALISA_BACKEND_URL%"=="" set ALISA_BACKEND_URL=https://your-backend.onrender.com

REM --- Jalankan Local AI Server ---
echo [*] Menjalankan Local AI Server di port %LOCAL_AI_PORT% ...
start "ALISA-LocalAI" cmd /k "cd /d %~dp0 && ..\venv-backend\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port %LOCAL_AI_PORT%"

REM Beri waktu server startup (load model bisa lama)
timeout /t 15 /nobreak >nul

REM --- Cloudflare Tunnel (quick tunnel, tanpa akun) ---
echo [*] Membuka Cloudflare Tunnel ke port %LOCAL_AI_PORT% ...
echo [!] Copy URL https://...trycloudflare.com yang muncul, lalu set
.echo [!] LOCAL_AI_URL di Render env vars ke URL tersebut.
cloudflared tunnel --url http://localhost:%LOCAL_AI_PORT%

endlocal
