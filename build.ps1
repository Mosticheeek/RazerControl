$ErrorActionPreference = "Stop"

$VenvPy = ".\.venv\Scripts\python.exe"
$VenvPip = ".\.venv\Scripts\pip.exe"
$PyInstaller = ".\.venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Host "[1/3] Creating virtual environment (.venv)..." -ForegroundColor Cyan
    python -m venv .venv
}

Write-Host "[2/3] Installing build dependencies..." -ForegroundColor Cyan
& $VenvPip install --upgrade pip
& $VenvPip install -r requirements-dev.txt

Write-Host "[3/3] Building RazerControl.exe with PyInstaller (onedir, single runtime process)..." -ForegroundColor Cyan
& $PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name "RazerControl" `
    --icon "logo.ico" `
    --hidden-import "hid" `
    --collect-binaries "hidapi" `
    razer_control.py

Write-Host "Build completed: dist\RazerControl\RazerControl.exe" -ForegroundColor Green

$Iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($Iscc) {
    Write-Host "Compiling single-file installer with Inno Setup..." -ForegroundColor Cyan
    & $Iscc.Source "setup.iss"
} else {
    Write-Host "Inno Setup (iscc) not found in PATH. Open setup.iss in Inno Setup Compiler to create RazerControl_Setup_2.4.0.exe." -ForegroundColor Yellow
}
