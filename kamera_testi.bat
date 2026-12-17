@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Kamera ve resmi kosul maclari yeniden oynaniyor (duzeltilmis kodla, 12 mac, yaklasik 30 dk).
echo Webots acik olmamali.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0test_araclari\rakip_testi.ps1" -KonumTekrar 0 -KameraTekrar 1 -ResmiTekrar 1
echo.
echo Ozet: logs klasorunde rakip_ozet_*.txt dosyasi
pause
