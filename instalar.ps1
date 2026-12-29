# Hace que el comando "chivato" funcione desde cualquier PowerShell de este usuario.
# Para quitarlo: .\instalar.ps1 -Quitar
param([switch]$Quitar, [string]$Clave = 'Environment')
$ErrorActionPreference = 'Stop'
$bin = Join-Path $PSScriptRoot 'bin'
if (-not $Quitar -and -not (Get-Command pythonw -ErrorAction SilentlyContinue)) { throw 'Falta Python 3.12 o superior.' }
if (-not $Quitar) {
    python -c 'import sys; sys.exit(sys.version_info < (3, 12))'
    if ($LASTEXITCODE) { throw 'Tu Python es antiguo: hace falta la versión 3.12 o superior.' }
}

$reg = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($Clave)
# Sin expandir, para conservar entradas como %USERPROFILE%\...
$actual = [string]$reg.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
$rutas = @($actual -split ';' | Where-Object { $_ -and $_ -ne $bin })
if (-not $Quitar) { $rutas += $bin }
$reg.SetValue('Path', ($rutas -join ';'), 'ExpandString')
$reg.Close()

if ($Clave -eq 'Environment') {
    [Environment]::SetEnvironmentVariable('CHIVATO_AVISO', $null, 'User')  # avisa a Windows del cambio
    $env:Path = (@($env:Path -split ';' | Where-Object { $_ -and $_ -ne $bin }) + $(if (-not $Quitar) { $bin })) -join ';'
}
if ($Quitar -and $Clave -eq 'Environment') {
    # También la protección automática, si estaba activada.
    $ErrorActionPreference = 'Continue'
    cmd /c 'schtasks /delete /tn "Chivato semanal" /f >nul 2>&1'
    cmd /c 'git config --global --remove-section hook.chivato >nul 2>&1'
}
if ($Quitar) { 'Comando quitado.' } else { 'Listo. Escribe: chivato' }