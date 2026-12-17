# Otomatik mac serisi: Webots'u hizli modda (goruntusuz) arka arkaya N mac oynatir,
# her macin kaydini logs/ klasorune yazar ve sonunda ozet tablo cikarir.
# Kullanim: mac_testi.bat  (ya da: powershell -File mac_testi.ps1 -Sayi 5 -Etiket v2)

param(
    [int]$Sayi = 5,
    [string]$Etiket = "test",
    [int]$ZamanAsimiDk = 15
)

$kok = Split-Path -Parent $PSScriptRoot
$dunya = Join-Path $kok 'worlds\wrestling_test.wbt'

$adaylar = @(
    "$env:ProgramFiles\Webots\msys64\mingw64\bin\webotsw.exe",
    "$env:LOCALAPPDATA\Programs\Webots\msys64\mingw64\bin\webotsw.exe"
)
$webots = $adaylar | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $webots) { Write-Host "Webots bulunamadi."; exit 1 }

if (Get-Process -Name 'webots-bin' -ErrorAction SilentlyContinue) {
    Write-Host "Webots su an acik. Lutfen once Webots'u kapat, sonra betigi tekrar calistir."
    exit 1
}

# MySQL / Julia klasorlerindeki uyumsuz OpenSSL DLL'leri Webots'u bozuyor: PATH'ten cikar (sadece bu oturum)
$env:PATH = ($env:PATH -split ';' | Where-Object { $_ -and ($_ -notmatch 'MySQL|Julia') }) -join ';'

$damga = Get-Date -Format 'MMdd_HHmm'
for ($i = 1; $i -le $Sayi; $i++) {
    $env:MAC_ID = "{0}_{1}_{2:D2}" -f $Etiket, $damga, $i
    Write-Host ("[{0}/{1}] Mac oynaniyor: {2}  ({3})" -f $i, $Sayi, $env:MAC_ID, (Get-Date -Format 'HH:mm:ss'))
    Start-Process -FilePath $webots -ArgumentList '--batch', '--mode=fast', '--no-rendering', '--minimize', "`"$dunya`""
    Start-Sleep -Seconds 5
    $bitis = (Get-Date).AddMinutes($ZamanAsimiDk)
    while (Get-Process -Name 'webots-bin' -ErrorAction SilentlyContinue) {
        if ((Get-Date) -gt $bitis) {
            Write-Host "  Zaman asimi: bu mac yarida kesildi."
            Stop-Process -Name 'webots-bin' -Force -ErrorAction SilentlyContinue
            break
        }
        Start-Sleep -Seconds 3
    }
    $kayit = Join-Path $kok ("logs\mac_{0}.jsonl" -f $env:MAC_ID)
    if (Test-Path $kayit) {
        $sonuc = Get-Content $kayit | Where-Object { $_ -match '"olay": "sonuc"' } | Select-Object -Last 1
        if ($sonuc) { Write-Host "  $sonuc" } else { Write-Host "  (sonuc kaydi yok)" }
    } else {
        Write-Host "  (kayit dosyasi olusmadi)"
    }
}

Write-Host ""
python (Join-Path $PSScriptRoot 'analiz.py') "$Etiket`_$damga"
