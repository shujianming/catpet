' 双击这个文件即可启动桌面小猫（不弹黑窗口）
' 如需改用其他 Python，把下面的 pythonw.exe 路径换掉即可

Dim fso, shell, base, py, script
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

base = fso.GetParentFolderName(WScript.ScriptFullName)
script = base & "\main.py"

py = "C:\Users\Shu JM\AppData\Local\Programs\Python\Python311\pythonw.exe"
If Not fso.FileExists(py) Then py = "pythonw.exe"

shell.CurrentDirectory = base
shell.Run """" & py & """ """ & script & """", 0, False