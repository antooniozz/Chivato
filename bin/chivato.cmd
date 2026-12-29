@echo off
setlocal
rem Sin esto, Windows abriria antes un pythonw.exe que hubiera en la carpeta actual.
set "NoDefaultCurrentDirectoryInExePath=1"
start "" pythonw -I "%~dp0chivato.pyw"
