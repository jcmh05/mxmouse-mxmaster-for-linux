
[Setup]
AppId={{9B0B5C1E-6C2B-4E0B-9B53-3C1F5E1B7A44}
AppName=MXMouse
AppVersion={#Version}
AppVerName=MXMouse {#Version}
AppPublisher=MXMouse
AppPublisherURL=https://github.com/jcmh05/mxmouse-mxmaster-for-linux
DefaultDirName={autopf}\MXMouse
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
UsedUserAreasWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=MXMouse-Setup-{#Version}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\mxmouse.exe
WizardStyle=modern dynamic
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"

[CustomMessages]
en.Autostart=Start with Windows (needed for the mouse buttons to work)
es.Autostart=Iniciar con Windows (necesario para que funcionen los botones del ratón)
fr.Autostart=Lancer au démarrage de Windows (nécessaire au fonctionnement des boutons)
de.Autostart=Mit Windows starten (nötig, damit die Maustasten funktionieren)
it.Autostart=Avvia con Windows (necessario per far funzionare i pulsanti)
pt.Autostart=Iniciar com o Windows (necessário para os botões do rato funcionarem)

[Tasks]
Name: "autostart"; Description: "{cm:Autostart}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "..\dist\mxmouse-app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion; BeforeInstall: MoveAsideIfInUse

[InstallDelete]
Type: files; Name: "{app}\_internal\*.in-use"

[UninstallDelete]
Type: files; Name: "{app}\_internal\*.in-use"

[Icons]
Name: "{autoprograms}\MXMouse"; Filename: "{app}\mxmouse.exe"; AppUserModelID: "MXMouse.MXMouse"
Name: "{autodesktop}\MXMouse"; Filename: "{app}\mxmouse.exe"; AppUserModelID: "MXMouse.MXMouse"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MXMouse"; ValueData: """{app}\mxmouse.exe"" --hidden"; Tasks: autostart

[Run]
Filename: "{app}\mxmouse.exe"; Description: "{cm:LaunchProgram,MXMouse}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
procedure QuitRunningApp;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\mxmouse.exe')) then
    Exec(ExpandConstant('{app}\mxmouse.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;
procedure MoveAsideIfInUse;
var
  Name: String;
begin
  Name := ExpandConstant(CurrentFileName);
  if FileExists(Name) and not DeleteFile(Name) then
    RenameFile(Name, Name + '.' + GetDateTimeString('yyyymmddhhnnss', #0, #0) + '.in-use');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitRunningApp;
  Result := '';
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Command: String;
begin
  if Step = usUninstall then
  begin
    QuitRunningApp;
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'MXMouse', Command) then
      if Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(Command)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'MXMouse');
  end;
end;
