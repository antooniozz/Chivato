# Instala Chivato para este usuario, sin permisos de administrador:
#   - un acceso directo en el menú Inicio
#   - el comando "chivato" en cualquier terminal
# Para quitarlo: .\instalar.cmd -Quitar
# -Clave y -Menu solo los usan las pruebas, para no tocar el PC de verdad.
param(
    [switch]$Quitar,
    [string]$Clave = 'Environment',
    [string]$Menu = [Environment]::GetFolderPath('Programs')
)
$ErrorActionPreference = 'Stop'
$env:NoDefaultCurrentDirectoryInExePath = '1'  # que nada se ejecute desde la carpeta actual por error
$bin = Join-Path $PSScriptRoot 'bin'
$acceso = Join-Path $Menu 'Chivato.lnk'

# --- Python ---
if (-not $Quitar) {
    $python = Get-Command pythonw -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $python) {
        'Falta Python 3.12 o superior. Descárgalo de https://www.python.org/downloads/, marca "Add python.exe to PATH" al instalarlo y repite esto.'
        exit 1
    }
    & (Join-Path (Split-Path $python.Source) 'python.exe') -I -c 'import sys; sys.exit(sys.version_info < (3, 12))'
    if ($LASTEXITCODE) {
        'Tu Python es antiguo: hace falta la versión 3.12 o superior. Descárgala de https://www.python.org/downloads/ y repite esto.'
        exit 1
    }
}

# --- El comando: la carpeta "bin" en el PATH del usuario ---
$reg = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($Clave)
# Sin expandir, para conservar entradas como %USERPROFILE%\...
$actual = [string]$reg.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
$rutas = @($actual -split ';' | Where-Object { $_ -and $_ -ne $bin })
if (-not $Quitar) { $rutas += $bin }
$reg.SetValue('Path', ($rutas -join ';'), 'ExpandString')
$reg.Close()

# --- El acceso directo ---
if ($Quitar) {
    Remove-Item -LiteralPath $acceso -ErrorAction SilentlyContinue
} else {
    $enlace = (New-Object -ComObject WScript.Shell).CreateShortcut($acceso)
    $enlace.TargetPath = $python.Source
    $enlace.Arguments = '-I "' + (Join-Path $bin 'chivato.pyw') + '"'
    $enlace.WorkingDirectory = $PSScriptRoot
    $enlace.IconLocation = Join-Path $PSScriptRoot 'chivato\img\chivato.ico'
    $enlace.Description = 'Busca contraseñas y claves olvidadas en tu PC'
    $enlace.Save()
}

if ($Clave -eq 'Environment') {
    [Environment]::SetEnvironmentVariable('CHIVATO_AVISO', $null, 'User')  # avisa a Windows del cambio
    $env:Path = (@($env:Path -split ';' | Where-Object { $_ -and $_ -ne $bin }) + $(if (-not $Quitar) { $bin })) -join ';'
    if ($Quitar) {
        # También la protección automática, si estaba activada.
        $ErrorActionPreference = 'Continue'
        cmd /c 'schtasks /delete /tn "Chivato semanal" /f >nul 2>&1'
        cmd /c 'git config --global --remove-section hook.chivato >nul 2>&1'
    }
}

if ($Quitar) {
    'Chivato está quitado. Ya puedes borrar esta carpeta y, si no quieres conservar su memoria, también %USERPROFILE%\.chivato'
} else {
    'Listo. Abre Chivato desde el menú Inicio, o escribe chivato en una terminal nueva. No borres ni muevas esta carpeta: está aquí dentro.'
}
exit 0
