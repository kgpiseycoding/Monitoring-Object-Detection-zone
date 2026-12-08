#ifndef SourceDir
  #define SourceDir "build\MonitoringObjectDetection"
#endif
#ifndef OutputDir
  #define OutputDir "build\installer"
#endif
#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif

[Setup]
AppId={{B9A75888-7B68-4D5E-92DC-4706FB7B2C0E}}
AppName=Monitoring Object Detection Zone
AppVersion={#AppVersion}
AppPublisher=kgpiseycoding
AppPublisherURL=https://github.com/kgpiseycoding/Monitoring-Object-Detection-zone
AppSupportURL=https://github.com/kgpiseycoding/Monitoring-Object-Detection-zone
DefaultDirName={localappdata}\Programs\Live Monitoring
DefaultGroupName=Monitoring Object Detection Zone
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir={#OutputDir}
OutputBaseFilename=MonitoringObjectDetection_Setup
UninstallDisplayIcon={app}\MonitoringObjectDetection.exe
CloseApplications=yes
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "*.env,*.log,*.db"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Monitoring Object Detection Zone"; Filename: "{app}\MonitoringObjectDetection.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Monitoring Object Detection Zone"; Filename: "{app}\MonitoringObjectDetection.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\MonitoringObjectDetection.exe"; Description: "Launch Monitoring Object Detection Zone"; Flags: postinstall nowait skipifsilent
