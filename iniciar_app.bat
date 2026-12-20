@echo off
rem Lanca a app Ucrania OSINT (Dash) e abre o navegador.
rem Se a app ja estiver a correr na porta, so abre o navegador.
setlocal
cd /d "%~dp0"
set DASH_PORT=8090
set "URL=http://127.0.0.1:%DASH_PORT%"

powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort %DASH_PORT% -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if %errorlevel%==0 (
    echo A app ja esta a correr em %URL%
    start "" "%URL%"
    exit /b 0
)

echo A arrancar a app em %URL% ...
echo (a janela minimizada "Ucrania OSINT app" mantem a app ligada; fechar essa janela desliga a app)
start "Ucrania OSINT app" /min cmd /c "py -3.11 app.py > app_ultimo_arranque.log 2>&1"

powershell -NoProfile -Command "for ($i = 0; $i -lt 60; $i++) { try { Invoke-WebRequest '%URL%' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Seconds 2 } }; exit 1"
if errorlevel 1 (
    echo A app nao respondeu em 2 minutos. Veja app_ultimo_arranque.log nesta pasta.
    pause
    exit /b 1
)
start "" "%URL%"
exit /b 0
