@echo off
chcp 65001 >nul
cd /d "%~dp0"
set REPO=bettwk/robot-guresi-yarismasi
set K=%TEMP%\gures_temizle

echo GitHub deposundaki fazla dosyalar siliniyor:
echo   controllers\participant.py  (yanlis klasorde kalmis eski kopya; asil dosya controllers\participant\participant.py)
echo   llm\__pycache__\            (Python'un gecici derleme dosyalari)
echo.

if exist "%K%" rmdir /s /q "%K%"
gh repo clone %REPO% "%K%"
if errorlevel 1 goto hata
pushd "%K%"
gh auth setup-git >nul 2>nul
git config user.name "bettwk"
git config user.email "bettwk@users.noreply.github.com"
git rm -q --ignore-unmatch controllers/participant.py
git rm -q -r --ignore-unmatch llm/__pycache__
git commit -m "Fazla dosyalar temizlendi: eski participant.py kopyasi ve __pycache__"
git push
if errorlevel 1 (popd & goto hata)
popd
echo.
echo BITTI. Depo: https://github.com/%REPO%
pause
exit /b 0

:hata
echo.
echo Bir adim basarisiz oldu. Yukaridaki hata mesajinin ekran goruntusunu Claude'a gonder.
pause
exit /b 1
