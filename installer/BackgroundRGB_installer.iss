[Setup]
AppName=BackgroundRGB
AppVersion=1.0.0
AppPublisher=Thiagoscocco
DefaultDirName={autopf}\BackgroundRGB
DefaultGroupName=BackgroundRGB
DisableDirPage=no
DisableProgramGroupPage=no
OutputDir=..\dist
OutputBaseFilename=BackgroundRGB-Setup
SetupIconFile=..\assets\logo_thiago.ico
UninstallDisplayIcon={app}\BackgroundRGB.exe
Compression=lzma
SolidCompression=yes

[Languages]
Name: "portuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos adicionais:"

[Files]
Source: "..\dist\BackgroundRGB.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\BackgroundRGB"; Filename: "{app}\BackgroundRGB.exe"
Name: "{commondesktop}\BackgroundRGB"; Filename: "{app}\BackgroundRGB.exe"; Tasks: desktopicon
