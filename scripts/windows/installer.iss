#ifndef SourceDir
  #error "SourceDir must be defined"
#endif
#ifndef OutputDir
  #error "OutputDir must be defined"
#endif
#ifndef OutputBaseName
  #error "OutputBaseName must be defined"
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{B9A75888-7B68-4D5E-92DC-4706FB7B2C0E}}
AppName=Live Monitoring
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Live Monitoring
DefaultGroupName=Live Monitoring
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseName}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\live_monitoring.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Live Monitoring\Start Live Monitoring"; Filename: "{app}\Start Live Monitoring.bat"; WorkingDir: "{app}"
Name: "{autodesktop}\Live Monitoring"; Filename: "{app}\Start Live Monitoring.bat"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Start Live Monitoring.bat"; Description: "Launch Live Monitoring"; Flags: postinstall nowait skipifsilent
