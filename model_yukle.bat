@echo off
chcp 65001 >nul
cd /d "%~dp0"
set REPO=bettwk/robot-guresi-yarismasi
set M=models\babylm-gures
echo Sadece model dosyasi (model.safetensors, 377 MB) GitHub Release model-v1 e yukleniyor.
echo Birkac dakika surebilir, pencereyi kapatma. Kesilirse betigi tekrar calistirman yeterli.
echo.
:dene
gh release upload model-v1 %M%\model.safetensors --repo %REPO% --clobber
if errorlevel 1 (echo. & echo Yukleme basarisiz, 10 sn sonra tekrar deneniyor... & timeout /t 10 >nul & goto dene)
echo.
echo BITTI. Model yuklendi.
pause
