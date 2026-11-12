# One user-facing installer. Portable staging is a development/test concern only.
[CmdletBinding()]
param([switch]$SkipBuild)
$ErrorActionPreference = 'Stop'
$mediaMarkRepoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $SkipBuild) {
    . (Join-Path $PSScriptRoot 'Use-ProjectRust.ps1')
    & npm.cmd --prefix (Join-Path $mediaMarkRepoRoot 'apps/desktop') run desktop:package -- -- --locked
    if ($LASTEXITCODE -ne 0) { throw 'MediaMark installer build failed; existing installer was preserved.' }
}
$mediaMarkConfig = Get-Content -LiteralPath (Join-Path $mediaMarkRepoRoot 'apps/desktop/src-tauri/tauri.conf.json') -Raw | ConvertFrom-Json
if ($mediaMarkConfig.identifier -ne 'io.mediamark.desktop' -or $mediaMarkConfig.productName -ne 'MediaMark') {
    throw 'Application identity changed; review data and upgrade compatibility before packaging.'
}
$mediaMarkInstaller = Join-Path $mediaMarkRepoRoot "apps/desktop/src-tauri/target/release/bundle/nsis/MediaMark_$($mediaMarkConfig.version)_x64-setup.exe"
if (-not (Test-Path -LiteralPath $mediaMarkInstaller -PathType Leaf)) {
    throw 'Current Windows x64 installer is missing. Run without -SkipBuild.'
}
$mediaMarkOutputDir = Join-Path $mediaMarkRepoRoot 'dist'
$mediaMarkOutput = Join-Path $mediaMarkOutputDir 'MediaMark-Setup.exe'
if (@(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $mediaMarkOutput }).Count) {
    throw 'The installer is running. Close it before replacing the distribution file.'
}
New-Item -ItemType Directory -Path $mediaMarkOutputDir -Force | Out-Null
$mediaMarkTemporary = Join-Path $mediaMarkOutputDir ('.MediaMark-Setup.' + [Guid]::NewGuid().ToString('N') + '.tmp')
try {
    Copy-Item -LiteralPath $mediaMarkInstaller -Destination $mediaMarkTemporary
    if ((Get-FileHash -LiteralPath $mediaMarkInstaller).Hash -ne (Get-FileHash -LiteralPath $mediaMarkTemporary).Hash) {
        throw 'Installer copy verification failed.'
    }
    Move-Item -LiteralPath $mediaMarkTemporary -Destination $mediaMarkOutput -Force
} finally {
    if (Test-Path -LiteralPath $mediaMarkTemporary) { Remove-Item -LiteralPath $mediaMarkTemporary }
}
Write-Output $mediaMarkOutput
