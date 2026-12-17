@echo off
chcp 65001 >nul
cd /d "%~dp0"
set REPO=bettwk/robot-guresi-yarismasi
set M=models\babylm-gures

where gh >nul 2>nul
if errorlevel 1 goto gh_yok
where git >nul 2>nul
if errorlevel 1 goto git_yok
gh auth status >nul 2>nul
if errorlevel 1 gh auth login --hostname github.com --git-protocol https --web
gh auth status >nul 2>nul
if errorlevel 1 goto giris_yok

echo.
rem Model bu betikte yuklenmez (degismedi). Model icin: model_yukle.bat
:kod
echo.
echo [2/2] Proje dosyalari depoyla esitleniyor...
set K=%TEMP%\gures_repo
if exist "%K%" rmdir /s /q "%K%"
gh repo clone %REPO% "%K%"
if errorlevel 1 goto hata
rem Butun proje klasorunu kopyala; buyuk model, yedekler, gecici dosyalar ve participant.json haric
rem (participant.json: GitHub'daki surumde adin ve aciklaman var, yereldeki sablon hali onu ezmesin)
robocopy "%CD%" "%K%" /E /NFL /NDL /NJH /NJS /NP /XD models yedek_v1 yedek_v2 yedek_v3 __pycache__ .git /XF *.pyc participant.json
if errorlevel 8 goto hata
rem logs klasoru birebir esitlenir: yerelde baska klasore tasinan kayitlar depoda da tasinmis olur
robocopy "%CD%\logs" "%K%\logs" /MIR /NFL /NDL /NJH /NJS /NP
if errorlevel 8 goto hata
pushd "%K%"
gh auth setup-git >nul 2>nul
git config user.name "Rabia Betül Polat"
git config user.email "bettwk@users.noreply.github.com"
rem Degisiklikler konu konu ayri commit olarak gonderilir (degismeyen konu atlanir)
git add -A llm
git commit -q -m "LLM dogrulamasi: egitimden ayrik dogrulama kumesi, dogrula.py ve sonucu"
git add -A controllers test_araclari kural_testi.bat rakip_testi.bat kamera_testi.bat
git commit -q -m "LLM ve kural karsilastirmasi: ayni baslangicla mac tekrari (TOHUM, GURES_BEYIN), kamera modu duzeltmeleri"
git add -A worlds docs
git commit -q -m "Gosterim dunyasi kamera modunda; kamera modunda mac kaydi"
git add -A tests requirements.txt
git commit -q -m "Birim testleri (20 test) ve requirements.txt"
git add -A logs
git commit -q -m "Test kayitlari: LLM-kural maclari ve hata bulunan seriler"
git add -A
git commit -q -m "README: dogrulama duzeltmesi, LLM katkisinin olcumu, birim testleri"
git push
if errorlevel 1 (popd & goto hata)
popd
rem Mac kaydini GitHub Pages ile yayinla (docs klasoru); zaten aciksa hata verir, onemsiz
gh api -X POST repos/%REPO%/pages -f "source[branch]=main" -f "source[path]=/docs" >nul 2>nul
echo Mac kaydi: https://bettwk.github.io/robot-guresi-yarismasi/  (ilk seferde 1-2 dakikada acilir)
echo.
echo BITTI. Depo: https://github.com/%REPO%
pause
exit /b 0

:gh_yok
echo GitHub CLI - gh - kurulu degil:  winget install --id GitHub.cli
pause
exit /b 1
:git_yok
echo Git kurulu degil:  winget install --id Git.Git
pause
exit /b 1
:giris_yok
echo GitHub girisi yapilamadi. Betigi tekrar calistir ve tarayicida girisi tamamla.
pause
exit /b 1
:hata
echo.
echo Bir adim basarisiz oldu. Yukaridaki hata mesajinin ekran goruntusunu Claude'a gonder.
pause
exit /b 1
