; Instalador de JINSEN (Inno Setup 6). Se compila con build_windows.bat o: ISCC installer\jinsen.iss
#define AppName "JINSEN"
#define AppVersion "1.4.1"
#define AppExe "JINSEN.exe"

[Setup]
AppId={{B7A1C0E2-6F52-4D6A-9C1E-5A3E8B2D4F10}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=JINSEN
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist\installer
OutputBaseFilename=JINSEN_Setup_{#AppVersion}
SetupIconFile=..\assets\jinsen.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el Escritorio"; GroupDescription: "Accesos directos:"
Name: "autostart"; Description: "Iniciar JINSEN automáticamente con Windows"; GroupDescription: "Opciones:"; Flags: unchecked

[Files]
Source: "..\dist\JINSEN\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "..\dist\MANUAL_DE_USUARIO.html"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\{#AppName} - Manual de usuario"; Filename: "{app}\MANUAL_DE_USUARIO.html"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "JINSEN"; \
  ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "Iniciar JINSEN ahora (se abrirá el asistente de configuración)"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'JINSEN');
    if MsgBox('¿Desea eliminar también sus datos de JINSEN (memoria, historial y ajustes)?' + #13#10 +
              'Su clave de API permanece en el Administrador de credenciales de Windows (entrada "JINSEN").',
              mbConfirmation, MB_YESNO) = IDYES then
      DelTree(ExpandConstant('{userappdata}\JINSEN'), True, True, True);
  end;
end;
