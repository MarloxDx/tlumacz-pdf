; Instalator Windows dla Tłumacza PDF (Inno Setup 6).
; Najpierw zbuduj program (PyInstaller -> dist\TlumaczPDF\), potem:
;     iscc installer.iss
; build.ps1 i GitHub Actions podają wersję z app\__init__.py:  iscc /DMyAppVersion=1.1.0 installer.iss

#define MyAppName "Tłumacz PDF"
#ifndef MyAppVersion
  #define MyAppVersion "1.1.0"
#endif
#define MyAppExe "TlumaczPDF.exe"
#define MyAppURL "https://github.com/MarloxDx/tlumacz-pdf"

[Setup]
AppId={{6E3B7C1A-4F2D-4B8E-9A51-2C7D0F4E8B13}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=MarloxDx
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
DefaultDirName={autopf}\Tlumacz PDF
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=LICENSE
OutputDir=installer_output
OutputBaseFilename=TlumaczPDF-Setup-{#MyAppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; instalacja bez uprawnień administratora (tylko dla bieżącego użytkownika);
; w oknie można wybrać instalację dla wszystkich użytkowników
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes
; zawsze pokazuj wybór języka instalatora (angielski / polski, domyślnie wg systemu)
ShowLanguageDialog=yes

[Languages]
; pierwszy na liście jest domyślny, gdy język systemu nie pasuje
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\TlumaczPDF\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  CfgDir, CfgPath, LangCode: string;
begin
  if CurStep = ssPostInstall then
  begin
    CfgDir := ExpandConstant('{userappdata}\TlumaczPDF');
    CfgPath := CfgDir + '\config.json';
    if not FileExists(CfgPath) then
    begin
      if ActiveLanguage = 'polish' then
        LangCode := 'pl'
      else
        LangCode := 'en';
      if ForceDirectories(CfgDir) then
        SaveStringToFile(CfgPath, '{' + #13#10 + '  "ui_lang": "' + LangCode + '"' + #13#10 + '}' + #13#10, False);
    end;
  end;
end;
