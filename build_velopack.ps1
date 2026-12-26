<#
.SYNOPSIS
    Construit l'exécutable PyInstaller et le package installateur Velopack localement.
.EXAMPLE
    .\build_velopack.ps1
    .\build_velopack.ps1 -Version "1.0.1"
#>
param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"

if (-not $Version) {
    $Version = (python -c "import version; print(version.APP_VERSION)").Trim()
}

Write-Host "=== 1. Build PyInstaller (v$Version) ===" -ForegroundColor Cyan
pyinstaller --clean --noconfirm cheques_impayes.spec
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== 2. Pack Velopack (v$Version) ===" -ForegroundColor Cyan
vpk pack `
    --packId ChequesImpayes `
    --packVersion $Version `
    --packDir dist\ChequesImpayes `
    --mainExe ChequesImpayes.exe `
    --packTitle "Gestion Chèques Impayés" `
    --outputDir Releases
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n✅ Package Velopack prêt dans .\Releases\" -ForegroundColor Green
Get-ChildItem Releases | Select-Object Name, Length
