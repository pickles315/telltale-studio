[Setup]
AppId={{7B3E7B4B-8B1C-4B1A-9D4C-2C9B7A11D210}
AppName=Telltale Studio
AppVersion={#AppVersion}
AppPublisher=Telltale Studio
DefaultDirName={autopf}\Telltale Studio
DefaultGroupName=Telltale Studio
OutputDir=dist
OutputBaseFilename=Telltale-Studio-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\TelltaleStudio.exe

[Files]
Source: "dist\TelltaleStudio.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Telltale Studio"; Filename: "{app}\TelltaleStudio.exe"
Name: "{autodesktop}\Telltale Studio"; Filename: "{app}\TelltaleStudio.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Run]
Filename: "{app}\TelltaleStudio.exe"; Description: "Launch Telltale Studio"; Flags: postinstall nowait skipifsilent
