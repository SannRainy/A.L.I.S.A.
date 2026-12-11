@echo off
REM ============================================================
REM Jalankan NAMED TUNNEL (URL fix) untuk Local AI Server
REM Pastikan config.yml sudah ada di %USERPROFILE%\.cloudflared\
REM dan tunnel sudah di-route DNS (lihat cloudflared-config.example.yml)
REM ============================================================
cloudflared tunnel run alisa-local
pause
