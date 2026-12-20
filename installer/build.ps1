# Builds dist\StockTagger-Setup-<version>.exe
# Run: powershell -ExecutionPolicy Bypass -File installer\build.ps1
# Needs Python and Inno Setup (winget install JRSoftware.InnoSetup --scope user)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
Set-Location $root

function Invoke-Step($what, [scriptblock]$step) {
    Write-Host "[+] $what"
    & $step
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup is missing. Run: winget install JRSoftware.InnoSetup --scope user" }

# A separate environment holds only what the app needs
$python = "$root\.venv-build\Scripts\python.exe"
if (-not (Test-Path $python)) { Invoke-Step "Creating the build environment" { python -m venv .venv-build } }
Invoke-Step "Installing libraries" {
    & $python -m pip install --quiet --disable-pip-version-check -r stock_tagger\requirements.txt pyinstaller
}
$version = & $python -c "import sys; sys.path.insert(0, 'stock_tagger'); from version import VERSION; print(VERSION)"

$null = New-Item -ItemType Directory -Force build
Invoke-Step "Collecting licences" { & $python installer\collect_licenses.py build\licenses }

$numbers = (($version -split "\.") + "0") -join ", "
[IO.File]::WriteAllText("$root\build\version_info.txt", @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($numbers), prodvers=($numbers)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', 'Stock Tagger'), StringStruct('ProductName', 'Stock Tagger'),
      StringStruct('CompanyName', 'Shlomi'), StringStruct('OriginalFilename', 'StockTagger.exe'),
      StringStruct('FileVersion', '$version'), StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"@)

Invoke-Step "Building the app" {
    & $python -m PyInstaller --noconfirm --clean --windowed --log-level ERROR --name StockTagger `
        --specpath build --workpath build\work --distpath dist `
        --icon "$root\stock_tagger\icon.ico" --version-file "$root\build\version_info.txt" `
        --paths LRTags.lrplugin --paths stock_tagger `
        --add-data "$root\stock_tagger\icon.ico;." --add-data "$root\build\licenses;licenses" `
        --add-data "$root\.venv-build\Lib\site-packages\spellchecker\resources\en.json.gz;spellchecker\resources" `
        --exclude-module iptcinfo3 --exclude-module pyexiv2 --exclude-module tkinter `
        stock_tagger\app.py
}

# The app must contain no keys or passwords
$private = Get-ChildItem dist\StockTagger -Recurse -File |
    Where-Object { $_.Name -match 'vision_key|credentials\.txt|_token\.txt|gemini_key|shutterstock' }
if ($private) { throw "Private files in the app: $($private.Name -join ', ')" }

# Test it without Python or any other program in reach
Write-Host "[+] Testing the app"
$report = "$root\build\self_test.txt"
if (Test-Path $report) { Remove-Item $report }
$path = $env:PATH
$env:PATH = "$env:SystemRoot\System32"
try {
    $test = Start-Process dist\StockTagger\StockTagger.exe -ArgumentList '--self-test', "`"$report`"" -PassThru
    $null = $test.Handle
    if (-not $test.WaitForExit(120000)) { Stop-Process -Id $test.Id -Force; throw "The self-test did not finish" }
} finally { $env:PATH = $path }
if ($test.ExitCode -ne 0) { throw "The self-test failed: $(if (Test-Path $report) { Get-Content $report -Raw })" }

Invoke-Step "Making the installer" { & $iscc /Qp "/DAppVersion=$version" installer\StockTagger.iss }
$setup = Get-Item "dist\StockTagger-Setup-$version.exe"
Write-Host "[+] Done: $($setup.FullName) ($([int]($setup.Length / 1MB)) MB)"
