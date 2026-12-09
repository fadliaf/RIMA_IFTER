@echo off
echo ==============================================
echo     R.I.M.A. IFTER - SECURE KIOSK STARTUP
echo ==============================================

:: 1. Pastikan sertifikat TLS lokal tersedia (tanpa menonaktifkan validasi browser)
if not exist "%~dp0deployment\certs\server.crt" (
    echo [0/3] Membuat Local Root CA dan Sertifikat TLS...
    python "%~dp0deployment\generate_certs.py"
)

:: 2. Memulai server Python (Backend HTTPS port 8443, bind 127.0.0.1, URL publik localhost:8443)
echo [1/3] Menyalakan Backend Server HTTPS (127.0.0.1:8443)...
set RIMA_APP_MODE=production
set RIMA_HOST=127.0.0.1
set RIMA_PORT=8443
set RIMA_PUBLIC_BASE_URL=https://localhost:8443
set RIMA_REQUIRE_TLS=true
start "RIMA Secure Backend" cmd /c "python -m src.api"

:: 3. Readiness probe ke HTTPS /api/health (maksimal 30 detik)
echo [2/3] Menunggu kesiapan server HTTPS...
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -Uri 'https://localhost:8443/api/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Seconds 1 }; exit 1"
if errorlevel 1 (
    echo [ERROR] Server HTTPS tidak merespons atau sertifikat CA lokal belum dipercaya Windows!
    echo Jalankan sekali sebagai user: certutil -user -addstore Root "%~dp0deployment\certs\ca.crt"
    pause
    exit /b 1
)

:: 4. Membuka Google Chrome dalam Mode Kiosk HTTPS (validasi sertifikat tetap aktif)
echo [3/3] Membuka antarmuka PWA dalam Mode Kiosk HTTPS...
start chrome --user-data-dir="%temp%\rima_ifter_chrome_profile" --kiosk "https://localhost:8443" --disable-pinch --overscroll-history-navigation=0

echo Selesai!
exit
