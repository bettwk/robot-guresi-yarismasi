@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] Kutuphaneler kuruluyor (torch, transformers, ahrs, scipy)...
python -m pip install torch transformers ahrs scipy numpy
echo.
echo [2/3] Egitim verisi uretiliyor...
python veri_uret.py
echo.
echo [3/3] BabyLM modeli taktikler uzerine egitiliyor (10-20 dakika surebilir)...
python egit.py
echo.
echo Bitti. Sonuclar llm\egitim_sonucu.txt dosyasinda. Pencereyi kapatabilirsin.
pause
