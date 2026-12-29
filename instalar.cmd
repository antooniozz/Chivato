@echo off
rem Doble clic para instalar. "instalar.cmd -Quitar" lo deshace.
rem El permiso para ejecutar el archivo de PowerShell vale solo para esta vez.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" %*
if not defined CHIVATO_SIN_PAUSA pause
