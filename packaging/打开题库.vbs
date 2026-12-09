' 题库刷题工具 启动器（无黑框）
' 1) 后台起服务  2) 等 /api/health 返回 200  3) 用 Edge 的 app 模式开窗口  4) 没有 Edge 就用默认浏览器
Option Explicit

Dim shell, fso, here, exePath, url, i, ok, edge
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

here = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = here & "\QuizTool.exe"
url = "http://127.0.0.1:8766/"

If Not fso.FileExists(exePath) Then
  MsgBox "没找到 QuizTool.exe，请把它和本文件放在同一个文件夹里。", 16, "题库刷题工具"
  WScript.Quit 1
End If

shell.CurrentDirectory = here
shell.Run """" & exePath & """", 0, False

ok = False
For i = 1 To 40
  WScript.Sleep 500
  If HealthOK(url & "api/health") Then
    ok = True
    Exit For
  End If
Next

If Not ok Then
  MsgBox "服务没起来（端口 8766 无响应）。" & vbCrLf & vbCrLf & _
         "先看 " & here & "\data\desktop.log 里的报错；" & vbCrLf & _
         "也可以手动浏览器打开 " & url, 48, "题库刷题工具"
  WScript.Quit 1
End If

edge = FindEdge()
If edge <> "" Then
  shell.Run """" & edge & """ --app=" & url & " --window-size=1400,900 --no-first-run --no-default-browser-check", 1, False
Else
  shell.Run url, 1, False
End If

Function HealthOK(u)
  Dim http
  HealthOK = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
  http.setTimeouts 400, 400, 800, 800
  http.open "GET", u, False
  http.send
  If Err.Number = 0 Then
    If http.status = 200 Then HealthOK = True
  End If
  Err.Clear
  On Error GoTo 0
End Function

Function FindEdge()
  Dim cands, c
  cands = Array( _
    shell.ExpandEnvironmentStrings("%ProgramFiles(x86)%") & "\Microsoft\Edge\Application\msedge.exe", _
    shell.ExpandEnvironmentStrings("%ProgramFiles%") & "\Microsoft\Edge\Application\msedge.exe", _
    shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Microsoft\Edge\Application\msedge.exe")
  FindEdge = ""
  For Each c In cands
    If fso.FileExists(c) Then
      FindEdge = c
      Exit Function
    End If
  Next
End Function
