Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)

' Check if port 8765 is already listening; if not, start DIGI_SYS_Local_Server.py hidden
psCheck = "powershell -NoProfile -WindowStyle Hidden -Command ""try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8765); $c.Close(); exit 0 } catch { exit 1 }"""
isRunning = shell.Run(psCheck, 0, True)

If isRunning <> 0 Then
  shell.Run "cmd /c cd /d """ & baseDir & """ && python DIGI_SYS_Local_Server.py", 0, False
  WScript.Sleep 1300
End If

' Launch Chrome or Edge in standalone App Mode (no address bar / tabs)
chrome1 = "C:\Program Files\Google\Chrome\Application\chrome.exe"
chrome2 = "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
edge1 = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
edge2 = "C:\Program Files\Microsoft\Edge\Application\msedge.exe"

appUrl = "http://127.0.0.1:8765"
If fso.FileExists(chrome1) Then
  shell.Run """" & chrome1 & """ --app=" & appUrl, 1, False
ElseIf fso.FileExists(chrome2) Then
  shell.Run """" & chrome2 & """ --app=" & appUrl, 1, False
ElseIf fso.FileExists(edge1) Then
  shell.Run """" & edge1 & """ --app=" & appUrl, 1, False
ElseIf fso.FileExists(edge2) Then
  shell.Run """" & edge2 & """ --app=" & appUrl, 1, False
Else
  shell.Run appUrl, 1, False
End If
