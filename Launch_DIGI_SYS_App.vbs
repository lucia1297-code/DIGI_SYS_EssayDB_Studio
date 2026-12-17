' DIGI_SYS EssayDB Studio launcher
' 1) start server if none  2) restart if an old-version server is running  3) open app window
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)

ps = "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command "
' exit 0 = current server running, 1 = no server, 2 = old server stopped
check = ps & """$d=(Get-Content -Raw '" & baseDir & "\VERSION' -ErrorAction SilentlyContinue); if($d){$d=$d.Trim()}; " & _
  "try { $v = Invoke-RestMethod -TimeoutSec 3 http://127.0.0.1:8765/api/version } catch { " & _
  "  try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8765); $c.Close() } catch { exit 1 }; " & _
  "  Get-NetTCPConnection -LocalPort 8765 -State Listen -EA SilentlyContinue | % { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }; Start-Sleep 1; exit 2 }; " & _
  "if ($v.running -eq $d) { exit 0 }; " & _
  "try { Invoke-RestMethod -Method Post -TimeoutSec 3 http://127.0.0.1:8765/api/shutdown | Out-Null } catch {}; Start-Sleep 2; " & _
  "Get-NetTCPConnection -LocalPort 8765 -State Listen -EA SilentlyContinue | % { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }; exit 2"""
state = shell.Run(check, 0, True)

If state <> 0 Then
  shell.Run "cmd /c cd /d """ & baseDir & """ && pythonw DIGI_SYS_Local_Server.py --no-browser --wait-port", 0, False
  WScript.Sleep 2000
End If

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
