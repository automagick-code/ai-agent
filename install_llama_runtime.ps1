$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$runtimeDir = Join-Path $projectRoot 'runtime\llama.cpp'
$tempDir = Join-Path $env:TEMP 'ai-agent-llama-b12774'

if (Test-Path -LiteralPath (Join-Path $runtimeDir 'llama-server.exe')) {
    Write-Host 'The project-local llama.cpp server is already installed.'
    exit 0
}

$assets = @(
    @{
        Name = 'llama-b12774-bin-win-cuda-12.4-x64.zip'
        Sha256 = '7c2f8e99f7ffe244e5cba92e6c2b65f1d04fbabe8d4eb304d3fa200778ccf8f3'
    },
    @{
        Name = 'cudart-llama-bin-win-cuda-12.4-x64.zip'
        Sha256 = '8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6'
    }
)

New-Item -ItemType Directory -Force -Path $tempDir, $runtimeDir | Out-Null
foreach ($asset in $assets) {
    $archivePath = Join-Path $tempDir $asset.Name
    $downloadUrl = "https://github.com/ggml-org/llama.cpp/releases/download/b12774/$($asset.Name)"
    Write-Host "Downloading $($asset.Name)..."
    & curl.exe -L --fail --show-error --output $archivePath $downloadUrl
    if ($LASTEXITCODE -ne 0) {
        throw "Download failed for $($asset.Name)."
    }
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivePath).Hash.ToLowerInvariant()
    if ($actualHash -ne $asset.Sha256) {
        throw "The downloaded $($asset.Name) did not match its expected SHA-256 hash."
    }
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
foreach ($asset in $assets) {
    $archivePath = Join-Path $tempDir $asset.Name
    $zip = [System.IO.Compression.ZipFile]::OpenRead($archivePath)
    try {
        $destinationPrefix = [System.IO.Path]::GetFullPath($runtimeDir).TrimEnd('\') + '\'
        foreach ($entry in $zip.Entries) {
            $targetPath = [System.IO.Path]::GetFullPath((Join-Path $runtimeDir $entry.FullName))
            if (!$targetPath.StartsWith($destinationPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                throw "Unsafe archive path: $($entry.FullName)"
            }
        }
    }
    finally {
        $zip.Dispose()
    }
    Expand-Archive -LiteralPath $archivePath -DestinationPath $runtimeDir -Force
}

$serverExe = Join-Path $runtimeDir 'llama-server.exe'
if (!(Test-Path -LiteralPath $serverExe)) {
    throw 'The download finished, but llama-server.exe was not found after extraction.'
}
Write-Host 'The project-local CUDA llama.cpp runtime is ready.'
& $serverExe --version
