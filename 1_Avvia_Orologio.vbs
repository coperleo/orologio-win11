' Avvia esclusivamente l'Orologio Desktop tramite la .venv locale del workspace
' Nessuna finestra nera del terminale, nessuna dipendenza esterna.

Option Explicit

Dim fso, shell, strDir, strPythonW, strMainPy, strCmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

strDir = fso.GetParentFolderName(WScript.ScriptFullName)
strPythonW = fso.BuildPath(strDir, ".venv\Scripts\pythonw.exe")
strMainPy = fso.BuildPath(strDir, "main.py")

If Not fso.FileExists(strPythonW) Then
    MsgBox "Interprete pythonw.exe della .venv locale non trovato:" & vbCrLf & strPythonW, vbCritical, "Orologio Desktop"
    WScript.Quit 1
End If

If Not fso.FileExists(strMainPy) Then
    MsgBox "File main.py non trovato nella cartella del progetto:" & vbCrLf & strMainPy, vbCritical, "Orologio Desktop"
    WScript.Quit 1
End If

shell.CurrentDirectory = strDir
strCmd = """" & strPythonW & """ """ & strMainPy & """"
shell.Run strCmd, 0, False
