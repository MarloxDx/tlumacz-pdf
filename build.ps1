# Budowanie lokalne na Windows (to samo, co robi GitHub Actions).
# Wymaga: Python 3.12 lub 3.13 (python.org, zaznacz "Add python.exe to PATH")
#         oraz Inno Setup 6 (https://jrsoftware.org/isdl.php albo: winget install JRSoftware.InnoSetup).
# Uruchomienie: prawy klik -> "Uruchom za pomocą programu PowerShell",
#           dwuklik na zbuduj_windows.bat
#           lub:  powershell -ExecutionPolicy Bypass -File build.ps1
#
# Wynik w folderze installer_output\:
#   TlumaczPDF-Setup-<wersja>.exe     instalator
#   TlumaczPDF-Portable-<wersja>.zip  wersja przenośna (bez instalacji)
#   SHA256SUMS.txt                    sumy kontrolne obu plików
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Checked {
    # Uruchamia program i przerywa skrypt, gdy zakończy się błędem.
    # (zwykła funkcja z $args, żeby argumenty typu -m trafiały do programu bez zmian)
    $exe = $args[0]
    $rest = @($args | Select-Object -Skip 1)   # zawsze tablica (pojedynczy napis rozbiłby się na litery)
    & $exe @rest
    if ($LASTEXITCODE -ne 0) { throw "Polecenie nie powiodło się ($LASTEXITCODE): $args" }
}

$version = (Select-String -Path "app\__init__.py" -Pattern 'APP_VERSION\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "== Tłumacz PDF $version ==" -ForegroundColor Cyan

Write-Host "== Środowisko Python ==" -ForegroundColor Cyan
if (-not (Test-Path ".venv")) {
    # najpierw launcher "py" (instalator z python.org), bo "python" bywa skrótem do Microsoft Store
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $ver = $null
        foreach ($v in "3.13", "3.12") {
            $ErrorActionPreference = "Continue"      # brak danej wersji to nie błąd skryptu
            & py "-$v" -c "import tkinter" 2>$null | Out-Null
            $ok = ($LASTEXITCODE -eq 0)
            $ErrorActionPreference = "Stop"
            if ($ok) { $ver = $v; break }
        }
        if (-not $ver) { throw "Nie znaleziono Pythona 3.12 ani 3.13 z Tkinter. Zainstaluj go ze strony https://www.python.org/downloads/windows/" }
        Invoke-Checked py "-$ver" -m venv .venv
    } else {
        Invoke-Checked python -m venv .venv
    }
}
$py = ".\.venv\Scripts\python.exe"
Invoke-Checked $py -m pip install --upgrade pip
Invoke-Checked $py -m pip install -r requirements.txt pyinstaller

Write-Host "== Model offline (angielski -> polski) ==" -ForegroundColor Cyan
Invoke-Checked $py tools\pobierz_model.py en pl models

Write-Host "== Test ==" -ForegroundColor Cyan
Invoke-Checked $py tests\smoke_test.py

Write-Host "== PyInstaller ==" -ForegroundColor Cyan
Invoke-Checked $py -m PyInstaller TlumaczPDF.spec --noconfirm --clean

Write-Host "== Licencje ==" -ForegroundColor Cyan
Copy-Item LICENSE, THIRD_PARTY_NOTICES.md "dist\TlumaczPDF\"
Invoke-Checked $py tools\zbierz_licencje.py "dist\TlumaczPDF\THIRD_PARTY_LICENSES.txt"

Write-Host "== Instalator ==" -ForegroundColor Cyan
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    Write-Host "Nie znaleziono Inno Setup 6. Program jest w dist\TlumaczPDF\, ale instalatora nie zbudowano." -ForegroundColor Yellow
    Write-Host "Pobierz Inno Setup ze strony https://jrsoftware.org/isdl.php i uruchom skrypt ponownie."
    exit 1
}
Invoke-Checked $iscc /Q "/DMyAppVersion=$version" installer.iss

Write-Host "== Wersja przenośna (ZIP) ==" -ForegroundColor Cyan
$zip = "installer_output\TlumaczPDF-Portable-$version.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
# wpisy dodajemy ręcznie, z "/" w ścieżkach (Windows PowerShell 5.1 wstawiałby "\")
$srcDir = (Resolve-Path "dist\TlumaczPDF").Path
$archive = [System.IO.Compression.ZipFile]::Open((Join-Path $PSScriptRoot $zip), [System.IO.Compression.ZipArchiveMode]::Create)
try {
    Get-ChildItem $srcDir -Recurse -File | ForEach-Object {
        $name = "TlumaczPDF/" + $_.FullName.Substring($srcDir.Length + 1).Replace("\", "/")
        [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $_.FullName, $name,
            [System.IO.Compression.CompressionLevel]::Optimal)
    }
} finally { $archive.Dispose() }

Write-Host "== Sumy kontrolne ==" -ForegroundColor Cyan
$files = @("installer_output\TlumaczPDF-Setup-$version.exe", $zip)
$lines = foreach ($f in $files) { "{0}  {1}" -f (Get-FileHash $f -Algorithm SHA256).Hash.ToLower(), (Split-Path $f -Leaf) }
[System.IO.File]::WriteAllText((Join-Path $PSScriptRoot "installer_output\SHA256SUMS.txt"), (($lines -join "`n") + "`n"))

Write-Host "Gotowe: installer_output\" -ForegroundColor Green
Get-ChildItem installer_output | Format-Table Name, Length
