@echo off
chcp 65001 > NUL
setlocal EnableDelayedExpansion
title A.L.I.S.A. Local-Online AI Startup
cd /d "%~dp0"

REM ============================================================
REM  A.L.I.S.A. Local-Online AI — SATU PERINTAH STARTUP
REM  Menjalankan: SBV2 TTS (:5050) + Local AI Server (:8100)
REM               + Cloudflare Named Tunnel (alisa-ai.alisasensei.my.id)
REM ============================================================

set "SBV2_DIR=%~dp0Style-Bert-VITS2"
set "SBV2_PY=%SBV2_DIR%\venv-tts\Scripts\python.exe"
set "LOCAL_DIR=%~dp0local_server"
set "LOCAL_PY=%~dp0venv-backend\Scripts\python.exe"
set "SBV2_PORT=5050"
set "LOCAL_PORT=8100"
set "TUNNEL_NAME=alisa-local-ai"
set "PUBLIC_HEALTH=https://alisa-ai.alisasensei.my.id/health"

REM Workaround OpenMP duplicate runtime (diperlukan untuk llama.cpp + faster-whisper)
set "KMP_DUPLICATE_LIB_OK=TRUE"

set "FAIL=0"

echo ============================================================
echo   A.L.I.S.A. Local-Online AI Startup
echo   Root: %~dp0
echo ============================================================
echo.

REM ------------------------------------------------------------
REM Load LOCAL_AI_API_KEY & ALISA_BACKEND_URL dari local_server\.env
REM (nilai TIDAK pernah ditampilkan ke terminal/log)
REM ------------------------------------------------------------
set "LOCAL_ENV_FILE=%LOCAL_DIR%\.env"
if exist "%LOCAL_ENV_FILE%" (
    set "LOCAL_AI_API_KEY="
    set "ALISA_BACKEND_URL="
    for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%LOCAL_ENV_FILE%") do (
        set "_ek=%%a"
        set "_ev=%%b"
        if /i "!_ek!"=="LOCAL_AI_API_KEY" set "LOCAL_AI_API_KEY=!_ev!"
        if /i "!_ek!"=="ALISA_BACKEND_URL" set "ALISA_BACKEND_URL=!_ev!"
    )
    echo [i] Env dimuat dari local_server\.env
) else (
    echo [!] local_server\.env tidak ditemukan — gunakan env shell jika ada.
)
if defined LOCAL_AI_API_KEY (
    echo [OK] LOCAL_AI_API_KEY tersedia — Bearer auth aktif.
) else (
    echo [!] PERINGATAN: LOCAL_AI_API_KEY belum diisi.
    echo     ^> Endpoint Local AI Server tidak terproteksi.
    echo       Isi LOCAL_AI_API_KEY di local_server\.env ^(samakan dengan Render^),
    echo       lalu jalankan ulang startAI.bat
)
if not defined ALISA_BACKEND_URL (
    echo [i] ALISA_BACKEND_URL kosong — heartbeat ke Render dinonaktifkan.
)
set "AUTH_HEADER=Authorization: Bearer %LOCAL_AI_API_KEY%"
echo.

REM ------------------------------------------------------------
REM [1/3] STYLE-BERT-VITS2 TTS SERVER  (127.0.0.1:5050)
REM ------------------------------------------------------------
echo [1/3] Style-Bert-VITS2 TTS Server (port %SBV2_PORT%)...
call :check_port %SBV2_PORT% SBV2_INUSE
if "%SBV2_INUSE%"=="1" (
    echo     [~] Port %SBV2_PORT% sudah dipakai — cek health endpoint...
    curl -s -o NUL -w "%%{http_code}" http://127.0.0.1:%SBV2_PORT%/status > "%TEMP%\sbv2_code.txt"
    set /p SBV2_CODE=<"%TEMP%\sbv2_code.txt"
    if "!SBV2_CODE!"=="200" (
        echo     [OK] SBV2 sudah berjalan dan sehat — skip start.
        goto :sbv2_done
    )
    echo     [X] Port %SBV2_PORT% dipakai proses lain dan bukan SBV2.
    echo         Matikan proses tersebut dulu, lalu jalankan ulang startAI.bat
    set "FAIL=1"
    goto :sbv2_done
)
if not exist "%SBV2_PY%" (
    echo     [X] Python venv-tts tidak ditemukan: %SBV2_PY%
    set "FAIL=1"
    goto :sbv2_done
)
echo     [*] Menjalankan server_fastapi.py di window baru...
start "SBV2-TTS :%SBV2_PORT%" /D "%SBV2_DIR%" cmd /k "set KMP_DUPLICATE_LIB_OK=TRUE && "%SBV2_PY%" server_fastapi.py"
echo     [*] Menunggu SBV2 siap (load model bisa memakan waktu)...
set /a SBV2_TRIES=0
:wait_sbv2
curl -s -o NUL -w "%%{http_code}" http://127.0.0.1:%SBV2_PORT%/status > "%TEMP%\sbv2_code.txt" 2>NUL
set /p SBV2_CODE=<"%TEMP%\sbv2_code.txt"
if "!SBV2_CODE!"=="200" goto :sbv2_ready
set /a SBV2_TRIES+=1
if !SBV2_TRIES! geq 90 (
    echo     [X] TIMEOUT: SBV2 tidak siap setelah 450 detik. Cek window "SBV2-TTS".
    set "FAIL=1"
    goto :sbv2_done
)
timeout /t 5 /nobreak > NUL
goto :wait_sbv2
:sbv2_ready
echo     [OK] SBV2 TTS siap di http://127.0.0.1:%SBV2_PORT%
:sbv2_done
echo.

REM ------------------------------------------------------------
REM [2/3] LOCAL AI SERVER  (Qwen + Whisper + KeyBERT, port 8100)
REM ------------------------------------------------------------
echo [2/3] Local AI Server — Qwen / Whisper / KeyBERT (port %LOCAL_PORT%)...
call :check_port %LOCAL_PORT% LOCAL_INUSE
if "%LOCAL_INUSE%"=="1" (
    echo     [~] Port %LOCAL_PORT% sudah dipakai — cek health endpoint...
    curl -s -o NUL -w "%%{http_code}" -H "%AUTH_HEADER%" http://127.0.0.1:%LOCAL_PORT%/health > "%TEMP%\local_code.txt"
    set /p LOCAL_CODE=<"%TEMP%\local_code.txt"
    if "!LOCAL_CODE!"=="200" (
        echo     [OK] Local AI Server sudah berjalan dan sehat — skip start.
        goto :local_done
    )
    echo     [X] Port %LOCAL_PORT% dipakai proses lain.
    echo         Matikan proses tersebut dulu, lalu jalankan ulang startAI.bat
    set "FAIL=1"
    goto :local_done
)
if not exist "%LOCAL_PY%" (
    echo     [X] Python venv-backend tidak ditemukan: %LOCAL_PY%
    set "FAIL=1"
    goto :local_done
)
echo     [*] Menjalankan uvicorn local_server\main.py di window baru...
start "ALISA-LocalAI :%LOCAL_PORT%" /D "%LOCAL_DIR%" cmd /k "set KMP_DUPLICATE_LIB_OK=TRUE && "%LOCAL_PY%" -m uvicorn main:app --host 0.0.0.0 --port %LOCAL_PORT%"
echo     [*] Menunggu model termuat (Qwen + Whisper + KeyBERT, bisa beberapa menit)...
set /a LOCAL_TRIES=0
:wait_local
curl -s -o NUL -w "%%{http_code}" -H "%AUTH_HEADER%" http://127.0.0.1:%LOCAL_PORT%/health > "%TEMP%\local_code.txt" 2>NUL
set /p LOCAL_CODE=<"%TEMP%\local_code.txt"
if "!LOCAL_CODE!"=="200" goto :local_ready
set /a LOCAL_TRIES+=1
if !LOCAL_TRIES! geq 180 (
    echo     [X] TIMEOUT: Local AI Server tidak siap setelah 900 detik. Cek window "ALISA-LocalAI".
    set "FAIL=1"
    goto :local_done
)
timeout /t 5 /nobreak > NUL
goto :wait_local
:local_ready
echo     [*] Verifikasi model via /health...
curl -s -H "%AUTH_HEADER%" http://127.0.0.1:%LOCAL_PORT%/health > "%TEMP%\local_health.json"
type "%TEMP%\local_health.json"
echo.
echo     [OK] Local AI Server siap di http://127.0.0.1:%LOCAL_PORT%
:local_done
echo.

REM ------------------------------------------------------------
REM [3/3] CLOUDFLARE NAMED TUNNEL  (alisa-ai.alisasensei.my.id)
REM ------------------------------------------------------------
echo [3/3] Cloudflare Named Tunnel "%TUNNEL_NAME%"...
tasklist /FI "IMAGENAME eq cloudflared.exe" 2>NUL | findstr /I "cloudflared.exe" > NUL
if not errorlevel 1 (
    echo     [~] cloudflared sudah berjalan — diasumsikan tunnel "%TUNNEL_NAME%" aktif.
) else (
    where cloudflared > NUL 2>NUL
    if errorlevel 1 (
        echo     [X] cloudflared tidak ditemukan di PATH.
        set "FAIL=1"
        goto :tunnel_done
    )
    echo     [*] Menjalankan: cloudflared tunnel run %TUNNEL_NAME%
    start "CF-Tunnel %TUNNEL_NAME%" cmd /k "cloudflared tunnel run %TUNNEL_NAME%"
)
echo     [*] Menunggu tunnel & domain publik siap...
set /a TUN_TRIES=0
:wait_tunnel
curl -s -o NUL -w "%%{http_code}" -H "%AUTH_HEADER%" %PUBLIC_HEALTH% > "%TEMP%\tunnel_code.txt" 2>NUL
set /p TUN_CODE=<"%TEMP%\tunnel_code.txt"
if "!TUN_CODE!"=="200" goto :tunnel_ready
set /a TUN_TRIES+=1
if !TUN_TRIES! geq 36 (
    echo     [X] TIMEOUT: %PUBLIC_HEALTH% tidak merespons setelah 180 detik.
    echo         Cek window "CF-Tunnel" dan config %USERPROFILE%\.cloudflared\config.yml
    set "FAIL=1"
    goto :tunnel_done
)
timeout /t 5 /nobreak > NUL
goto :wait_tunnel
:tunnel_ready
echo     [OK] Tunnel aktif — %PUBLIC_HEALTH% merespons 200
echo.
echo     [*] Respons /health publik:
curl -s -H "%AUTH_HEADER%" %PUBLIC_HEALTH%
echo.
:tunnel_done
echo.

REM ------------------------------------------------------------
REM FINAL HEALTH CHECK
REM ------------------------------------------------------------
echo ============================================================
echo   HASIL STARTUP
REM ------------------------------------------------------------
echo.
echo   SBV2   : http://127.0.0.1:%SBV2_PORT%/status
echo   LocalAI: http://127.0.0.1:%LOCAL_PORT%/health
echo   Publik : %PUBLIC_HEALTH%
echo.

call :check_port %SBV2_PORT% SBV2_INUSE
if "%SBV2_INUSE%"=="1" (echo   [OK] SBV2 TTS        : PORT %SBV2_PORT% LISTENING) else (echo   [--] SBV2 TTS        : TIDAK AKTIF)
call :check_port %LOCAL_PORT% LOCAL_INUSE
if "%LOCAL_INUSE%"=="1" (echo   [OK] Local AI Server : PORT %LOCAL_PORT% LISTENING) else (echo   [--] Local AI Server : TIDAK AKTIF)
curl -s -o NUL -w "%%{http_code}" -H "%AUTH_HEADER%" %PUBLIC_HEALTH% > "%TEMP%\tunnel_code.txt" 2>NUL
set /p TUN_CODE=<"%TEMP%\tunnel_code.txt"
if "!TUN_CODE!"=="200" (echo   [OK] Public Tunnel   : ONLINE) else (echo   [X] Public Tunnel   : OFFLINE ^(!TUN_CODE!^))

echo.
if "%FAIL%"=="1" (
    echo   [!] Sebagian komponen gagal — cek window terminal masing-masing.
    echo   [!] Proses yang berhasil TIDAK ditutup otomatis.
) else (
    echo   [OK] Semua komponen Local-Online AI aktif.
    echo   [i] Render backend: pastikan AI_PROVIDER=local_online dan
    echo       LOCAL_AI_URL=https://alisa-ai.alisasensei.my.id
)
echo ============================================================
echo.
echo Tekan tombol apa saja untuk menutup panduan ini
REM             ^^(server tetap berjalan di window masing-masing)^^
pause > NUL
exit /b 0

REM ============================================================
REM Subroutine: cek apakah port sedang LISTENING
REM   %1 = port, %2 = nama variabel output (1=terpakai, 0=bebas)
REM ============================================================
:check_port
set "%~2=0"
netstat -ano 2>NUL | findstr /R /C:":%~1 " | findstr /I "LISTENING" > NUL
if not errorlevel 1 set "%~2=1"
exit /b 0
