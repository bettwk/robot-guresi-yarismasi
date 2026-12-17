@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo LLM ile kurallarin karsilastirmasi: ayni 18 rakip maci, ayni baslangiclarla, kirmizi robot LLM siz oynar.
echo Once kamera modunda kendi iki robotumuzun bir maci tarayicida izlenecek sekilde kaydedilir.
echo Yaklasik 35-45 dakika surer. Webots acik olmamali.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0test_araclari\rakip_testi.ps1" -Beyin KURAL -KonumTekrar 2 -KameraTekrar 1 -ResmiTekrar 0 -TohumKonum 1217_1829 -TohumDiger 1217_1940 -Kayit -KayitAdi mac_kamera
echo.
echo Ozet: logs klasorunde en yeni rakip_ozet_*.txt dosyasi
pause
