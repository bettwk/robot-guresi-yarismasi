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
echo [1/2] Egitilmis model GitHub Release'e yukleniyor - 377 MB, birkac dakika surebilir...
gh release view model-v1 --repo %REPO% >nul 2>nul
if errorlevel 1 goto release_yeni
gh release upload model-v1 %M%\config.json %M%\generation_config.json %M%\tokenizer.json %M%\tokenizer_config.json %M%\taktik_surumu.txt %M%\model.safetensors --repo %REPO% --clobber
if errorlevel 1 goto hata
goto kod
:release_yeni
gh release create model-v1 %M%\config.json %M%\generation_config.json %M%\tokenizer.json %M%\tokenizer_config.json %M%\taktik_surumu.txt %M%\model.safetensors --repo %REPO% --title "Egitilmis LLM modeli - BabyLM gures taktikleri" --notes "BabyLM baseline GPT-2 modeli, gures taktikleri uzerine ince ayar yapildi. Robot kodu bu dosyalari ilk calistirmada otomatik indirir."
if errorlevel 1 goto hata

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
pushd "%K%"
gh auth setup-git >nul 2>nul
git config user.name "bettwk"
git config user.email "bettwk@users.noreply.github.com"
git add -A
git commit -m "Taktik tabanli LLM guresci: olcum altyapisi, test sonuclari ve iyilestirmeler"
git push
if errorlevel 1 (popd & goto hata)
popd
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
