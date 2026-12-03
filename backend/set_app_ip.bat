@echo off
REM Write this PC's current Wi-Fi IP into frontend\env\dev.json (API_BASE_URL), so the phone app
REM finds the backend after the network (and so the IP) changed. Changes nothing else on the PC.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0set_app_ip.ps1"
