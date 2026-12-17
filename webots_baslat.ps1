# Webots R2023b'yi, MySQL Shell ve Julia klasorlerindeki uyumsuz OpenSSL DLL'lerini
# gormeden baslatir ve gures dunyasini (wrestling_llm.wbt) acar.
# Diger programlarin ayarlarina dokunmaz; degisiklik sadece bu Webots oturumu icindir.

$adaylar = @(
    "$env:ProgramFiles\Webots\msys64\mingw64\bin\webotsw.exe",
    "$env:LOCALAPPDATA\Programs\Webots\msys64\mingw64\bin\webotsw.exe"
)
$webots = $adaylar | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $webots) {
    Write-Host "Webots bulunamadi. Kurulum klasorunu Claude'a bildir."
    Read-Host "Kapatmak icin Enter'a bas"
    exit
}

# Sorunlu klasorleri PATH'ten cikar (sadece bu oturum icin)
$env:PATH = ($env:PATH -split ';' | Where-Object { $_ -and ($_ -notmatch 'MySQL|Julia') }) -join ';'

$dunya = Join-Path $PSScriptRoot 'worlds\wrestling_llm.wbt'
Write-Host "Webots aciliyor: $webots"
Start-Process -FilePath $webots -ArgumentList "`"$dunya`""
