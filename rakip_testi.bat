@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Hazir rakiplere karsi test - Webots goruntusuz calisir, Webots acik olmamali.
echo Once kendi iki robotumuzun bir maci tarayicida izlenecek sekilde kaydedilir (docs\mac.html),
echo sonra bizim robotumuz 6 Cyberbotics ornek robotuna karsi 3 kosulda oynar (toplam 25 mac).
echo Yaklasik 1 saat surer. Bilgisayari kullanmaya devam edebilirsin.
echo.
echo Ornek rakiplerin kamera kodu icin opencv gerekiyor (kuruluysa hemen gecer)...
python -m pip install --quiet opencv-python
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0test_araclari\rakip_testi.ps1" -Kayit
echo.
echo Ozet: logs klasorunde rakip_ozet_*.txt dosyasi
pause
