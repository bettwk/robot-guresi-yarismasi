@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Egitilmis model, egitimde hic gecmeyen 500 durumda olculuyor (2-4 dakika)...
python dogrula.py
echo.
echo Sonuc: llm\dogrulama_sonucu.txt
pause
