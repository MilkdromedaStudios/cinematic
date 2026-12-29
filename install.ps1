# Windows installer: private Python + Blender inside this folder, nothing system-wide.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Set-Location $PSScriptRoot
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.cine\python"
if (-not $env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = "$PWD\.cine\uv-cache" }
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (code $LASTEXITCODE)" } }

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = "$PWD\.cine\bin\uv.exe" }
if (-not (Test-Path $uv)) {
  Write-Host "Downloading uv (Python package manager)"
  New-Item -ItemType Directory -Force "$PWD\.cine\bin" | Out-Null
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "aarch64" } else { "x86_64" }
  $zip = "$PWD\.cine\uv.zip"
  Invoke-WebRequest -UseBasicParsing "https://github.com/astral-sh/uv/releases/latest/download/uv-$arch-pc-windows-msvc.zip" -OutFile $zip
  Expand-Archive -Force $zip "$PWD\.cine\bin"
  Remove-Item $zip
}
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $uv venv --python 3.13 .venv; Check "Creating the Python environment" }
Write-Host "Installing Blender and the Python packages (about 400 MB)"
& $uv pip install --python .venv\Scripts\python.exe -r requirements.txt --extra-index-url https://download.blender.org/pypi/
Check "Installing packages"
if (Test-Path "$PWD\.cine\uv-cache") { Remove-Item -Recurse -Force "$PWD\.cine\uv-cache" }
& .venv\Scripts\python.exe -m cine doctor
Check "The hardware check"
Write-Host ""
Write-Host "Ready. Try:  cine preview examples\kitchen.cine"
