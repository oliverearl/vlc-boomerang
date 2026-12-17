# Install for the current desktop VLC user without requiring administrator rights.
$ErrorActionPreference = 'Stop'
$data = Join-Path $env:APPDATA 'vlc'
$helper = Join-Path $data 'boomerang-playback'
$extensions = Join-Path $data 'lua\extensions'
$venv = Join-Path $helper 'venv'
New-Item -ItemType Directory -Force -Path $helper, $extensions | Out-Null

if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py.exe -3 -m venv $venv
} else {
    & python.exe -m venv $venv
}
if ($LASTEXITCODE -ne 0) { throw 'Could not create the environment. Install Python 3.9 or newer.' }

& (Join-Path $venv 'Scripts\python.exe') -m pip install --only-binary=:all: -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install PyAV. Check your Python version and network connection.' }

Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'boomerang.py') -Destination $helper -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'boomerang.lua') -Destination $extensions -Force
Write-Host "Installed Boomerang Playback in $data. Restart VLC to load it."
