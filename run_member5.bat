@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python reproduce_member5.py
) else (
  py -3 reproduce_member5.py
)
if errorlevel 1 (
  echo.
  echo Reproduction failed. Check Python installation and the error above.
  pause
  exit /b 1
)
echo.
pause
