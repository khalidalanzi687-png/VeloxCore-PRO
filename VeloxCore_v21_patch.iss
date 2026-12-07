#define MyAppName "VeloxCore"
#define MyAppVersion "2.1"
#define MyAppPublisher "Khalid-Alanzi"
#define MyAppExeName "VeloxCore_v2.1.exe"

[Setup]
AppId={{8D4F6C2B-9A11-4E53-B712-90F4E2A1C880}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion} PRO
AppPublisher={#MyAppPublisher}
AppSupportURL=https://veloxcore-app.netlify.app
VersionInfoVersion=2.1.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} v{#MyAppVersion} PRO Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
AppMutex=Local\VeloxCore_v2_SingleInstance_Mutex
CloseApplications=force
CloseApplicationsFilter=VeloxCore_v2.1.exe,VeloxCore_v2.0.exe,VeloxCore_v1.0.exe
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
PrivilegesRequired=admin
OutputDir=C:\Users\woe1\.gemini\antigravity\scratch
OutputBaseFilename=VeloxCore_v2.1_Setup
SetupIconFile=C:\Users\woe1\.gemini\antigravity\brain\69d99b74-398f-4361-a62c-10dc1b1d334d\scratch\splash_patch\app_icon.ico
UninstallDisplayName={#MyAppName} v{#MyAppVersion} PRO
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
english.AutoStartWithWindows=Start VeloxCore v2.1 automatically with Windows
arabic.AutoStartWithWindows=تشغيل VeloxCore v2.1 تلقائياً مع بدء تشغيل ويندوز

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:AutoStartWithWindows}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
Type: files; Name: "{app}\VeloxCore_v1.0.exe"
Type: files; Name: "{app}\VeloxCore_v2.0.exe"
Type: files; Name: "{group}\VeloxCore v1.0.lnk"
Type: files; Name: "{group}\VeloxCore v2.0 PRO.lnk"
Type: files; Name: "{autodesktop}\VeloxCore v1.0.lnk"
Type: files; Name: "{autodesktop}\VeloxCore v2.0 PRO.lnk"

[Files]
Source: "C:\Users\woe1\.gemini\antigravity\scratch\VeloxCore_v2.1.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName} v{#MyAppVersion} PRO"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName} v{#MyAppVersion} PRO"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{sys}\schtasks.exe"; Parameters: "/Create /F /TN ""VeloxCoreOptimizerAutoStart"" /SC ONLOGON /RL HIGHEST /TR ""\""{app}\{#MyAppExeName}\"" --minimized"""; Tasks: autostart; Flags: runhidden
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent runascurrentuser

[UninstallRun]
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /F /TN ""VeloxCoreOptimizerAutoStart"""; Flags: runhidden; RunOnceId: "DelAutoStartTask"
