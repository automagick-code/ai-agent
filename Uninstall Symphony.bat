@echo off
rem Takes Symphony away: double-click. It asks what shall stay.
setlocal
title Symphony
if not defined SYMPHONY_HOME (
  set "SYMPHONY_HOME=%~dp0"
  copy /y "%~f0" "%TEMP%\symphony-uninstall.bat" >nul
  cd /d "%TEMP%"
  "%TEMP%\symphony-uninstall.bat"
)
set "SYMPHONY_BAT=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:SYMPHONY_BAT); Invoke-Expression $t.Substring($t.IndexOf('#PS'+'START'))"
echo.
if not defined SYMPHONY_ANSWER pause
exit /b
#PSSTART
# Takes Symphony away. Asks first whether chats, settings and models stay. Deletes only inside Symphony's own folder, and only what is named here.
$ErrorActionPreference = 'Stop'
$Program = @('core', 'web', 'static', 'catalog', 'extension', 'tasks', 'tools', 'docs', 'help', 'python3152', 'runtime', 'versions', 'cache', 'logs', '__pycache__', 'main.py', 'start.py', 'version.json', 'Symphony.vbs', 'README.md', 'LICENSE', 'AGENTS.md', 'Install Symphony.bat', 'Uninstall Symphony.bat')
$Yours = @('Chats', 'Projects', 'config', 'Models', 'backups', 'trials')

function Say($text) { Write-Host "  $text" }
function Stop-Here($text) { throw "STOP $text" }
function Get-Running($dir) {
    $top = $dir.TrimEnd('\') + '\'
    @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($top, 'OrdinalIgnoreCase') })
}

function Test-Folder($dir) {
    if (-not $dir -or $dir.TrimEnd('\', '/').Length -lt 4) { Stop-Here 'This is no folder of Symphony.' }
    if (Test-Path -LiteralPath (Join-Path $dir '.git')) { Stop-Here 'This is a working copy of the code (git). It is not touched.' }
    if (-not ((Test-Path -LiteralPath (Join-Path $dir 'Symphony.vbs')) -and (Test-Path -LiteralPath (Join-Path (Join-Path $dir 'core') 'app.py')))) { Stop-Here "Symphony is not in $dir." }
}

function Remove-Named($dir, $names) {
    foreach ($name in $names) {
        $path = Join-Path $dir $name
        if (-not (Test-Path -LiteralPath $path)) { continue }
        $item = Get-Item -LiteralPath $path -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { Say "$name leads to another place: left as it is."; continue }
        try { Remove-Item -LiteralPath $path -Recurse -Force } catch { Say "$name could not be deleted whole: $($_.Exception.Message)" }
    }
}

function Remove-Entries($dir) {
    $sh = New-Object -ComObject WScript.Shell
    foreach ($place in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
        $file = Join-Path $place 'Symphony.lnk'
        if (Test-Path -LiteralPath $file) { $s = $sh.CreateShortcut($file); if ("$($s.Arguments) $($s.TargetPath) $($s.WorkingDirectory)".IndexOf($dir, [StringComparison]::OrdinalIgnoreCase) -ge 0) { Remove-Item -LiteralPath $file -Force } }
    }
    $auto = Join-Path ([Environment]::GetFolderPath('Startup')) 'Symphony.vbs'
    if ((Test-Path -LiteralPath $auto) -and [IO.File]::ReadAllText($auto).IndexOf($dir, [StringComparison]::OrdinalIgnoreCase) -ge 0) { Remove-Item -LiteralPath $auto -Force }
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Symphony'
    if ((Test-Path $key) -and (Get-ItemProperty $key).InstallLocation -eq $dir) { Remove-Item -Path $key -Recurse -Force }
}

function Get-Answer {
    if ($env:SYMPHONY_ANSWER) { return $env:SYMPHONY_ANSWER }
    Say 'What shall go?'
    Say '  1  Only the program. Chats, projects, settings, keys and models stay in the folder.'
    Say '  2  Everything, also chats, projects and models. That can not be undone.'
    Say '  Enter  Nothing.'
    $a = (Read-Host '  1, 2 or Enter').Trim()
    if ($a -eq '2' -and (Read-Host '  Write DELETE to delete chats, projects, settings and models for good') -cne 'DELETE') { return '' }
    return $a
}

function Uninstall-Symphony($dir) {
    $dir = $dir.TrimEnd('\')
    Write-Host ''
    Write-Host "  Symphony in $dir" -ForegroundColor Green
    Test-Folder $dir
    $a = Get-Answer
    if ($a -ne '1' -and $a -ne '2') { Say 'Nothing was changed.'; return }
    while (@(Get-Running $dir).Count) {
        if ($env:SYMPHONY_ANSWER) { Stop-Here 'Symphony is running. Close it first.' }
        Write-Host '  Symphony is running. Close its window (and its icon by the clock) first.' -ForegroundColor Yellow
        Read-Host '  Then press Enter' | Out-Null
    }
    Set-Location ([IO.Path]::GetTempPath())
    Remove-Entries $dir
    Remove-Named $dir $Program
    if ($a -eq '2') { Remove-Named $dir $Yours }
    $left = @(Get-ChildItem -LiteralPath $dir -Force)
    if (-not $left.Count) { Remove-Item -LiteralPath $dir -Force; Say 'Symphony is gone.' }
    else { Say "Symphony is gone. Still in $($dir): $((($left | ForEach-Object { $_.Name }) -join ', '))" }
    Say 'Did you put its extension into your browser? Take it off there: menu, Extensions, Symphony, Remove.'
}

if (-not $env:SYMPHONY_TEST) {
    try { Uninstall-Symphony $env:SYMPHONY_HOME; exit 0 }
    catch {
        $said = "$($_.Exception.Message)"
        if ($said.StartsWith('STOP ')) { Write-Host ('  ' + $said.Substring(5)) -ForegroundColor Yellow } else { Write-Host "  Something went wrong: $said" -ForegroundColor Red }
        exit 1
    }
}
