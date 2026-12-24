"""This PC as a place to look in (a source for core/loops/find.py, like the web and files). Every look is one ready command that only reads; the model picks which ones, never writes one.
The proof of a fact is a line of what the command said."""
from __future__ import annotations

import os
import re

from ..loops.files import Files

WINDOWS = os.name == "nt"
_T = " | Format-Table -AutoSize | Out-String -Width 220"
# The size of a folder, file by file with .NET: 5 to 10 times faster than Get-ChildItem -Recurse (12-23: "my disks are filling up" waited 160 s). Links are not followed, and after the given second it stops and says so.
_SIZE = ("$w=[Diagnostics.Stopwatch]::StartNew(); function Size($path,$until) { $sum=0L; $q=New-Object 'System.Collections.Generic.Stack[System.IO.DirectoryInfo]'; $q.Push([IO.DirectoryInfo]$path); "
         "while ($q.Count -and $w.Elapsed.TotalSeconds -lt $until) { $d=$q.Pop(); try { foreach ($i in $d.EnumerateFileSystemInfos()) { if ($i.Attributes -band 1024) { continue }; if ($i -is [IO.DirectoryInfo]) { $q.Push($i) } else { $sum+=$i.Length } } } catch { } }; "
         "'{0:N2} GB{1}' -f ($sum/1GB),$(if ($q.Count) { ' or more (not counted to the end)' }) }; ")
# name: (what it shows, words that call for it, PowerShell, the same on Linux: only so the tests run there)
LOOKS = {
    "disks": ("How full the disks are, their kind and health", "disk drive space full free storage ssd hdd gb c: d:", "Get-Volume | Where-Object DriveLetter | Select-Object DriveLetter,FileSystemLabel,FileSystem,@{n='FreeGB';e={[math]::Round($_.SizeRemaining/1GB,1)}},@{n='SizeGB';e={[math]::Round($_.Size/1GB,1)}}" + _T + "; Get-PhysicalDisk | Select-Object FriendlyName,MediaType,HealthStatus" + _T, "df -h"),
    "big folders": ("Which folders in the user's own folder take the most space", "big folder size space takes most", _SIZE + "$n=0; $all=@(Get-ChildItem $HOME -Directory -Force -ErrorAction SilentlyContinue | Where-Object { -not ($_.Attributes -band 1024) }); $all | ForEach-Object { $n++; [pscustomobject]@{Folder=$_.FullName;Size=(Size $_.FullName ([math]::Max($w.Elapsed.TotalSeconds+3, 35*$n/$all.Count+8)))} } | "
                    "Sort-Object { [double](($_.Size -split ' GB')[0]) } -Descending | Select-Object -First 25" + _T, "du -sh /etc /tmp"),
    "memory": ("How much memory is used, and by which programs", "memory ram slow used programs lag", "$o=Get-CimInstance Win32_OperatingSystem; 'Memory: {0:N1} GB of {1:N1} GB free' -f ($o.FreePhysicalMemory/1MB),($o.TotalVisibleMemorySize/1MB); Get-Process | Group-Object ProcessName | ForEach-Object { [pscustomobject]@{Program=$_.Name;Count=$_.Count;MB=[math]::Round(($_.Group | Measure-Object WorkingSet64 -Sum).Sum/1MB)} } | Sort-Object MB -Descending | Select-Object -First 20" + _T, "free -m"),
    "processor": ("Which programs keep the processor busy right now", "cpu processor busy slow hot fan load", "Get-CimInstance Win32_Processor | Select-Object Name,LoadPercentage,NumberOfCores" + _T + "; Get-CimInstance Win32_PerfFormattedData_PerfProc_Process | Where-Object { $_.Name -notin '_Total','Idle' } | Sort-Object PercentProcessorTime -Descending | Select-Object -First 15 Name,PercentProcessorTime,IDProcess" + _T, "ps aux --sort=-%cpu | head -12"),
    "hardware": ("Processor, memory sticks, main board, graphics card, screen", "hardware graphics card gpu vram cpu ram board model screen monitor", "Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,@{n='RAM_GB';e={[math]::Round($_.TotalPhysicalMemory/1GB)}} | Format-List; Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores | Format-List; Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product | Format-List; Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,DriverDate,CurrentHorizontalResolution,CurrentVerticalResolution | Format-List; Get-CimInstance Win32_PhysicalMemory | Select-Object DeviceLocator,Speed,Manufacturer,@{n='GB';e={$_.Capacity/1GB}}" + _T + "; if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv }", "uname -a; nproc"),
    "windows": ("Windows version, when it was started, last updates", "windows version update started uptime restart build", "Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,InstallDate,LastBootUpTime | Format-List; Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 8 HotFixID,Description,InstalledOn" + _T, "uname -r; uptime"),
    "programs": ("Which programs are installed", "installed program app software version uninstall", "Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* -ErrorAction SilentlyContinue | Where-Object DisplayName | Sort-Object DisplayName -Unique | Select-Object DisplayName,DisplayVersion,InstallDate" + _T, "ls /usr/bin | head -50"),
    "startup": ("What starts together with Windows", "startup autostart start boot slow login", "Get-CimInstance Win32_StartupCommand | Select-Object Name,Command,Location" + _T, "ls /etc/init.d"),
    "network use": ("Which programs are connected to the internet now", "internet network connection traffic using bandwidth", "Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | Where-Object { $_.RemoteAddress -notmatch '^(127|::1)' } | Group-Object OwningProcess | ForEach-Object { [pscustomobject]@{Program=(Get-Process -Id $_.Name -ErrorAction SilentlyContinue).ProcessName;Connections=$_.Count;To=(($_.Group.RemoteAddress | Select-Object -Unique -First 4) -join ', ')} } | Sort-Object Connections -Descending" + _T, "cat /proc/net/dev"),
    "network": ("Network adapters, addresses, wifi, whether the internet answers", "wifi lan network adapter ip address internet offline router dns", "Get-NetIPConfiguration | Format-List InterfaceAlias,IPv4Address,IPv4DefaultGateway,DNSServer; Get-NetAdapter | Select-Object Name,Status,LinkSpeed,MediaType" + _T + "; Get-NetConnectionProfile | Select-Object Name,InterfaceAlias,IPv4Connectivity | Format-List; Test-Connection 1.1.1.1 -Count 2 | Select-Object Address,Latency,ResponseTime,Status" + _T, "cat /etc/hosts"),
    "ports": ("Which programs wait on which ports", "port listen taken in use server localhost", "Get-NetTCPConnection -State Listen | ForEach-Object { [pscustomobject]@{Port=$_.LocalPort;Address=$_.LocalAddress;Program=(Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName;Id=$_.OwningProcess} } | Sort-Object Port -Unique" + _T, "cat /proc/net/tcp"),
    "errors": ("The last errors Windows wrote down", "error crash crashes blue screen fails event log closes", "Get-WinEvent -FilterHashtable @{LogName='System','Application';Level=1,2;StartTime=(Get-Date).AddDays(-7)} -MaxEvents 40 -ErrorAction SilentlyContinue | ForEach-Object { '{0:yyyy-MM-dd HH:mm} {1}: {2}' -f $_.TimeCreated,$_.ProviderName,(($_.Message -split \"`n\")[0]) }", "dmesg 2>/dev/null | tail -5; echo end"),
    "devices": ("Devices with a problem, printers, sound devices, cameras", "printer scanner sound audio speaker microphone camera usb bluetooth driver device offline", "Get-PnpDevice -PresentOnly | Where-Object Status -ne 'OK' | Select-Object Status,Class,FriendlyName" + _T + "; Get-Printer -ErrorAction SilentlyContinue | Select-Object Name,PrinterStatus,WorkOffline,PortName" + _T + "; Get-PnpDevice -PresentOnly -Class AudioEndpoint,Camera,Bluetooth -ErrorAction SilentlyContinue | Select-Object Status,Class,FriendlyName" + _T, "ls /dev | head"),
    "services": ("Windows services that should run and do not, and the ones that run", "service running stopped background", "Get-CimInstance Win32_Service | Where-Object { $_.StartMode -eq 'Auto' -and $_.State -ne 'Running' } | Select-Object Name,DisplayName,State" + _T + "; Get-Service | Where-Object Status -eq 'Running' | Select-Object Name,DisplayName" + _T, "ls /etc/systemd"),
    "protection": ("Virus protection and firewall", "virus antivirus defender firewall security malware", "Get-MpComputerStatus -ErrorAction SilentlyContinue | Select-Object AntivirusEnabled,RealTimeProtectionEnabled,AntivirusSignatureLastUpdated,QuickScanEndTime | Format-List; Get-MpThreat -ErrorAction SilentlyContinue | Select-Object ThreatName,IsActive" + _T + "; Get-NetFirewallProfile | Select-Object Name,Enabled" + _T, "echo none"),
    "settings": ("Power plan, language, time zone, dark mode, default browser", "setting power sleep language time zone dark default browser", "powercfg /getactivescheme; Get-TimeZone | Select-Object Id; Get-Culture | Select-Object Name,DisplayName" + _T + "; Get-ItemProperty HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize | Select-Object AppsUseLightTheme,SystemUsesLightTheme | Format-List; (Get-ItemProperty HKCU:\\Software\\Microsoft\\Windows\\Shell\\Associations\\UrlAssociations\\https\\UserChoice).ProgId", "locale"),
    "temporary files": ("How much the temporary files, the recycle bin and the downloads take", "temp temporary clean recycle bin downloads junk space", _SIZE + "foreach ($p in $env:TEMP,\"$env:WINDIR\\Temp\",\"$HOME\\Downloads\") { $p + ': ' + (Size $p ($w.Elapsed.TotalSeconds+12)) }; 'Recycle bin: {0:N2} GB' -f (((New-Object -ComObject Shell.Application).Namespace(10).Items() | Measure-Object Size -Sum).Sum/1GB)", "du -sh /tmp"),
}


class ThisPC(Files):
    NAME, AT_ONCE, MORE_ROUNDS = "pc", True, 1
    HOW = "Single plain words for what to look at on this computer (memory, disk, printer, error)."
    FOUND, ONE = "What can be looked at on this computer:", "What this computer says about"
    BEST = "Take what would really show the answer."
    WORDS = {**Files.WORDS, "title": "Look at this PC", "about": "Looks at the state of this PC with ready commands that only read. Changes nothing.", "ready": "May the app run commands that only look?", "search": "Which looks fit the words?",
             "pick": "What should be looked at?", "open": "Runs the look", "extract": "What does it say that helps? The app throws out what has no such line"}
    USES = {**Files.USES, "ready": "The permission check of the Tools page", "search": "Plain code: the list of ready looks", "open": "Tool: run a command, a ready one that only reads"}

    def __init__(self, box) -> None:
        super().__init__(None)
        self.box = box

    def _call(self, name: str) -> tuple[dict, dict]:
        return self.box.card("run_command"), {"command": LOOKS[name][2 if WINDOWS else 3]}

    def ready(self) -> str:
        try:
            asks = self.box.gate(*self._call("disks"))
        except ValueError as exc:
            return f"looking at this PC is not allowed: {exc}"
        return "the settings want your yes for every command (Tools page), so the app can not look at this PC by itself" if asks else ""

    def about(self) -> str:
        return f"{len(LOOKS)} ready looks"

    def overview(self) -> list[str]:
        return ["What can be looked at on this computer: " + "; ".join(f"{n} ({v[0]})" for n, v in LOOKS.items()), ""]

    def _row(self, name: str) -> dict:
        return {"at": name, "title": name, "text": LOOKS[name][0]}

    def search(self, words) -> list[dict]:
        want = {w for t in ([words] if isinstance(words, str) else words) for w in re.findall(r"[a-z]{3,}", t.lower())}
        score = {n: sum(1 for w in want if any(w.startswith(x) or x.startswith(w) for x in re.findall(r"[a-z]{3,}", f"{n} {v[1]}"))) for n, v in LOOKS.items()}
        return [self._row(n) for n in sorted(LOOKS, key=lambda n: -score[n]) if score[n]][:8] or self.others()

    def others(self) -> list[dict]:
        return [self._row(n) for n in LOOKS]

    def open(self, at: str, about: str, most: int = 3) -> dict:
        if at not in LOOKS:
            raise ValueError("there is no such look")
        got = self.box.call(*self._call(at), quiet=120)
        text = re.sub(r"\n\[Files in [^\n]*\]$", "", got.text)
        lines = [l.rstrip()[:300] for l in text.splitlines() if l.strip()]
        if got.state not in ("ok", "news") or not lines:
            raise ValueError(f"it did not answer: {got.text[:150]}")
        parts, now = [], ""
        for i, l in enumerate(lines, 1):
            if len(now) > 7000:
                parts.append(now)
                now = ""
            now += f"{i}| {l}\n"
        return {"title": f"{at} ({LOOKS[at][0]})", "parts": [*parts, now][:most]}

    def place(self, f: dict) -> str:
        return f"this PC, {f['at']}"
