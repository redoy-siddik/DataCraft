; DataCraft — Offline Per-User Windows Installer (Inno Setup 6)
; Requires NO admin privileges. Installs under {localappdata}\Programs\DataCraft.
; User data stays in %LOCALAPPDATA%\DataCraft and is KEPT on uninstall by default.

#define AppName "DataCraft"
#define AppPublisher "Mission-Zero"
#define AppVersion "0.1.2"
#define AppExeName "DataCraft.exe"
#define WebView2RegKey "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
#define WebView2RegKeyNative "SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
#define WebView2Redist "redist\MicrosoftEdgeWebView2RuntimeSetup.exe"

[Setup]
AppId={{8E9B7D4C-2F64-4F92-9A61-6D0D2598A7C1}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=DataCraftSetup-{#AppVersion}-x64
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\DataCraft\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#if FileExists(WebView2Redist)
Source: "{#WebView2Redist}"; DestDir: "{tmp}"; Flags: ignoreversion deleteafterinstall; Check: NeedsWebView2
#endif

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
#if FileExists(WebView2Redist)
Filename: "{tmp}\MicrosoftEdgeWebView2RuntimeSetup.exe"; Parameters: "/silent /install"; StatusMsg: "Installing Microsoft Edge WebView2 Runtime..."; Check: NeedsWebView2; Flags: waituntilterminated
#endif
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
function HasWebView2InRoot(RootKey: Integer; SubKey: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(RootKey, SubKey, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function NeedsWebView2(): Boolean;
begin
  Result := not (
    HasWebView2InRoot(HKEY_LOCAL_MACHINE, '{#WebView2RegKey}') or
    HasWebView2InRoot(HKEY_LOCAL_MACHINE, '{#WebView2RegKeyNative}') or
    HasWebView2InRoot(HKEY_CURRENT_USER, '{#WebView2RegKey}') or
    HasWebView2InRoot(HKEY_CURRENT_USER, '{#WebView2RegKeyNative}')
  );
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\DataCraft');
    if DirExists(DataDir) then
    begin
      if MsgBox(
        'Also remove your local DataCraft data (datasets, runs, reports, and accounts)?' + #13#10 + #13#10 +
        'Location: ' + DataDir + #13#10 +
        'Choose No to keep your data for future reinstalls.',
        mbConfirmation,
        MB_YESNO or MB_DEFBUTTON2
      ) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
