' Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
Option Explicit
Dim shell, files, folder, launcher, command
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
folder = files.GetParentFolderName(WScript.ScriptFullName)
launcher = files.BuildPath(folder, "Iniciar Jarvis.cmd")
If Not files.FileExists(launcher) Then
  MsgBox "O iniciador do Jarvis nao foi encontrado nesta pasta.", 16, "Jarvis"
  WScript.Quit 1
End If
command = Chr(34) & shell.ExpandEnvironmentStrings("%ComSpec%") & Chr(34) & " /d /c " & Chr(34) & Chr(34) & launcher & Chr(34) & Chr(34)
Dim config, keys
config = shell.ExpandEnvironmentStrings("%OPENJARVIS_HOME%")
If config = "%OPENJARVIS_HOME%" Or config = "" Then config = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Jarvis\config")
keys = files.BuildPath(config, "cloud-keys.env")
If files.FileExists(keys) And files.FileExists(files.BuildPath(folder, ".venv\Scripts\python.exe")) And files.FileExists(files.BuildPath(folder, "src\ultron\server\static\index.html")) Then
  shell.Run command, 0, False
Else
  shell.Run command, 1, False
End If
