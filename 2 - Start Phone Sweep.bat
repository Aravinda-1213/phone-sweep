@echo off
title Phone Sweep - keep this window open
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || (echo Python is missing or too old. Double-click "1 - Setup" first. & pause & exit /b 1)
%PY% "%~dp0phone_sweep.py"
pause
