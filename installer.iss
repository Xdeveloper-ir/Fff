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
LZMANumFastBytes=273
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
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
Source: "dist\Jarvis\*"; DestDir: "{app}"; Components: core; Flags: recursesubdirs createallsubdirs ignoreversion; \
  Excludes: "models\piper\*,models\vosk*\*,_internal\cv2\*,_internal\onnxruntime\*,_internal\rapidocr_onnxruntime\*,_internal\shapely\*,_internal\shapely.libs\*,_internal\pyclipper*"
Source: "dist\Jarvis\models\piper\*"; DestDir: "{app}\models\piper"; Components: voice; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "dist\Jarvis\models\vosk*\*"; DestDir: "{app}\models"; Components: listen; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "dist\Jarvis\_internal\cv2\*"; DestDir: "{app}\_internal\cv2"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "dist\Jarvis\_internal\onnxruntime\*"; DestDir: "{app}\_internal\onnxruntime"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "dist\Jarvis\_internal\rapidocr_onnxruntime\*"; DestDir: "{app}\_internal\rapidocr_onnxruntime"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "dist\Jarvis\_internal\shapely\*"; DestDir: "{app}\_internal\shapely"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist
Source: "dist\Jarvis\_internal\shapely.libs\*"; DestDir: "{app}\_internal\shapely.libs"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist
Source: "dist\Jarvis\_internal\pyclipper*"; DestDir: "{app}\_internal"; Components: ocr; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\Jarvis"; Filename: "{app}\Jarvis.exe"
Name: "{autodesktop}\Jarvis"; Filename: "{app}\Jarvis.exe"

[Run]
Filename: "{app}\Jarvis.exe"; Description: "Run Jarvis"; Flags: nowait postinstall skipifsilent
