@echo off
echo ========================================================
echo  SquareFeet CRM - Enabling Port 8050 on Windows Firewall
echo ========================================================
powershell -Command "Start-Process powershell -ArgumentList '-NoProfile -ExecutionPolicy Bypass -Command netsh advfirewall firewall add rule name=\"SquareFeet CRM Port 8050\" dir=in action=allow protocol=TCP localport=8050; Set-NetConnectionProfile -InterfaceAlias \"Wi-Fi\" -NetworkCategory Private' -Verb RunAs"
echo Done. Please click 'Yes' on the Windows permission prompt.
pause
