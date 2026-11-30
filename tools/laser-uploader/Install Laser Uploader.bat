@echo off
rem Double-click once on the SolidWorks computer: adds the Laser Uploader to Windows startup and starts it.
python "%~dp0laser_uploader.py" --install
echo.
pause
