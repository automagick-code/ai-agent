' Double-click to start Symphony. No black window.
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
here = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = here
py = here & "\python3152\pythonw.exe"
If Not fso.FileExists(py) Then py = "pythonw"
sh.Run """" & py & """ start.py", 0, False
