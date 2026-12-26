$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path "tc_desk_logo.ico")) {
    throw "The required tc_desk_logo.ico application icon is missing."
}

$arguments = @(
    "--noconfirm",
    "--clean",
    "--windowed",
    "--name", "TCDesk",
    "--icon=tc_desk_logo.ico",
    "--add-data", "app\ui\web;app\ui\web",
    "--hidden-import", "PySide6.QtWebChannel",
    "--hidden-import", "PySide6.QtWebEngineCore",
    "--hidden-import", "PySide6.QtWebEngineWidgets",
    "app\main.py"
)

$template = "PG_TC_FORMAT_2026_Unicode_Template.docx"
if (Test-Path $template) {
    $arguments += @("--add-data", "$template;.")
} else {
    Write-Warning "The ignored Unicode template is absent. Include it locally before building to enable TC export."
}

$python = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}
& $python -m PyInstaller @arguments
