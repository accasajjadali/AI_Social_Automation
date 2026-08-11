param([switch]$Release)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (!(Test-Path $Python)) { throw 'Create the documented build virtual environment first.' }
& $Python -m PyInstaller --version | Out-Null
$Mode = if ($Release) { 'release' } else { 'debug' }
$Output = Join-Path $Root "build\windows\$Mode"
if (Test-Path $Output) { Remove-Item -Recurse -Force $Output }
& $Python -m PyInstaller --noconfirm --clean --distpath $Output --workpath (Join-Path $Root 'build\pyinstaller-work') (Join-Path $Root 'packaging\ai_media_studio.spec')
Write-Output "Built one-folder distribution at $Output"
