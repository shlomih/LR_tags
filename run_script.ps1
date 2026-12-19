# Sets up the virtual environment if needed, then tags existing photos with AI.
#
#   .\run_script.ps1 -Path "C:\Photos\Export"          tag a folder or a single photo
#   .\run_script.ps1 -Path "C:\Photos\Export" -Force   also redo photos that already have tags

param(
    [Parameter(Mandatory = $true, HelpMessage = "Folder of JPEGs, or a single JPEG")]
    [string]$Path,
    [switch]$Force
)

$projectRoot = $PSScriptRoot
$venvPath = Join-Path $projectRoot ".venv"
$venvPython = Join-Path $venvPath "Scripts\python.exe"
$pythonScript = Join-Path $projectRoot "LRTags.lrplugin\add_tags_to_existing_photo.py"
$requirementsFile = Join-Path $projectRoot "requirements.txt"

# Allow a path pasted with quotes around it
$Path = $Path.Trim().Trim('"')
if (-not (Test-Path -LiteralPath $Path)) {
    Write-Host "Path not found: $Path" -ForegroundColor Red
    exit 1
}
# A trailing backslash would escape the closing quote when passed to Python
$target = (Get-Item -LiteralPath $Path).FullName.TrimEnd('\')
if ($target.EndsWith(':')) { $target += '\' }

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "Creating virtual environment at $venvPath..." -ForegroundColor Yellow
    python -m venv $venvPath
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Could not create the virtual environment." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Checking requirements..." -ForegroundColor Yellow
& $venvPython -m pip install --quiet --disable-pip-version-check -r $requirementsFile
if ($LASTEXITCODE -ne 0) {
    Write-Host "Could not install the requirements." -ForegroundColor Red
    exit 1
}

$scriptArgs = @($pythonScript, "--path", $target)
if ($Force) { $scriptArgs += "--force" }
& $venvPython @scriptArgs
exit $LASTEXITCODE
