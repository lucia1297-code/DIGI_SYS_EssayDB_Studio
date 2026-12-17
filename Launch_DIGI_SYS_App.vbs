' DIGI_SYS EssayDB Studio launcher
' 1) start server if none  2) restart if an old-version server is running  3) open app window
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)

ps = "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command "
' exit 0 = current server running, 1 = no server, 2 = old server stopped
check = ps & """$d=(Get-Content -Raw '" & baseDir & "\VERSION' -ErrorAction SilentlyContinue); if($d){$d=$d.Trim()}; " & _
  "try { $v = Invoke-RestMethod -TimeoutSec 10 http://127.0.0.1:8765/api/version } catch { try { $v = Invoke-RestMethod -TimeoutSec 10 http://127.0.0.1:8765/api/version } catch { " & _
  "  try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8765); $c.Close() } catch { exit 1 }; " & _
  "  Get-NetTCPConnection -LocalPort 8765 -State Listen -EA SilentlyContinue | % { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }; Start-Sleep 1; exit 2 } }; " & _
  "if ($v.running -eq $d) { exit 0 }; " & _
  "try { Invoke-RestMethod -Method Post -TimeoutSec 3 http://127.0.0.1:8765/api/shutdown | Out-Null } catch {}; Start-Sleep 2; " & _
  "Get-NetTCPConnection -LocalPort 8765 -State Listen -EA SilentlyContinue | % { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }; exit 2"""
state = shell.Run(check, 0, True)

If state <> 0 Then
  shell.Run "cmd /c cd /d """ & baseDir & """ && pythonw DIGI_SYS_Local_Server.py --no-browser --wait-port", 0, False
  ' wait until the server answers (max ~20 s) so the window never opens on an error page
  For i = 1 To 20
    WScript.Sleep 1000
    If shell.Run(ps & """try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 8765); $c.Close(); exit 0 } catch { exit 1 }""", 0, True) = 0 Then Exit For
  Next
End If

' Already open? Bring that window to front instead of opening a second one.
If shell.AppActivate("DIGI_SYS EssayDB Studio") Then WScript.Quit
' Window still loading (no title yet)? Chrome holds this lockfile while the app profile is open.
lockPath = baseDir & "\_chrome_profile\lockfile"
If fso.FileExists(lockPath) Then
  On Error Resume Next
  fso.DeleteFile lockPath, True
  stillOpen = (Err.Number <> 0)
  On Error GoTo 0
  If stillOpen Then
    WScript.Sleep 3000
    shell.AppActivate "DIGI_SYS EssayDB Studio"
    WScript.Quit
  End If
End If

chrome1 = "C:\Program Files\Google\Chrome\Application\chrome.exe"
chrome2 = "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
edge1 = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
edge2 = "C:\Program Files\Microsoft\Edge\Application\msedge.exe"

appUrl = "http://127.0.0.1:8765"
' Own browser profile: separate taskbar icon/group from other Chrome apps (e.g. Agent Relay)
appArgs = " --app=" & appUrl & " --user-data-dir=""" & baseDir & "\_chrome_profile"" --window-size=1440,900 --no-first-run --no-default-browser-check"
If fso.FileExists(chrome1) Then
  shell.Run """" & chrome1 & """" & appArgs, 1, False
ElseIf fso.FileExists(chrome2) Then
  shell.Run """" & chrome2 & """" & appArgs, 1, False
ElseIf fso.FileExists(edge1) Then
  shell.Run """" & edge1 & """" & appArgs, 1, False
ElseIf fso.FileExists(edge2) Then
  shell.Run """" & edge2 & """" & appArgs, 1, False
Else
  shell.Run appUrl, 1, False
End If
