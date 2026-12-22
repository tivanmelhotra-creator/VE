@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0render.ps1" goto nofiles
set "VE_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%VE_PS%" set "VE_PS=powershell.exe"
"%VE_PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0render.ps1" %*
if errorlevel 1 goto failed
echo.
echo SUCCESS - your files are in the "output" folder.
pause
exit /b 0
:failed
echo.
echo FAILED - please send the file render.log that is next to this file.
pause
exit /b 1
:nofiles
echo render.ps1 was not found. Extract the whole ZIP first, then run run_render.bat again.
pause
exit /b 1
