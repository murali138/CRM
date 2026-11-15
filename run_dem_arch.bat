@echo off
title DEM ARCH Website Preview
echo Starting DEM ARCH website preview...
cd /d "%~dp0dem_arch_website"
python preview.py
pause
