; Jarvis repack-style installer: one solid LZMA2 ultra archive, optional components (like a game repack).
[Setup]
AppName=Jarvis
AppVersion=1.2
AppPublisher=Jarvis
DefaultDirName={autopf}\Jarvis
DefaultGroupName=Jarvis
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=Jarvis-Setup
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMADictionarySize=65536
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
WizardStyle=modern
UninstallDisplayName=Jarvis
SetupLogging=no

[Types]
Name: "full"; Description: "Full (everything)"
Name: "compact"; Description: "Compact (text commands only, smallest)"
Name: "custom"; Description: "Custom"; Flags: iscustom

[Components]
Name: "core"; Description: "Jarvis core (UI, Windows control, memory)"; Types: full compact custom; Flags: fixed
Name: "voice"; Description: "Persian voice (speaks to you) - Piper"; Types: full
Name: "listen"; Description: "Persian speech recognition (listens to you) - Vosk"; Types: full
Name: "ocr"; Description: "Screen reading (OCR) - for custom-drawn installers/games"; Types: full

[Files]
Source: "stage\core\*"; DestDir: "{app}"; Components: core; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "stage\voice\*"; DestDir: "{app}\models"; Components: voice; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist
Source: "stage\listen\*"; DestDir: "{app}\models"; Components: listen; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist
Source: "stage\ocr\*"; DestDir: "{app}"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\Jarvis"; Filename: "{app}\Jarvis.exe"
Name: "{autodesktop}\Jarvis"; Filename: "{app}\Jarvis.exe"

[Run]
Filename: "{app}\Jarvis.exe"; Description: "Run Jarvis"; Flags: nowait postinstall skipifsilent
