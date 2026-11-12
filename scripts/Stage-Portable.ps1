# Developer smoke/VM staging only. Users receive dist/MediaMark-Setup.exe.
$ErrorActionPreference = 'Stop'
$mediaMarkRepoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$mediaMarkRelease = Join-Path $mediaMarkRepoRoot 'apps/desktop/src-tauri/target/release'
$mediaMarkPortable = [System.IO.Path]::GetFullPath((Join-Path $mediaMarkRepoRoot 'runtime/portable/MediaMark Desktop'))
foreach ($mediaMarkRequired in @('mediamark-desktop.exe', 'mediamark-sidecar.exe', '_internal')) {
    if (-not (Test-Path -LiteralPath (Join-Path $mediaMarkRelease $mediaMarkRequired))) {
        throw 'Run the locked release desktop build first; release runtime files are missing.'
    }
}
if (-not $mediaMarkPortable.StartsWith($mediaMarkRepoRoot + [System.IO.Path]::DirectorySeparatorChar) -or
    $mediaMarkPortable -ne (Join-Path $mediaMarkRepoRoot 'runtime/portable/MediaMark Desktop')) {
    throw 'Unexpected portable staging path.'
}
if (Test-Path -LiteralPath $mediaMarkPortable) {
    $mediaMarkRunning = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and $_.Path.StartsWith($mediaMarkPortable + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)
    })
    if ($mediaMarkRunning.Count) { throw 'Portable test build is running; close it before staging.' }
    Remove-Item -LiteralPath $mediaMarkPortable -Recurse -Force
}
New-Item -ItemType Directory -Path $mediaMarkPortable -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $mediaMarkRelease 'mediamark-desktop.exe') -Destination (Join-Path $mediaMarkPortable 'MediaMark.exe')
Copy-Item -LiteralPath (Join-Path $mediaMarkRelease 'mediamark-sidecar.exe') -Destination $mediaMarkPortable
Copy-Item -LiteralPath (Join-Path $mediaMarkRelease '_internal') -Destination $mediaMarkPortable -Recurse
Write-Output $mediaMarkPortable
