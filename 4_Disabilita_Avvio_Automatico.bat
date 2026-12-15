@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT_PATH=%STARTUP_DIR%\DesktopClockOverlay.lnk"

echo ============================================================
echo   DISABILITA AVVIO AUTOMATICO - OROLOGIO DESKTOP (WIN 11)
echo ============================================================
echo.

if exist "%SHORTCUT_PATH%" (
    echo [INFO] Rimozione esclusiva del collegamento:
    echo        "%SHORTCUT_PATH%"
    echo [INFO] Tutti gli altri programmi in avvio automatico restano intatti.
    echo.
    del /F /Q "%SHORTCUT_PATH%"
    if not exist "%SHORTCUT_PATH%" (
        echo [OK] Avvio automatico disabilitato con successo!
    ) else (
        echo [ERRORE] Impossibile rimuovere il collegamento.
    )
) else (
    echo [INFO] Il collegamento DesktopClockOverlay.lnk non e' presente in Startup.
    echo        L'avvio automatico risulta gia' disabilitato.
)

echo.
pause
endlocal
