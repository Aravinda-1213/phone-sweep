@echo off
title Phone Sweep - Setup
echo This installs the three free programs Phone Sweep needs:
echo   Python (runs it), adb (talks to the phone), rclone (talks to Google Drive)
echo.
where winget >nul 2>nul || (echo Please install "App Installer" from the Microsoft Store, then run this again. & pause & exit /b 1)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || winget install --id Python.Python.3.13 -e --accept-source-agreements --accept-package-agreements
where adb >nul 2>nul || winget install --id Google.PlatformTools -e --accept-source-agreements --accept-package-agreements
where rclone >nul 2>nul || winget install --id Rclone.Rclone -e --accept-source-agreements --accept-package-agreements
echo.
echo Setup finished. Close this window, then double-click "2 - Start Phone Sweep".
pause
