# Instala, usa y desinstala Chivato como lo haría una persona. Es para la máquina de pruebas de GitHub: cambia la configuración de Git y las tareas.
# Con -Anterior instala antes esa versión y luego la nueva encima, como quien actualiza.
param([string]$Anterior)
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'Solo en la máquina de pruebas.' }
$app = "$env:LOCALAPPDATA\Programs\Chivato"
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Chivato.lnk'
$env:CHIVATO_HOME = "$env:RUNNER_TEMP\memoria"

function Assert-That($ok, $what) { if (-not $ok) { throw "Falla: $what" }; "Bien: $what" }

function Install($file) { (Start-Process $file '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER' -Wait -PassThru).ExitCode -eq 0 }

if ($Anterior) {
    Assert-That (Install $Anterior) 'se instala la versión anterior'
    & "$app\python\python.exe" -I empaquetado\anterior.py dejar "$env:RUNNER_TEMP\casa"
    Assert-That ($LASTEXITCODE -eq 0) 'la versión anterior funciona y deja su memoria'
}
Assert-That (Install dist\Chivato-instalador.exe) 'se instala sin permisos de administrador'
$version = & "$app\python\python.exe" -I -c "import sys; sys.path.insert(0, r'$app'); import chivato; print(chivato.__version__)"
Assert-That ($version -eq (Get-Item dist\Chivato-instalador.exe).VersionInfo.ProductVersion.Trim()) 'la versión instalada es la nueva'
if ($Anterior) {
    & "$app\python\python.exe" -I empaquetado\anterior.py comprobar "$env:RUNNER_TEMP\casa"
    Assert-That ($LASTEXITCODE -eq 0) 'al actualizar se conservan los avisos, lo descartado y la protección'
}
Assert-That (Test-Path $menu) 'aparece en el menú Inicio'

& "$app\python\python.exe" -I empaquetado\comprobar.py
Assert-That ($LASTEXITCODE -eq 0) 'busca con su propio Python'

New-Item -ItemType Directory "$env:RUNNER_TEMP\repo" | Out-Null
Push-Location "$env:RUNNER_TEMP\repo"
$ErrorActionPreference = 'Continue'
git init -q; git config user.name Ana; git config user.email ana@example.com
('token = "gh' + 'p_aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW11ySowm"') | Out-File -Encoding ascii a.py
git add a.py; git commit -qm x
$stopped = $LASTEXITCODE -ne 0
git commit -qm x --no-verify
git init -q --bare "$env:RUNNER_TEMP\copia.git"; git remote add origin "$env:RUNNER_TEMP\copia.git"
git push -q origin HEAD:main
$kept = $LASTEXITCODE -ne 0
$ErrorActionPreference = 'Stop'
Pop-Location
Assert-That $stopped 'el freno para un guardado con una clave'
Assert-That $kept 'el freno para una subida con una clave'

Start-Process $menu
$window = $null
foreach ($i in 1..150) {
    Start-Sleep -Milliseconds 200
    $window = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$app*" -and $_.MainWindowTitle -eq 'Chivato' }
    if ($window) { break }
}
Assert-That $window 'se abre la ventana desde el menú Inicio'

# Actualizar desde la propia aplicación: el instalador espera a que se cierre la ventana y luego la vuelve a abrir.
if ($Anterior) {
    & "$app\python\python.exe" -I empaquetado\descargar.py $Anterior
    Assert-That ($LASTEXITCODE -eq 0) 'descarga de GitHub la versión publicada y rechaza una que no cuadra'
}
$setup = Start-Process dist\Chivato-instalador.exe '/VERYSILENT /NORESTART /CURRENTUSER /ABRIR=1' -PassThru
Start-Sleep 3
Assert-That (-not $setup.HasExited -and -not $window.HasExited) 'el instalador espera a que se cierre Chivato'
$old = $window.Id
$window | Stop-Process
$window = $null
foreach ($i in 1..300) {
    Start-Sleep -Milliseconds 200
    $window = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne $old -and $_.Path -like "$app*" -and $_.MainWindowTitle -eq 'Chivato' }
    if ($window) { break }
}
Assert-That $window 'al actualizar desde la aplicación se vuelve a abrir sola'
$window | Stop-Process
Start-Sleep 1

$p = Start-Process "$app\unins000.exe" '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
foreach ($i in 1..100) { if (Test-Path $app) { Start-Sleep -Milliseconds 200 } }
Assert-That (-not (Test-Path $app) -and -not (Test-Path $menu)) 'al desinstalar no queda nada'
Assert-That (-not (git config --global --get hook.chivato.command)) 'se quita el freno'
Assert-That (-not (Get-ScheduledTask 'Chivato semanal' -ErrorAction SilentlyContinue)) 'se quita la revisión semanal'
exit 0
