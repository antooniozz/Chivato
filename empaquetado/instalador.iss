; El instalador de Windows. Se crea con Inno Setup después de `preparar.py`:
;   iscc /DVersion=0.1.0 empaquetado\instalador.iss
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{8F1B6C52-3A0E-4B7D-9C41-6D2E57A0C1F3}
AppName=Chivato
AppVersion={#Version}
AppPublisher=Antonio Hernández
AppPublisherURL=https://github.com/antooniozz/Chivato
; Solo para este usuario: no pide permisos de administrador.
PrivilegesRequired=lowest
DefaultDirName={autopf}\Chivato
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\LICENSE
SetupIconFile=..\chivato\img\chivato.ico
UninstallDisplayIcon={app}\chivato\img\chivato.ico
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir=..\dist
OutputBaseFilename=Chivato-instalador

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; Al actualizar no se mezclan archivos de dos versiones.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\chivato"
Type: filesandordirs; Name: "{app}\bin"

[Files]
Source: "..\dist\Chivato\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Chivato"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I ""{app}\bin\chivato.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\chivato\img\chivato.ico"; AppUserModelID: "Chivato"
Name: "{autodesktop}\Chivato"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I ""{app}\bin\chivato.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\chivato\img\chivato.ico"; AppUserModelID: "Chivato"; Tasks: escritorio

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-I ""{app}\bin\chivato.pyw"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,Chivato}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; La revisión semanal y el freno en Git apuntan a esta carpeta: se quitan antes de borrarla.
Filename: "{app}\python\pythonw.exe"; Parameters: "-I ""{app}\bin\quitar.py"""; Flags: runhidden waituntilterminated; RunOnceId: "Proteccion"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\chivato"
Type: filesandordirs; Name: "{app}\bin"
