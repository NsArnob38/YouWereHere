$ErrorActionPreference = 'Stop'
$mediaMarkRepoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$mediaMarkPython = Join-Path $mediaMarkRepoRoot 'backend/.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $mediaMarkPython)) {
    throw 'Create the locked backend environment first; see docs/development/SETUP.md.'
}
$mediaMarkBuildRoot = Join-Path $mediaMarkRepoRoot 'runtime/pyinstaller'
$mediaMarkBinaryName = 'mediamark-sidecar-x86_64-pc-windows-msvc'
$mediaMarkOutputRoot = Join-Path $mediaMarkRepoRoot 'apps/desktop/src-tauri/binaries'
& $mediaMarkPython -m PyInstaller --noconfirm --onedir --console --name $mediaMarkBinaryName `
    --distpath (Join-Path $mediaMarkBuildRoot 'dist') `
    --workpath (Join-Path $mediaMarkBuildRoot 'build') `
    --specpath $mediaMarkBuildRoot --paths (Join-Path $mediaMarkRepoRoot 'backend') `
    --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl `
    --hidden-import uvicorn.lifespan.on --hidden-import sqlalchemy.dialects.sqlite.pysqlite `
    --add-data ((Join-Path $mediaMarkRepoRoot 'backend/mediamark/db/migrations') + ';mediamark/db/migrations') `
    --add-data ((Join-Path $mediaMarkRepoRoot 'backend/mediamark/core/supabase_public.json') + ';mediamark/core') `
    (Join-Path $mediaMarkRepoRoot 'backend/mediamark/sidecar.py')
if ($LASTEXITCODE -ne 0) { throw 'Sidecar freeze failed.' }
# Replace only this generated staging directory; validate its absolute target first.
$mediaMarkExpectedOutput = [System.IO.Path]::GetFullPath((Join-Path $mediaMarkRepoRoot 'apps/desktop/src-tauri/binaries'))
if ([System.IO.Path]::GetFullPath($mediaMarkOutputRoot) -ne $mediaMarkExpectedOutput -or
    -not $mediaMarkExpectedOutput.StartsWith($mediaMarkRepoRoot + [System.IO.Path]::DirectorySeparatorChar)) {
    throw 'Unexpected sidecar staging path.'
}
if (Test-Path -LiteralPath $mediaMarkOutputRoot) {
    Remove-Item -LiteralPath $mediaMarkOutputRoot -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $mediaMarkBuildRoot "dist/$mediaMarkBinaryName") -Destination $mediaMarkOutputRoot -Recurse
Write-Output 'Frozen Windows x64 sidecar staged. No system Python is invoked by this executable.'
