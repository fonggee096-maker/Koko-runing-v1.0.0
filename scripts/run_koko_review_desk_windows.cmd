@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "PACKAGE_DIR=%SCRIPT_DIR%.."

if exist "%PACKAGE_DIR%\.venv\Scripts\python.exe" (
  set "PYTHON=%PACKAGE_DIR%\.venv\Scripts\python.exe"
) else (
  set "PYTHON=python"
)

cd /d "%PACKAGE_DIR%"
"%PYTHON%" "%SCRIPT_DIR%koko_review_desk.py" --toolkit tk %*

endlocal
