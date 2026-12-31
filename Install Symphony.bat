@echo off
rem Installs Symphony: double-click. What it does stands below, in plain text.
setlocal
title Symphony
set "SYMPHONY_BAT=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:SYMPHONY_BAT); Invoke-Expression $t.Substring($t.IndexOf('#PS'+'START'))"
echo.
if not defined SYMPHONY_DIR pause
exit /b
#PSSTART
# Installs Symphony, or repairs it. Written for the PowerShell that comes with Windows (5.1). No administrator rights, no service.
# What it does: the program from GitHub (branch "release"), Python from python.org into Symphony's own folder, shortcuts, an entry under "Installed apps".
# Running it again: only the program's files are renewed. Chats, projects, settings, keys and models are never touched.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Repo = 'automagick-code/ai-agent'
$Zip = "https://codeload.github.com/$Repo/zip/refs/heads/release"
$PythonUrl = 'https://www.python.org/ftp/python/3.15.2/python-3.15.2-embed-amd64.zip'
$PythonSum = 'd012f3aa29cf07436dae8aea1fec0fd195c2612a0b059b1f915ae0afb9ad1f62'
$PipUrl = 'https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl'
$PipSum = '5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb'
$His = @('config', 'logs', 'cache', 'Models', 'runtime', 'python3152', 'Chats', 'Projects', 'versions', 'backups', 'trials', 'archive', 'research', '.git')   # as KEEP in core/self_update.py

function Say($text) { Write-Host "  $text" }
function Stop-Here($text) { throw "STOP $text" }

function Get-File($url, $to, $sum) {
    for ($n = 1; $n -le 4; $n++) {
        try { Invoke-WebRequest -Uri $url -OutFile $to -UseBasicParsing; break }
        catch { if ($n -eq 4) { Stop-Here "This could not be downloaded: $url`n  $($_.Exception.Message)`n  Is the internet there? Then try again in a few minutes." }; Start-Sleep -Seconds (3 * $n) }
    }
    if ($sum -and (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash.ToLower() -ne $sum) { Remove-Item -LiteralPath $to -Force; Stop-Here "The download is not the real one (its fingerprint is wrong): $url. Nothing was installed from it." }
}

function Open-Zip($file, $to) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Recurse -Force }
    [IO.Compression.ZipFile]::ExtractToDirectory($file, $to)
}

function Test-Symphony($dir) { (Test-Path -LiteralPath (Join-Path $dir 'Symphony.vbs')) -and (Test-Path -LiteralPath (Join-Path (Join-Path $dir 'core') 'app.py')) }

function Test-Place($dir) {
    if (-not [IO.Path]::IsPathRooted($dir) -or $dir.StartsWith('\\')) { return 'Write the whole path, beginning with the drive, such as C:\Symphony.' }
    if ($dir.TrimEnd('\', '/').Length -lt 4) { return 'Not a whole drive. Name a folder, such as C:\Symphony.' }
    foreach ($bad in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:windir)) { if ($bad -and ($dir + '\').StartsWith($bad + '\', 'OrdinalIgnoreCase')) { return 'Windows protects that folder, and Symphony has to write into its own. Take another one.' } }
    if ($env:OneDrive -and ($dir + '\').StartsWith($env:OneDrive + '\', 'OrdinalIgnoreCase')) { return 'That folder is copied to OneDrive, with all chats and models. Take one outside of it.' }
    if (Test-Path -LiteralPath $dir) {
        if (Test-Path -LiteralPath $dir -PathType Leaf) { return 'That is a file.' }
        if (Test-Path -LiteralPath (Join-Path $dir '.git')) { return 'That is a working copy of the code (git). This installer leaves it alone.' }
        $kept = Test-Path -LiteralPath (Join-Path (Join-Path $dir 'config') 'home.json')   # the program was taken away, his things stayed
        if (-not $kept -and -not (Test-Symphony $dir) -and (Get-ChildItem -LiteralPath $dir -Force | Select-Object -First 1)) { return 'There is something else in that folder. Take an empty or a new one.' }
    }
    return ''
}

function Get-Running($dir) {
    $top = $dir.TrimEnd('\') + '\'
    @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($top, 'OrdinalIgnoreCase') })
}

function Get-Place {
    if ($env:SYMPHONY_DIR) { $dir = $env:SYMPHONY_DIR; $no = Test-Place $dir; if ($no) { Stop-Here $no }; return $dir.TrimEnd('\') }
    $usual = Join-Path $env:USERPROFILE 'Symphony'
    while ($true) {
        Write-Host ''
        Say 'Where shall Symphony live? Models are large: 10 to 50 GB free is good.'
        $dir = (Read-Host "  Press Enter for $usual, or write another folder").Trim().Trim('"')
        if (-not $dir) { $dir = $usual }
        $no = Test-Place $dir
        if (-not $no) { return $dir.TrimEnd('\') }
        Write-Host "  $no" -ForegroundColor Yellow
    }
}

function Install-Program($dir, $temp) {
    Say 'Getting Symphony from GitHub ...'
    $file = Join-Path $temp 'symphony.zip'
    Get-File $Zip $file ''
    $open = Join-Path $temp 'symphony'
    Open-Zip $file $open
    $new = (Get-ChildItem -LiteralPath $open -Directory | Select-Object -First 1).FullName
    if (-not $new -or -not (Test-Symphony $new) -or -not (Test-Path -LiteralPath (Join-Path $new 'main.py'))) { Stop-Here 'The download of Symphony is not whole. Try again.' }
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $new -Force) {
        if ($His -contains $item.Name) { continue }
        $to = Join-Path $dir $item.Name
        if ($item.PSIsContainer) {
            $pair = $null                                   # the extension's own key stays
            if ($item.Name -eq 'extension' -and (Test-Path -LiteralPath (Join-Path $to 'pair.json'))) { $pair = [IO.File]::ReadAllText((Join-Path $to 'pair.json')) }
            if (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Recurse -Force }
            Copy-Item -LiteralPath $item.FullName -Destination $to -Recurse -Force
            if ($pair) { [IO.File]::WriteAllText((Join-Path $to 'pair.json'), $pair) }
        } else { Copy-Item -LiteralPath $item.FullName -Destination $to -Force }
    }
    (Get-Content -LiteralPath (Join-Path $dir 'version.json') -Raw -Encoding UTF8 | ConvertFrom-Json).version
}

function Install-Python($dir, $temp) {
    $py = Join-Path $dir 'python3152'
    if ((Test-Path -LiteralPath (Join-Path $py 'pythonw.exe')) -and (Test-Path -LiteralPath (Join-Path $py 'python315.zip'))) { Say 'Python 3.15.2 is there already.' }
    else {
        Say 'Getting Python 3.15.2 from python.org, only for Symphony ...'
        $file = Join-Path $temp 'python.zip'
        Get-File $PythonUrl $file $PythonSum
        Open-Zip $file (Join-Path $temp 'python')
        if (-not (Test-Path -LiteralPath $py)) { New-Item -ItemType Directory -Path $py | Out-Null }
        Copy-Item -Path (Join-Path (Join-Path $temp 'python') '*') -Destination $py -Recurse -Force
    }
    [IO.File]::WriteAllText((Join-Path $py 'python315._pth'), "python315.zip`r`n.`r`nimport site`r`n")   # so that additions can be found
}

function Install-Extras($dir, $temp) {
    # Symphony needs none of them. Whatever goes wrong here stops nothing.
    $py = Join-Path $dir 'python3152'
    $lib = Join-Path (Join-Path $py 'Lib') 'site-packages'
    try {
        if (-not (Test-Path -LiteralPath (Join-Path $lib 'pip'))) {
            $file = Join-Path $temp 'pip.zip'
            Get-File $PipUrl $file $PipSum
            Open-Zip $file (Join-Path $temp 'pip')
            New-Item -ItemType Directory -Force -Path $lib | Out-Null
            Copy-Item -Path (Join-Path (Join-Path $temp 'pip') '*') -Destination $lib -Recurse -Force
        }
        Say 'Getting the additions for scripts of the model: charts, pictures, PDF, web (about 50 MB) ...'
        $ok = Invoke-Python $py @('-m', 'pip', 'install', '--no-input', '--disable-pip-version-check', '--no-warn-script-location', '--only-binary', ':all:', '-q', '-r', (Join-Path (Join-Path $dir 'catalog') 'python_extras.txt'))
        if (-not $ok) { Say 'They could not be had now. Symphony works without them; run this installer again later to get them.' }
    } catch { Say "The additions could not be had now ($($_.Exception.Message.Split("`n")[0])). Symphony works without them." }
}

function Invoke-Python($py, $arguments) {
    $ErrorActionPreference = 'Continue'                     # words on the error line are no fault
    & (Join-Path $py 'python.exe') @arguments 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match 'ERROR' } | Select-Object -First 2 | ForEach-Object { Say $_ }
    $LASTEXITCODE -eq 0
}

function Set-First($dir) {
    # A new one: core/new_here.py puts chats and projects into Symphony's folder and begins with careful settings.
    $config = Join-Path $dir 'config'
    if (-not (Test-Path -LiteralPath (Join-Path $config 'home.json')) -and -not (Test-Path -LiteralPath (Join-Path $config 'settings.json'))) {
        New-Item -ItemType Directory -Force -Path $config | Out-Null
        [IO.File]::WriteAllText((Join-Path $config 'new_here'), 'installed')
    }
}

function New-Shortcuts($dir) {
    $sh = New-Object -ComObject WScript.Shell
    foreach ($place in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
        $s = $sh.CreateShortcut((Join-Path $place 'Symphony.lnk'))
        $s.TargetPath = Join-Path ([Environment]::GetFolderPath('System')) 'wscript.exe'
        $s.Arguments = '"' + (Join-Path $dir 'Symphony.vbs') + '"'
        $s.WorkingDirectory = $dir
        $s.IconLocation = Join-Path $dir 'static\img\yours.ico'
        $s.Save()
    }
}

function Set-AppEntry($dir, $version) {
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Symphony'
    New-Item -Path $key -Force | Out-Null
    $bat = Join-Path $dir 'Uninstall Symphony.bat'
    foreach ($p in @{ DisplayName = 'Symphony'; DisplayVersion = "$version"; Publisher = 'automagick-code'; InstallLocation = $dir; DisplayIcon = (Join-Path $dir 'static\img\yours.ico'); UninstallString = "`"$bat`""; URLInfoAbout = "https://github.com/$Repo" }.GetEnumerator()) { New-ItemProperty -Path $key -Name $p.Key -Value $p.Value -PropertyType String -Force | Out-Null }
    foreach ($p in 'NoModify', 'NoRepair') { New-ItemProperty -Path $key -Name $p -Value 1 -PropertyType DWord -Force | Out-Null }
}

function Test-Machine {
    if (-not [Environment]::Is64BitOperatingSystem) { Stop-Here 'Symphony needs a 64-bit Windows.' }
    if ([Environment]::OSVersion.Version.Major -lt 10) { Stop-Here 'Symphony needs Windows 10 or 11.' }
    if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) { Write-Host '  No NVIDIA card was found. Symphony was only tried with NVIDIA cards; without one, models run slowly or not at all.' -ForegroundColor Yellow }
}

function Install-Symphony {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Write-Host ''
    Write-Host '  Symphony' -ForegroundColor Green
    Test-Machine
    $dir = Get-Place
    while (@(Get-Running $dir).Count) {
        if ($env:SYMPHONY_DIR) { Stop-Here 'Symphony is running. Close it first.' }
        Write-Host '  Symphony is running. Close its window (and its icon by the clock) first.' -ForegroundColor Yellow
        Read-Host '  Then press Enter' | Out-Null
    }
    $temp = Join-Path ([IO.Path]::GetTempPath()) ('symphony-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Path $temp | Out-Null
    try {
        $version = Install-Program $dir $temp
        Install-Python $dir $temp
        Install-Extras $dir $temp
        Set-First $dir
        New-Shortcuts $dir
        Set-AppEntry $dir $version
    } finally { Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue }
    Write-Host ''
    Write-Host "  Symphony $version is installed in $dir" -ForegroundColor Green
    Say 'It starts now. Later: the shortcut on your desktop or in the Start menu.'
    Say 'First steps, in Symphony, under the gear at the bottom left:'
    Say '  1. Models, Model settings, "Versions of llama.cpp on this PC": get one.'
    Say '  2. Models, Model library: get a model that fits your card.'
    Start-Symphony $dir
}

function Start-Symphony($dir) { if (-not $env:SYMPHONY_QUIET) { Start-Process -FilePath 'wscript.exe' -ArgumentList ('"' + (Join-Path $dir 'Symphony.vbs') + '"') -WorkingDirectory $dir } }

if (-not $env:SYMPHONY_TEST) {
    try { Install-Symphony; exit 0 }
    catch {
        Write-Host ''
        $said = "$($_.Exception.Message)"
        if ($said.StartsWith('STOP ')) { Write-Host ('  ' + $said.Substring(5)) -ForegroundColor Yellow } else { Write-Host "  Something went wrong: $said" -ForegroundColor Red; Say "At: $($_.InvocationInfo.PositionMessage.Split("`n")[0])" }
        exit 1
    }
}
