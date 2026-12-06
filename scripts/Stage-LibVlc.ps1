# Stage the VideoLAN runtime for the single Windows installer.
[CmdletBinding()]
param([switch]$ArchiveOnly)
$ErrorActionPreference = 'Stop'
# Tauri can launch Windows PowerShell from a PowerShell 7 CI environment.
# Load the utility module for the actual host rather than the inherited search path.
Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Utility/Microsoft.PowerShell.Utility.psd1') -ErrorAction Stop
$mediaMarkRepo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$mediaMarkCache = Join-Path $mediaMarkRepo 'runtime/libvlc'
$mediaMarkArchive = Join-Path $mediaMarkCache 'vlc-3.0.23-win64.zip'
$mediaMarkHash = '992D19DBD0B8A7CDE9167D2F7780B1EF6F92ACC8A71ACFA736101A21F35181E1'
$mediaMarkUrl = 'https://download.videolan.org/pub/videolan/vlc/3.0.23/win64/vlc-3.0.23-win64.zip'
New-Item -ItemType Directory -Path $mediaMarkCache -Force | Out-Null
if (!(Test-Path -LiteralPath $mediaMarkArchive)) {
    $mediaMarkDownload = Join-Path $mediaMarkCache ([Guid]::NewGuid().ToString('N') + '.partial')
    try {
        curl.exe --fail --silent --show-error --location --proto '=https' --max-time 180 $mediaMarkUrl -o $mediaMarkDownload
        if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $mediaMarkDownload).Hash -ne $mediaMarkHash) {
            throw 'VideoLAN download failed validation.'
        }
        Move-Item -LiteralPath $mediaMarkDownload -Destination $mediaMarkArchive
    } finally {
        if (Test-Path -LiteralPath $mediaMarkDownload) { Remove-Item -LiteralPath $mediaMarkDownload }
    }
}
if ((Get-FileHash -LiteralPath $mediaMarkArchive).Hash -ne $mediaMarkHash) {
    throw 'Cached VideoLAN archive failed validation.'
}
if ($ArchiveOnly) {
    Write-Output $mediaMarkArchive
    return
}

$mediaMarkDestination = Join-Path $mediaMarkRepo 'apps/desktop/src-tauri/binaries/libvlc'
# Build-Sidecar.ps1 owns and refreshes binaries before this step.
if (Test-Path -LiteralPath $mediaMarkDestination) { throw 'Refresh the sidecar staging directory first.' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$mediaMarkZip = [IO.Compression.ZipFile]::OpenRead($mediaMarkArchive)
try {
    $mediaMarkPrefix = 'vlc-3.0.23/'
    foreach ($mediaMarkEntry in $mediaMarkZip.Entries) {
        if (!$mediaMarkEntry.FullName.StartsWith($mediaMarkPrefix)) { continue }
        $mediaMarkRelative = $mediaMarkEntry.FullName.Substring($mediaMarkPrefix.Length)
        if ($mediaMarkRelative -notmatch '^(libvlc(?:core)?\.dll|(?:COPYING|AUTHORS|THANKS|README)\.txt|plugins/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.+-]+\.(?:dll|dat))$') { continue }
        $mediaMarkTarget = [IO.Path]::GetFullPath((Join-Path $mediaMarkDestination $mediaMarkRelative))
        if (!$mediaMarkTarget.StartsWith($mediaMarkDestination + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Unexpected VideoLAN archive path.'
        }
        New-Item -ItemType Directory -Path (Split-Path -Parent $mediaMarkTarget) -Force | Out-Null
        [IO.Compression.ZipFileExtensions]::ExtractToFile($mediaMarkEntry, $mediaMarkTarget)
    }
} finally { $mediaMarkZip.Dispose() }
foreach ($mediaMarkRequired in @('libvlc.dll', 'libvlccore.dll', 'COPYING.txt', 'plugins/codec', 'plugins/video_output', 'plugins/audio_output')) {
    if (!(Test-Path -LiteralPath (Join-Path $mediaMarkDestination $mediaMarkRequired))) {
        throw 'The staged VideoLAN runtime is incomplete.'
    }
}
Write-Output 'Verified VideoLAN 3.0.23 x64 playback runtime staged.'
