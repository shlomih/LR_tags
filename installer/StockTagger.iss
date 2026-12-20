; Built by build.ps1, which passes AppVersion
[Setup]
AppId={{6C0D7B0E-3B7C-4B52-9B0F-5F7C1B0B7A41}
AppName=Stock Tagger
AppVersion={#AppVersion}
AppPublisher=Shlomi
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Stock Tagger
DisableProgramGroupPage=yes
; For the current user only, so no administrator password is needed
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=StockTagger-Setup-{#AppVersion}
SetupIconFile=..\stock_tagger\icon.ico
UninstallDisplayIcon={app}\StockTagger.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"

[InstallDelete]
; Files of an older version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\StockTagger\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\Stock Tagger"; Filename: "{app}\StockTagger.exe"
Name: "{autodesktop}\Stock Tagger"; Filename: "{app}\StockTagger.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\StockTagger.exe"; Description: "Open Stock Tagger"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Presets stay, but the Gemini key is removed
Type: files; Name: "{userappdata}\StockTagger\gemini_key.bin"
