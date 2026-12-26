<#
.SYNOPSIS
    Compile l'application avec Nuitka (standalone optimisé) et génère le package Velopack.
.EXAMPLE
    .\build_velopack.ps1                 # Build release optimisé (LTO activé)
    .\build_velopack.ps1 -Fast           # Build rapide local (sans LTO, cache conservé)
    .\build_velopack.ps1 -Version 1.0.1  # Force une version précise
#>
param(
    [string]$Version = "",
    [switch]$Fast
)

$ErrorActionPreference = "Stop"

if (-not $Version) {
    $Version = (python -c "import version; print(version.APP_VERSION)").Trim()
}

$jobs = [Math]::Max(2, [int]$env:NUMBER_OF_PROCESSORS)
$lto  = if ($Fast) { "no" } else { "yes" }

Write-Host "=== 1. Compilation Nuitka standalone (v$Version | jobs=$jobs | LTO=$lto) ===" -ForegroundColor Cyan

$nuitkaArgs = @(
    "-m", "nuitka",
    "--standalone",
    "--windows-console-mode=disable",
    "--assume-yes-for-downloads",
    "--jobs=$jobs",
    "--lto=$lto",
    "--python-flag=no_docstrings",
    "--python-flag=no_asserts",
    "--enable-plugin=pyside6",
    "--include-qt-plugins=platforms,styles,imageformats,iconengines,printsupport",
    "--include-data-dir=assets=assets",
    "--include-package=velopack",
    "--nofollow-import-to=tkinter",
    "--nofollow-import-to=matplotlib",
    "--nofollow-import-to=scipy",
    "--nofollow-import-to=pandas",
    "--nofollow-import-to=numpy",
    "--nofollow-import-to=notebook",
    "--nofollow-import-to=IPython",
    "--nofollow-import-to=pytest",
    "--nofollow-import-to=unittest",
    "--nofollow-import-to=PySide6.QtWebEngine",
    "--nofollow-import-to=PySide6.QtWebEngineCore",
    "--nofollow-import-to=PySide6.QtWebEngineWidgets",
    "--nofollow-import-to=PySide6.Qt3DCore",
    "--nofollow-import-to=PySide6.Qt3DRender",
    "--nofollow-import-to=PySide6.QtMultimedia",
    "--nofollow-import-to=PySide6.QtMultimediaWidgets",
    "--nofollow-import-to=PySide6.QtQml",
    "--nofollow-import-to=PySide6.QtQuick",
    "--nofollow-import-to=PySide6.QtQuickWidgets",
    "--output-dir=build_nuitka",
    "--output-filename=ChequesImpayes.exe",
    "--company-name=TN-Finance",
    "--product-name=Gestion Cheques Impayes",
    "--file-version=$Version",
    "--product-version=$Version",
    "main.py"
)

python @nuitkaArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n=== 2. Packaging Velopack (v$Version) ===" -ForegroundColor Cyan
vpk pack `
    --packId ChequesImpayes `
    --packVersion $Version `
    --packDir build_nuitka\main.dist `
    --mainExe ChequesImpayes.exe `
    --packTitle "Gestion Chèques Impayés" `
    --outputDir Releases
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n✅ Package Velopack (Nuitka) prêt dans .\Releases\" -ForegroundColor Green
Get-ChildItem Releases | Select-Object Name, Length
