# Dot-source in the current PowerShell session. No user/machine settings are changed.
$mediaMarkRepositoryRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$mediaMarkToolchainRoot = Join-Path $mediaMarkRepositoryRoot 'runtime/toolchains'
$mediaMarkCargoRoot = Join-Path $mediaMarkToolchainRoot 'cargo'
$mediaMarkRustupRoot = Join-Path $mediaMarkToolchainRoot 'rustup'
$mediaMarkRustBin = Join-Path $mediaMarkCargoRoot 'bin'

if (-not (Test-Path -LiteralPath (Join-Path $mediaMarkRustBin 'rustup.exe'))) {
    throw 'Project-local Rust is not installed. Follow docs/development/SETUP.md.'
}

$env:CARGO_HOME = $mediaMarkCargoRoot
$env:RUSTUP_HOME = $mediaMarkRustupRoot
if (($env:PATH -split ';') -notcontains $mediaMarkRustBin) {
    $env:PATH = $mediaMarkRustBin + ';' + $env:PATH
}
