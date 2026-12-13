# Builds a standalone single-file Windows GUI executable at dist\hebrew-audio.exe
$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$VenvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating clean .venv..." -ForegroundColor Cyan
    python -m venv .venv
}

Write-Host "Installing dependencies into .venv..." -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip | Out-Null
& $VenvPython -m pip install -r requirements.txt -r requirements-dev.txt

Write-Host "Building dist\hebrew-audio.exe (GUI) with PyInstaller..." -ForegroundColor Cyan
& $VenvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "hebrew-audio" `
    --collect-all "edge_tts" `
    --collect-all "certifi" `
    --collect-all "truststore" `
    --collect-all "customtkinter" `
    --exclude-module "fitz" `
    --exclude-module "pymupdf" `
    --exclude-module "numpy" `
    --exclude-module "onnxruntime" `
    --hidden-import "ebooklib.epub" `
    gui.py

Copy-Item pronunciation.example.json dist\pronunciation.example.json -Force

Write-Host ""
Write-Host "Build complete!" -ForegroundColor Green
Write-Host "Executable: $ProjectDir\dist\hebrew-audio.exe" -ForegroundColor Green
