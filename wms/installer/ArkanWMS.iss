; ARKAN Warehouse & Maintenance System - Windows setup wizard (Inno Setup 6.3 or newer)
; Build it with build-setup.bat (it prepares the files, then compiles this script).
#define AppVer "1.0.0-20261216.2"
#ifndef OutSuffix
  #define OutSuffix ""
#endif

[Setup]
AppId={{6F1A9C3E-2B4D-4E8F-9A71-3C5D7E9B1F20}
AppName=ARKAN Warehouse & Maintenance System
AppVersion={#AppVer}
AppPublisher=Eng. Hamzeh N. Tarawneh
DefaultDirName={autopf}\ArkanWMS
DefaultGroupName=ARKAN Warehouse System
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 or newer (the bundled Python 3.13 does not run on older Windows)
MinVersion=10.0
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputDir=output
OutputBaseFilename=ArkanWMS-Setup-{#AppVer}{#OutSuffix}
UninstallDisplayName=ARKAN Warehouse & Maintenance System
CloseApplications=no

[Tasks]
Name: "training"; Description: "Install the TRAINING copy next to the system (separate program folder, demo data, port + 1)  |  نسخة التدريب"; Check: TrainingAllowed

[Files]
Source: "build\ArkanWarehouse\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Excludes: "config.ini,data\*,installer\*,_previous\*,*.zip"
Source: "build\python\*"; DestDir: "{app}\python"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "install-service.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "uninstall-service.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
; the training copy: a full separate copy of the program (own config.ini, data, port and service)
Source: "build\ArkanWarehouse\*"; DestDir: "{code:TrainDir}"; Tasks: training; Flags: recursesubdirs createallsubdirs ignoreversion; Excludes: "config.ini,data\*,installer\*,_previous\*,*.zip"
Source: "build\python\*"; DestDir: "{code:TrainDir}\python"; Tasks: training; Flags: recursesubdirs createallsubdirs ignoreversion

[INI]
Filename: "{app}\Open ARKAN System.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:{code:GetPort}"
Filename: "{code:TrainDir}\Open ARKAN Training.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:{code:GetTrainPort}"; Tasks: training

[Icons]
Name: "{commondesktop}\ARKAN Warehouse System"; Filename: "{app}\Open ARKAN System.url"
Name: "{group}\ARKAN Warehouse System"; Filename: "{app}\Open ARKAN System.url"
Name: "{group}\Update the system (put the new zip in the program folder first)"; Filename: "{app}\UPDATE-Windows.bat"; WorkingDir: "{app}"
Name: "{group}\Network addresses"; Filename: "{app}\install-info.txt"
Name: "{commondesktop}\ARKAN Training System"; Filename: "{code:TrainDir}\Open ARKAN Training.url"; Tasks: training
Name: "{group}\ARKAN Training System"; Filename: "{code:TrainDir}\Open ARKAN Training.url"; Tasks: training

[Run]
Filename: "{app}\Open ARKAN System.url"; Description: "Open the system now"; Flags: shellexec postinstall nowait skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installer\uninstall-service.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoveService"

[Code]
var
  RolePage: TInputOptionWizardPage;
  DataPage: TInputDirWizardPage;
  PortPage: TInputQueryWizardPage;
  StandbyPage: TInputQueryWizardPage;

function SystemDrive(): String;
begin
  Result := UpperCase(GetEnv('SystemDrive'));
  if Result = '' then Result := 'C:';
end;

function DefaultDataDir(): String;
var
  I: Integer;
  D: String;
begin
  Result := SystemDrive() + '\ArkanWMS-Data';
  for I := 0 to 22 do
  begin
    D := Chr(Ord('D') + I) + ':';
    if (D <> SystemDrive()) and DirExists(D + '\') then
    begin
      Result := D + '\ArkanWMS-Data';
      Exit;
    end;
  end;
end;

function IniPath(): String;
begin
  // WizardDirValue works on every wizard page; the app constant only after the folder page
  Result := AddBackslash(WizardDirValue()) + 'config.ini';
end;

function IsUpgrade(): Boolean;
begin
  Result := FileExists(IniPath());
end;

function GetPort(Param: String): String;
begin
  if IsUpgrade() then
    Result := Trim(GetIniString('server', 'port', '8080', IniPath()))
  else if PortPage <> nil then
    Result := Trim(PortPage.Values[0])
  else
    Result := '8080';
  if Result = '' then Result := '8080';
end;

// True when another program already listens on this TCP port (checked before installing, so the service can start).
function PortInUse(P: Integer): Boolean;
var
  Code: Integer;
begin
  Result := False;
  if Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "if (Get-NetTCPConnection -State Listen -LocalPort ' +
      IntToStr(P) + ' -ErrorAction SilentlyContinue) { exit 7 } else { exit 0 }"', '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Result := (Code = 7);
end;

// Free space (MB) on the drive of a folder that may not exist yet; -1 when unknown.
function FreeMB(Dir: String): Int64;
var
  Free, Total: Int64;
begin
  Result := -1;
  if GetSpaceOnDisk64(AddBackslash(ExtractFileDrive(Dir)), Free, Total) then
    Result := Free div (1024 * 1024);
end;

function TrainDir(Param: String): String;
begin
  // a sibling folder: <program folder>-Training (the updater finds it by this name)
  Result := RemoveBackslash(WizardDirValue()) + '-Training';
end;

function TrainIni(): String;
begin
  Result := AddBackslash(TrainDir('')) + 'config.ini';
end;

function GetTrainPort(Param: String): String;
begin
  if FileExists(TrainIni()) then
    Result := Trim(GetIniString('server', 'port', '', TrainIni()))
  else
    Result := '';
  if Result = '' then Result := IntToStr(StrToIntDef(GetPort(''), 8080) + 1);
end;

function TrainingAllowed(): Boolean;
var
  DataDir: String;
  J: AnsiString;
begin
  // not on a standby server (it only mirrors the main server)
  if not IsUpgrade() then
  begin
    Result := (RolePage = nil) or (RolePage.SelectedValueIndex = 0);
    Exit;
  end;
  Result := True;
  DataDir := GetIniString('server', 'data_dir', AddBackslash(WizardDirValue()) + 'data', IniPath());
  if LoadStringFromFile(AddBackslash(DataDir) + 'replica.json', J) and (Pos('standby', J) > 0) then
    Result := False;
end;

procedure InitializeWizard();
begin
  RolePage := CreateInputOptionPage(wpSelectDir,
    'Server role  |  دور هذا الجهاز',
    'Is this the main server, or a standby that copies the main server continuously?',
    'Main server: all devices open the system from it.' + #13#10 +
    'Standby server: receives every change from the main server within seconds (with all attachments) and is read-only until you promote it.',
    True, False);
  RolePage.Add('Main server  —  جهاز رئيسي');
  RolePage.Add('Standby server  —  جهاز احتياطي يتزامن مع الرئيسي');
  RolePage.SelectedValueIndex := 0;

  DataPage := CreateInputDirPage(RolePage.ID,
    'Data folder  |  مجلد البيانات',
    'Where should the database, attachments and backups be kept?',
    'Recommended: a disk OTHER than the Windows disk (' + SystemDrive() + '), so the data survives a Windows failure or reinstall. Only administrators and the system service can open this folder.',
    False, '');
  DataPage.Add('');
  DataPage.Values[0] := DefaultDataDir();

  PortPage := CreateInputQueryPage(DataPage.ID,
    'Network  |  الشبكة',
    'Port used by the other devices to open the system',
    'Other computers and phones on the same network will open http://THIS-COMPUTER-IP:PORT');
  PortPage.Add('Port:', False);
  PortPage.Values[0] := '8080';

  StandbyPage := CreateInputQueryPage(PortPage.ID,
    'Connect to the main server  |  الربط بالجهاز الرئيسي',
    'Address and pairing key of the main server',
    'On the main server: Settings > Standby server > Enable. Copy its address and pairing key here.');
  StandbyPage.Add('Main server address (example http://192.168.1.10:8080):', False);
  StandbyPage.Add('Pairing key:', False);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  // only our own pages (they come after the folder page): never read the folder before it is chosen
  if (PageID <> RolePage.ID) and (PageID <> DataPage.ID) and (PageID <> PortPage.ID) and (PageID <> StandbyPage.ID) then
    Exit;
  if IsUpgrade() then
    Result := True
  else if (PageID = StandbyPage.ID) and (RolePage.SelectedValueIndex <> 1) then
    Result := True;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  P: Integer;
  MB: Int64;
begin
  Result := True;
  if CurPageID = DataPage.ID then
  begin
    MB := FreeMB(DataPage.Values[0]);
    if (MB >= 0) and (MB < 2048) then
    begin
      if MsgBox('Only ' + IntToStr(MB) + ' MB are free on the data disk (' + ExtractFileDrive(DataPage.Values[0]) + ').' + #13#10 +
        'The database, attachments and daily backups need at least 2 GB to grow safely.' + #13#10#13#10 +
        'تحذير: المساحة الفارغة على قرص البيانات أقل من 2 GB.' + #13#10#13#10 + 'Continue anyway?',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
      begin
        Result := False;
        Exit;
      end;
    end;
    if UpperCase(ExtractFileDrive(DataPage.Values[0])) = SystemDrive() then
      Result := MsgBox('The data folder is on the Windows disk (' + SystemDrive() + ').' + #13#10 +
        'If Windows fails or is reinstalled the data may be lost. A second disk is strongly recommended.' + #13#10#13#10 +
        'تحذير: البيانات على قرص ويندوز. يُنصح بقرص آخر.' + #13#10#13#10 + 'Continue anyway?',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
  end;
  if CurPageID = PortPage.ID then
  begin
    P := StrToIntDef(Trim(PortPage.Values[0]), 0);
    if (P < 1) or (P > 65535) then
    begin
      MsgBox('Enter a port number between 1 and 65535 (default 8080).', mbError, MB_OK);
      Result := False;
    end
    else if PortInUse(P) then
    begin
      MsgBox('Port ' + IntToStr(P) + ' is already used by another program on this computer.' + #13#10 +
        'Choose another port (for example 8090), or close that program first.' + #13#10#13#10 +
        'المنفذ ' + IntToStr(P) + ' مستخدم من برنامج آخر. اختر منفذاً آخر (مثلاً 8090).', mbError, MB_OK);
      Result := False;
    end
    else if TrainingAllowed() and PortInUse(P + 1) then
    begin
      // the training copy (offered on the next pages) uses port + 1
      Result := MsgBox('Port ' + IntToStr(P + 1) + ' (used by the TRAINING copy = port + 1) is already used by another program.' + #13#10 +
        'Choose another port for the system (for example 8090), or untick the training copy on the next page.' + #13#10#13#10 +
        'المنفذ ' + IntToStr(P + 1) + ' (منفذ نسخة التدريب) مستخدم من برنامج آخر.' + #13#10#13#10 + 'Continue anyway?',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
    end;
  end;
  if CurPageID = StandbyPage.ID then
  begin
    if (Trim(StandbyPage.Values[0]) = '') or (Length(Trim(StandbyPage.Values[1])) < 20) then
    begin
      MsgBox('Enter the main server address and its pairing key (from its Settings page).', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function JsonEsc(S: String): String;
begin
  Result := S;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DataDir, Ini, Port, Params: String;
  Lines: TArrayOfString;
  Code: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    Ini := IniPath();
    if not IsUpgrade() then
    begin
      Port := GetPort('');
      DataDir := DataPage.Values[0];
      ForceDirectories(DataDir);
      SetArrayLength(Lines, 7);
      Lines[0] := '[server]';
      Lines[1] := 'host = 0.0.0.0';
      Lines[2] := 'port = ' + Port;
      Lines[3] := 'data_dir = ' + DataDir;
      Lines[4] := 'open_browser = no';
      Lines[5] := 'ssl_cert =';
      Lines[6] := 'ssl_key =';
      SaveStringsToUTF8File(Ini, Lines, False);
      if (RolePage.SelectedValueIndex = 1) and not FileExists(AddBackslash(DataDir) + 'replica.json') then
      begin
        SetArrayLength(Lines, 1);
        Lines[0] := '{"role": "standby", "primary_url": "' + JsonEsc(Trim(StandbyPage.Values[0])) + '", "token": "' + JsonEsc(Trim(StandbyPage.Values[1])) + '"}';
        SaveStringsToUTF8File(AddBackslash(DataDir) + 'replica.json', Lines, False);
      end;
    end
    else
    begin
      Port := GetPort('');
      DataDir := GetIniString('server', 'data_dir', ExpandConstant('{app}\data'), Ini);
    end;
    Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\install-service.ps1') + '" -App "' +
      ExpandConstant('{app}') + '" -Data "' + DataDir + '" -Port ' + Port;
    WizardForm.StatusLabel.Caption := 'Starting the system service ...';
    if not Exec('powershell.exe', Params, '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
      SuppressibleMsgBox('The program was installed, but the service did not start (code ' + IntToStr(Code) + ').' + #13#10 +
        'See ' + ExpandConstant('{app}\install-info.txt') + ' and the data folder error.log.', mbError, MB_OK, IDOK);
    if WizardIsTaskSelected('training') then
    begin
      Port := GetTrainPort('');
      if not FileExists(TrainIni()) then
      begin
        SetArrayLength(Lines, 7);
        Lines[0] := '; ARKAN Warehouse System - TRAINING COPY (demo data, separate from the real system)';
        Lines[1] := '[server]';
        Lines[2] := 'mode = training';
        Lines[3] := 'host = 0.0.0.0';
        Lines[4] := 'port = ' + Port;
        Lines[5] := 'open_browser = no';
        Lines[6] := 'data_dir =';
        SaveStringsToUTF8File(TrainIni(), Lines, False);
      end;
      Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\install-service.ps1') + '" -App "' +
        TrainDir('') + '" -Data "' + AddBackslash(TrainDir('')) + 'data" -Port ' + Port + ' -Task "ARKAN WMS Training"';
      WizardForm.StatusLabel.Caption := 'Starting the training copy ...';
      if not Exec('powershell.exe', Params, '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
        SuppressibleMsgBox('The training copy was installed, but it did not start (code ' + IntToStr(Code) + ').' + #13#10 +
          'See ' + AddBackslash(TrainDir('')) + 'install-info.txt.', mbError, MB_OK, IDOK);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    // Suppressible: a silent uninstall (/VERYSILENT /SUPPRESSMSGBOXES) must not wait for a click
    SuppressibleMsgBox('The program was removed. Your DATA FOLDER (database, attachments, backups) was kept and was NOT deleted.' + #13#10 +
      'The training copy program was removed too; its demo data folder was kept.', mbInformation, MB_OK, IDOK);
end;
