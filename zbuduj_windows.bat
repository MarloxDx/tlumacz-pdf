@echo off
rem Buduje Tlumacz PDF dla Windows: instalator, wersje przenosna (ZIP) i sumy kontrolne.
rem Wynik: folder installer_output.
rem Potrzebne: Python 3.12 lub 3.13 (python.org) oraz Inno Setup 6
rem (winget install JRSoftware.InnoSetup).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1"
if errorlevel 1 goto error

echo.
echo Gotowe! Pliki sa w folderze installer_output.
explorer installer_output
pause
exit /b 0

:error
echo Wystapil blad podczas budowania.
pause
exit /b 1
