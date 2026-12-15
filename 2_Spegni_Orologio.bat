@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "APP_DIR=%~dp0"
set "VENV_PY=%APP_DIR%.venv\Scripts\python.exe"
set "MAIN_PY=%APP_DIR%main.py"
set "PID_FILE=%APP_DIR%clock.pid"

echo ============================================================
echo   SPEGNIMENTO CHIRURGICO - OROLOGIO DESKTOP (WIN 11)
echo ============================================================
echo.

if not exist "%PID_FILE%" (
    echo [INFO] File clock.pid non trovato.
    echo        L'orologio non risulta attualmente in esecuzione.
    echo        Nessun processo sul sistema e' stato toccato.
    goto :end
)

if not exist "%VENV_PY%" (
    echo [ERRORE] Interprete .venv locale non trovato:
    echo          "%VENV_PY%"
    echo          Nessun processo e' stato toccato.
    goto :end
)

REM Fase 1: Verifica multi-livello (PID + FILETIME + eseguibile + HWND) e chiusura pulita via Win32 IPC
"%VENV_PY%" "%MAIN_PY%" --shutdown
set "SHUTDOWN_RC=%ERRORLEVEL%"

if "%SHUTDOWN_RC%"=="0" (
    goto :end
)

if "%SHUTDOWN_RC%"=="3" (
    echo.
    echo [SICUREZZA] Verifica identita' non superata: nessun processo e' stato terminato.
    goto :end
)

REM Fase 2 (solo se il processo verificato e' bloccato e non risponde al segnale pulito):
REM Ri-verifica indipendente via Win32_Process su PID + CommandLine (main.py del workspace) + CreationDate
echo.
echo [INFO] Il processo verificato non ha risposto alla chiusura gentile.
echo [INFO] Eseguo una seconda verifica indipendente prima della terminazione mirata...

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$pidPath = $env:PID_FILE;" ^
  "$expectedScript = [System.IO.Path]::GetFullPath($env:MAIN_PY);" ^
  "if (-not (Test-Path -LiteralPath $pidPath)) { Write-Host '[INFO] clock.pid gia rimosso.'; exit 0 };" ^
  "$meta = Get-Content -LiteralPath $pidPath -Raw | ConvertFrom-Json;" ^
  "$targetPid = [int]$meta.pid;" ^
  "$expectedFt = [Int64]$meta.creation_time_filetime;" ^
  "$proc = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $targetPid) -ErrorAction SilentlyContinue;" ^
  "if (-not $proc) { Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue; Write-Host '[OK] Processo gia terminato.'; exit 0 };" ^
  "$cmd = [string]$proc.CommandLine;" ^
  "$actualFt = $proc.CreationDate.ToFileTimeUtc();" ^
  "$ftDiff = [Math]::Abs($actualFt - $expectedFt);" ^
  "if (($cmd -notlike ('*' + $expectedScript + '*')) -or ($ftDiff -gt 10000000)) {" ^
  "  Write-Host '[SICUREZZA] Il PID non corrisponde a main.py di questo workspace o il timestamp non coincide. Nessun processo terminato.';" ^
  "  exit 3;" ^
  "};" ^
  "Stop-Process -Id $targetPid -Force -ErrorAction Stop;" ^
  "Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue;" ^
  "Write-Host ('[OK] Terminato chirurgicamente solo il processo verificato PID ' + $targetPid + '.');"

:end
echo.
if /I not "%~1"=="--nopause" pause
endlocal
