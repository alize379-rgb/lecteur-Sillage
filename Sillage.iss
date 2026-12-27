[Setup]
AppName=Sillage
AppVersion=1.2
DefaultDirName={autopf}\Sillage
DefaultGroupName=Sillage
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Sillage-Setup
SetupIconFile=Sillage.ico
UninstallDisplayIcon={app}\Sillage.exe

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Créer un raccourci sur le bureau"

[Files]
Source: "dist\Sillage.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Sillage"; Filename: "{app}\Sillage.exe"
Name: "{autodesktop}\Sillage"; Filename: "{app}\Sillage.exe"; Tasks: bureau
