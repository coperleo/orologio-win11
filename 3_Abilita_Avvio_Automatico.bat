@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "APP_DIR=%~dp0"
set "TARGET_VBS=%APP_DIR%1_Avvia_Orologio.vbs"
set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT_PATH=%STARTUP_DIR%\DesktopClockOverlay.lnk"

echo ============================================================
echo   ABILITA AVVIO AUTOMATICO - OROLOGIO DESKTOP (WIN 11)
echo ============================================================
echo.

if not exist "%TARGET_VBS%" (
    echo [ERRORE] File di avvio non trovato:
    echo          "%TARGET_VBS%"
    goto :end
)

if not exist "%STARTUP_DIR%" (
    echo [ERRORE] Cartella Startup utente non trovata:
    echo          "%STARTUP_DIR%"
    goto :end
)

echo [INFO] Creazione del solo collegamento dedicato:
echo        "%SHORTCUT_PATH%"
echo [INFO] Destinazione:
echo        "%TARGET_VBS%"
echo [INFO] Nessun altro file nella cartella Startup verra' toccato.
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$wsh = New-Object -ComObject WScript.Shell;" ^
  "$lnk = $wsh.CreateShortcut($env:SHORTCUT_PATH);" ^
  "$lnk.TargetPath = $env:TARGET_VBS;" ^
  "$lnk.WorkingDirectory = $env:APP_DIR;" ^
  "$lnk.Description = 'Orologio Desktop Windows 11 (Offline)';" ^
  "$lnk.Save();"

if exist "%SHORTCUT_PATH%" (
    echo [OK] Avvio automatico abilitato con successo!
    echo      Collegamento creato: "%SHORTCUT_PATH%"
) else (
    echo [ERRORE] Impossibile creare il collegamento in Startup.
)

:end
echo.
pause
endlocal
