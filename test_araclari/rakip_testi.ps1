# Hazir rakiplere karsi test: bizim LLM gurescimiz (kirmizi) Cyberbotics'in ornek robotlarina (mavi) karsi.
#   KONUM modu : kirmizi supervisor (resmi dunyadaki gibi), rakibin konumunu dogrudan okur
#   KAMERA modu: kirmizi supervisor degil, rakibi sadece kamerayla bulur
#   RESMI modu : resmi yarisma dunyasinin kosullari - kirmizi supervisor degil (kamera), iki robot da
#                synchronization FALSE (simulasyon kontrolcuyu beklemez), mac gercek zamanli oynanir
# Her mac icin worlds/ altinda gecici bir dunya uretilir, mac bitince silinir.
# Istege bagli: -Kayit ile once kendi iki robotumuzun bir macini tarayicida izlenebilir 3B animasyon
# olarak docs/mac.html dosyasina kaydeder.
# Kullanim: rakip_testi.bat

param(
    [string[]]$Rakipler = @('alice', 'bob', 'charlie', 'david', 'eve', 'fatima'),
    [int]$KonumTekrar = 2,
    [int]$KameraTekrar = 1,
    [int]$ResmiTekrar = 1,
    [switch]$Kayit,
    [int]$ZamanAsimiDk = 15
)

$kok = Split-Path -Parent $PSScriptRoot
$sablon = Join-Path $kok 'worlds\wrestling_test.wbt'
$gecici = Join-Path $kok 'worlds\wrestling_rakip_gecici.wbt'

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
$env:PATH = ($env:PATH -split ';' | Where-Object { $_ -and ($_ -notmatch 'MySQL|Julia') }) -join ';'

function Mac-Oyna([string]$dunya, [string[]]$ekArgumanlar, [string]$hiz = '--mode=fast') {
    $argumanlar = @('--batch', $hiz, '--minimize') + $ekArgumanlar + @("`"$dunya`"")
    Start-Process -FilePath $webots -ArgumentList $argumanlar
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
    $sonuc = $null
    if (Test-Path $kayit) {
        $sonuc = Get-Content $kayit | Where-Object { $_ -match '"olay": "sonuc"' } | Select-Object -Last 1
    }
    if ($sonuc) { Write-Host "  $sonuc" } else { Write-Host "  (sonuc kaydi yok)" }
}

$damga = Get-Date -Format 'MMdd_HHmm'

if ($Kayit) {
    Write-Host ("[kayit] Kendi iki robotumuzun maci 3B animasyon olarak kaydediliyor ({0})" -f (Get-Date -Format 'HH:mm:ss'))
    $env:MAC_ID = "kayit_{0}_01" -f $damga
    $env:RAKIP = 'opponent'; $env:TEST_MODU = 'KONUM'; $env:KAYIT = 'mac'
    Mac-Oyna $sablon @()
    $env:KAYIT = ''
    $html = Join-Path $kok 'docs\mac.html'
    if (Test-Path $html) { Write-Host "  kaydedildi: docs\mac.html" } else { Write-Host "  (animasyon dosyasi olusmadi)" }
}

$metin = [System.IO.File]::ReadAllText($sablon)
$liste = @()
foreach ($r in $Rakipler) { for ($i = 1; $i -le $KonumTekrar; $i++) { $liste += , @('KONUM', $r, $i) } }
foreach ($r in $Rakipler) { for ($i = 1; $i -le $KameraTekrar; $i++) { $liste += , @('KAMERA', $r, $i) } }
foreach ($r in $Rakipler) { for ($i = 1; $i -le $ResmiTekrar; $i++) { $liste += , @('RESMI', $r, $i) } }
$n = 0
foreach ($is in $liste) {
    $n++
    $mod, $r, $i = $is
    # mavi robot: ornek rakip, supervisor degil
    $dunya = $metin -replace 'controller "opponent"(\r?\n)\s*supervisor TRUE', ('controller "rakip_' + $r + '"')
    if ($mod -eq 'KAMERA' -or $mod -eq 'RESMI') {
        # kirmizi robot da supervisor degil: rakibi sadece kamerayla bulur
        $dunya = $dunya -replace '(controller "participant"(\r?\n)[^\r\n]*(\r?\n))\s*supervisor TRUE(\r?\n)', '$1'
    }
    $hiz = '--mode=fast'
    if ($mod -eq 'RESMI') {
        # resmi dunyadaki gibi: iki robot da senkron degil, mac gercek zamanli oynanir
        $dunya = $dunya -replace 'selfCollision TRUE', "synchronization FALSE`n  selfCollision TRUE"
        $hiz = '--mode=realtime'
    }
    [System.IO.File]::WriteAllText($gecici, $dunya, (New-Object System.Text.UTF8Encoding $false))   # BOM'suz
    $env:MAC_ID = "rakip-{0}-{1}_{2}_{3:D2}" -f $mod.ToLowerInvariant(), $r, $damga, $i
    $env:RAKIP = "rakip_$r"; $env:TEST_MODU = $mod
    Write-Host ("[{0}/{1}] {2} modu, rakip {3}, mac {4}  ({5})" -f $n, $liste.Count, $mod, $r, $i, (Get-Date -Format 'HH:mm:ss'))
    Mac-Oyna $gecici @('--no-rendering') $hiz
}
Remove-Item $gecici -ErrorAction SilentlyContinue

Write-Host ""
python (Join-Path $PSScriptRoot 'rakip_analiz.py') $damga
