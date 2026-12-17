@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Otomatik mac serisi - Webots hizli modda, goruntusuz calisir. Webots acik olmamali.
set /p SAYI=Kac mac oynansin? [5]: 
if "%SAYI%"=="" set SAYI=5
set /p ETIKET=Etiket, orn. v2 [test]: 
if "%ETIKET%"=="" set ETIKET=test
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0test_araclari\mac_testi.ps1" -Sayi %SAYI% -Etiket %ETIKET%
echo.
echo Ozet: logs klasorunde ozet_*.txt dosyasi
pause
