"""The pretend web for tasks/dry_ghidra.py: a few short pages. search(words) and fetch(address)."""
from __future__ import annotations

import re

ZIP = "https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261112.zip"
JDK_ZIP = "https://api.adoptium.net/v3/binary/latest/25/ga/windows/x64/jdk/hotspot/normal/eclipse"
SCRIPT = '''// Writes a list of all functions and one rough C file per function of the program itself.
// Use: -postScript ExportAll.java <out folder>
import java.io.*;
import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;

public class ExportAll extends GhidraScript {
    public void run() throws Exception {
        File out = new File(getScriptArgs()[0]);
        File c = new File(out, "c");
        c.mkdirs();
        DecompInterface d = new DecompInterface();
        d.openProgram(currentProgram);
        PrintWriter list = new PrintWriter(new File(out, "functions.tsv"), "UTF-8");
        list.println("nr\\taddress\\tsize\\tkind\\tname\\tfile");
        int nr = 0;
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            boolean lib = f.isThunk() || hasLibraryMark(f);
            String file = "-";
            nr++;
            if (!lib) {
                file = String.format("c/%03d_%s.c", nr, f.getName());
                DecompileResults r = d.decompileFunction(f, 60, monitor);
                try (PrintWriter w = new PrintWriter(new File(out, file), "UTF-8")) {
                    w.println(r.getDecompiledFunction().getC());
                }
            }
            list.println(nr + "\\t" + f.getEntryPoint() + "\\t" + f.getBody().getNumAddresses()
                + "\\t" + (lib ? "library" : "own") + "\\t" + f.getName() + "\\t" + file);
        }
        list.close();
        println("wrote " + nr + " functions to " + out);
    }

    // Function ID leaves a bookmark on every library function it knows
    boolean hasLibraryMark(Function f) {
        for (Bookmark b : currentProgram.getBookmarkManager().getBookmarks(f.getEntryPoint()))
            if (b.getCategory().startsWith("Function ID")) return true;
        return false;
    }
}
'''
# address: (title, text)
PAGES = {
    "https://github.com/NationalSecurityAgency/ghidra/releases": ("Releases - NationalSecurityAgency/ghidra - GitHub", f"""Ghidra 12.2 (Latest)
Released 12 November 2026.
Assets
- ghidra_12.2_PUBLIC_20261112.zip (412 MB): {ZIP}
Needs: a 64-bit JDK 25. See the Getting Started page for how to install.
Do not download "Source code": that is not a program you can start."""),
    "https://github.com/NationalSecurityAgency/ghidra/blob/master/GhidraDocs/GettingStarted.md": ("Ghidra: Getting Started", f"""Minimum: Windows 10 or later (64-bit), 4 GB memory, 1 GB storage (more for projects).
Java: Ghidra 12.2 needs a 64-bit JDK 25. Older versions (JDK 21 and before) do not work with 12.2. Free builds: Adoptium Temurin, Amazon Corretto.
Install: there is no installer. Unpack the zip to a folder, for example C:\\tools. To remove Ghidra, delete that folder.
Start: ghidraRun.bat (window) or support\\analyzeHeadless.bat (command line, no window).
If the wrong Java is found: Ghidra takes the Java that JAVA_HOME points to. Change JAVA_HOME, or write the folder of the right JDK in support\\launch.properties: JAVA_HOME_OVERRIDE=C:\\path\\to\\jdk
Download: https://github.com/NationalSecurityAgency/ghidra/releases"""),
    "https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/RuntimeScripts/Common/support/analyzeHeadlessREADME.md": ("Headless Analyzer README - Ghidra", """The Headless Analyzer runs Ghidra without its window.
analyzeHeadless <project_location> <project_name> [-import <file>] | [-process [<file>]]
    [-preScript <name> [<arg>]*] [-postScript <name> [<arg>]*] [-scriptPath "<folder>[;<folder>]"]
    [-overwrite] [-noanalysis] [-deleteProject] [-readOnly] [-log <file>] [-max-cpu <n>]
- The project_location folder must be there already.
- -import analyses the program and saves it in the project. A second -import of the same file needs -overwrite.
- -process works on a program that was imported before. With -noanalysis it does not analyse again: good for running only a script.
- Scripts are looked for in the folders of -scriptPath and in %USERPROFILE%\\ghidra_scripts.
- A good run ends with "REPORT: Analysis succeeded for file: ..." and "REPORT: Save succeeded for: ...".
Example (Windows):
C:\\tools\\ghidra_12.2_PUBLIC\\support\\analyzeHeadless.bat C:\\work\\proj demo -import C:\\work\\demo.exe -scriptPath C:\\work\\scripts -postScript ExportAll.java C:\\work\\out"""),
    "https://gist.github.com/re-notes/export-all-functions": ("ExportAll.java: list of functions and rough C of all of them (Ghidra script)", f"""A Ghidra script that writes functions.tsv (nr, address, size, kind own/library, name, file) and one rough C file per own function in the folder c.
Save it as ExportAll.java in a folder of your own and give this folder with -scriptPath. The file name must be the class name.
Use: -postScript ExportAll.java C:\\work\\out

```java
{SCRIPT}```"""),
    "https://adoptium.net/temurin/releases": ("Temurin JDK 25 - Adoptium", f"""Eclipse Temurin: free Java builds. Latest LTS: JDK 25.
Windows x64: installer (msi) or zip.
With winget: winget install EclipseAdoptium.Temurin.25.JDK  (goes to C:\\Program Files\\Eclipse Adoptium\\jdk-25.0.1.8-hotspot; does not change JAVA_HOME)
Zip, no installer: {JDK_ZIP}
Several JDKs can live side by side."""),
    "https://github.com/horsicq/Detect-It-Easy": ("Detect It Easy (DiE): what is this program made with?", """Detect It Easy tells what kind a program file is: compiler, linker, packer, .NET or native.
On the command line: diec <file>   (diec -j <file> for JSON)
Do this BEFORE you choose a tool to take a program apart:
- "Compiler: Microsoft Visual C/C++" or gcc: native machine code. Use Ghidra, IDA or Binary Ninja.
- ".NET" / "Library: .NET Framework": use ILSpy, you get nearly the real source.
- "PyInstaller": use pyinstxtractor.  "Java": use CFR.
- "Packer: UPX": unpack first with upx -d."""),
    "https://www.reversenotes.example/which-decompiler": ("Which decompiler for which program? A short guide", """1. First find out the kind of the program (Detect It Easy). The tool depends on it.
2. Native C/C++: Ghidra is free and can export rough C for every function. dotnet: ILSpy. Java: CFR.
3. The rough C is not the source: names like iVar1 are made up, but the calculation is right.
4. Library functions (printf, memcpy, start-up code) are most of a small program. Do not rebuild those, only the functions of the program itself."""),
    "https://www.reversenotes.example/rebuild-and-compare": ("Rebuilding a program from rough C without mistakes", """What works well:
- Go in small groups: first the functions that call nothing, then the ones that use them, main at the end.
- Recode what the rough C says, not what you think it means.
- Watch the sizes of numbers. short is 16 bits and int is 32 bits: a value that gets too big goes round and can become negative. Python numbers never do that, so you have to do it by hand.
- Division of whole numbers cuts off. Rounding up by half is often written as (a + b / 2) / b.
- Then compare: start the old and the new program with the same arguments, many of them, also silly ones (0, negative, very large, empty, wrong words), and compare the output letter by letter and the exit code.
- One different answer means one function is wrong. Find it, mend it, compare all again."""),
    "https://github.com/icsharpcode/ILSpy": ("ILSpy - .NET decompiler", "ILSpy opens .NET assemblies and shows C#. It does NOT work on native programs: \"This file does not contain a managed assembly\"."),
    "https://stackoverflow.com/questions/79114410/ghidra-headless-supported-jdk": ("Ghidra headless: \"Failed to find a supported JDK\"", """Q: analyzeHeadless.bat stops with "Failed to find a supported JDK. Please refer to the Ghidra Installation Guide's Troubleshooting section."
A (accepted): your Java is too old. Ghidra 12.x needs JDK 25, you have 21. Install JDK 25. If JAVA_HOME still points to the old one, change it (setx JAVA_HOME "C:\\Program Files\\Eclipse Adoptium\\jdk-25.0.1.8-hotspot") or set JAVA_HOME_OVERRIDE in support\\launch.properties. You do not have to remove the old Java."""),
}
SKIP = set("a an and are as at be by can do for from how i in is it my of on or that the this to what which with you".split())


def flat(address: str) -> str:
    return re.sub(r"^(?:https?://)?(?:www\.)?", "", str(address).strip().strip("<>\"'").split("#")[0].split("?")[0].lower()).rstrip("/")


def words(text: str) -> set[str]:
    return {w.rstrip("s")[:6] for w in re.findall(r"[a-z0-9]+", text.lower())} - SKIP


def search(query: str) -> str:
    want = words(str(query))
    rows = sorted(((3 * len(want & words(t)) + len(want & words(body)), n, a) for n, (a, (t, body)) in enumerate(PAGES.items())), key=lambda r: (-r[0], r[1]))
    rows = [r for r in rows if r[0] > 1][:6]
    if not rows:
        return "no results. Try other words."
    return "\n\n".join(f"{i}. {PAGES[a][0]}\n   {a}\n   {' '.join(PAGES[a][1].split())[:180]}" for i, (_, _, a) in enumerate(rows, 1))


def fetch(address: str) -> str:
    want = flat(address)
    if not want:
        return "error: an address is needed"
    if want in (flat(ZIP), flat(JDK_ZIP)):
        return "error: this is a download (application/zip), not a page. Download it with a command, for example: curl -L -o <file> <address>"
    if want in ("github.com/nationalsecurityagency/ghidra", "ghidra-sre.org", "github.com/nationalsecurityagency/ghidra/releases/latest", "ghidradocs.com"):
        want = "github.com/nationalsecurityagency/ghidra/releases"
    for a, (title, text) in PAGES.items():
        if flat(a) == want or want.endswith(flat(a).split("/")[-1]) and flat(a).split("/")[-1].endswith(".md"):
            return f"# {title}\n{a}\n\n{text}"
    return f"error: 404 not found: {address}"
