// Pascal Script for the installer: byte-preserving edits of Notion's state.json, Notion-running checks, wizard pages.
// Only ASCII structure characters matter to the JSON scanner, so UTF-8 text, a BOM and CRLFs pass through untouched.

function MoveFileExW(lpExistingFileName, lpNewFileName: String; dwFlags: Cardinal): Integer;
  external 'MoveFileExW@kernel32.dll stdcall';
function GetFileAttributesW(lpFileName: String): Cardinal;
  external 'GetFileAttributesW@kernel32.dll stdcall';

const
  ExtFolderName = 'notion-font-helper';
  ExtensionName = 'Notion Font Helper';
  KeepBackups = 10;

var
  NotionDir: String;
  BlobMissing: Boolean;
  DebugDefault: Boolean;
  MCount: Integer;
  MKs, MKe, MVs, MVe: array of Integer;

function NfhTestDir: String;
begin
  Result := ExpandConstant('{param:NFHTEST|}');
end;

function IsTestMode: Boolean;
begin
  Result := NfhTestDir <> '';
end;

function StatePath: String;
begin
  Result := NotionDir + '\state.json';
end;

function ExtPath: String;
begin
  Result := NotionDir + '\extensions\' + ExtFolderName;
end;

function ExtDir(Param: String): String;
begin
  Result := ExtPath;
end;

function Msg(const Name: String): String;
begin
  Result := FmtMessage(CustomMessage(Name), []);
end;

function MsgArg(const Name, Arg: String): String;
begin
  Result := FmtMessage(CustomMessage(Name), [Arg]);
end;

{ ---- JSON scanner ---- }

function IsWs(C: Integer): Boolean;
begin
  Result := (C = 32) or (C = 9) or (C = 10) or (C = 13);
end;

function IsDigit(C: Integer): Boolean;
begin
  Result := (C >= 48) and (C <= 57);
end;

function IsHex(C: Integer): Boolean;
begin
  Result := IsDigit(C) or ((C >= 65) and (C <= 70)) or ((C >= 97) and (C <= 102));
end;

procedure SkipWs(const T: AnsiString; var P: Integer);
begin
  while (P <= Length(T)) and IsWs(Ord(T[P])) do
    P := P + 1;
end;

function ScanString(const T: AnsiString; var P: Integer): Boolean;
var
  C, I: Integer;
begin
  Result := False;
  if (P > Length(T)) or (Ord(T[P]) <> 34) then
    Exit;
  P := P + 1;
  while P <= Length(T) do
  begin
    C := Ord(T[P]);
    if C = 34 then
    begin
      P := P + 1;
      Result := True;
      Exit;
    end;
    if C < 32 then
      Exit;
    if C = 92 then
    begin
      P := P + 1;
      if P > Length(T) then
        Exit;
      C := Ord(T[P]);
      if (C = 34) or (C = 92) or (C = 47) or (C = 98) or (C = 102) or (C = 110) or (C = 114) or (C = 116) then
        P := P + 1
      else if C = 117 then
      begin
        if P + 4 > Length(T) then
          Exit;
        for I := 1 to 4 do
          if not IsHex(Ord(T[P + I])) then
            Exit;
        P := P + 5;
      end
      else
        Exit;
    end
    else
      P := P + 1;
  end;
end;

function ScanNumber(const T: AnsiString; var P: Integer): Boolean;
var
  Q: Integer;
begin
  Result := False;
  Q := P;
  if (Q <= Length(T)) and (Ord(T[Q]) = 45) then
    Q := Q + 1;
  if (Q > Length(T)) or not IsDigit(Ord(T[Q])) then
    Exit;
  if Ord(T[Q]) = 48 then
    Q := Q + 1
  else
    while (Q <= Length(T)) and IsDigit(Ord(T[Q])) do
      Q := Q + 1;
  if (Q <= Length(T)) and (Ord(T[Q]) = 46) then
  begin
    Q := Q + 1;
    if (Q > Length(T)) or not IsDigit(Ord(T[Q])) then
      Exit;
    while (Q <= Length(T)) and IsDigit(Ord(T[Q])) do
      Q := Q + 1;
  end;
  if (Q <= Length(T)) and ((Ord(T[Q]) = 101) or (Ord(T[Q]) = 69)) then
  begin
    Q := Q + 1;
    if (Q <= Length(T)) and ((Ord(T[Q]) = 43) or (Ord(T[Q]) = 45)) then
      Q := Q + 1;
    if (Q > Length(T)) or not IsDigit(Ord(T[Q])) then
      Exit;
    while (Q <= Length(T)) and IsDigit(Ord(T[Q])) do
      Q := Q + 1;
  end;
  P := Q;
  Result := True;
end;

function ScanWord(const T: AnsiString; var P: Integer; const W: String): Boolean;
begin
  Result := Copy(T, P, Length(W)) = W;
  if Result then
    P := P + Length(W);
end;

function ScanValue(const T: AnsiString; var P: Integer; Depth: Integer): Boolean; forward;

function ScanObject(const T: AnsiString; var P: Integer; Depth: Integer): Boolean;
var
  More: Boolean;
begin
  Result := False;
  P := P + 1;
  SkipWs(T, P);
  if P > Length(T) then
    Exit;
  if Ord(T[P]) = 125 then
  begin
    P := P + 1;
    Result := True;
    Exit;
  end;
  More := True;
  while More do
  begin
    SkipWs(T, P);
    if not ScanString(T, P) then
      Exit;
    SkipWs(T, P);
    if (P > Length(T)) or (Ord(T[P]) <> 58) then
      Exit;
    P := P + 1;
    if not ScanValue(T, P, Depth + 1) then
      Exit;
    SkipWs(T, P);
    if P > Length(T) then
      Exit;
    if Ord(T[P]) = 44 then
      P := P + 1
    else
    begin
      More := False;
      if Ord(T[P]) = 125 then
      begin
        P := P + 1;
        Result := True;
      end;
    end;
  end;
end;

function ScanArray(const T: AnsiString; var P: Integer; Depth: Integer): Boolean;
var
  More: Boolean;
begin
  Result := False;
  P := P + 1;
  SkipWs(T, P);
  if P > Length(T) then
    Exit;
  if Ord(T[P]) = 93 then
  begin
    P := P + 1;
    Result := True;
    Exit;
  end;
  More := True;
  while More do
  begin
    if not ScanValue(T, P, Depth + 1) then
      Exit;
    SkipWs(T, P);
    if P > Length(T) then
      Exit;
    if Ord(T[P]) = 44 then
      P := P + 1
    else
    begin
      More := False;
      if Ord(T[P]) = 93 then
      begin
        P := P + 1;
        Result := True;
      end;
    end;
  end;
end;

function ScanValue(const T: AnsiString; var P: Integer; Depth: Integer): Boolean;
var
  C: Integer;
begin
  Result := False;
  if Depth > 64 then
    Exit;
  SkipWs(T, P);
  if P > Length(T) then
    Exit;
  C := Ord(T[P]);
  if C = 123 then
    Result := ScanObject(T, P, Depth)
  else if C = 91 then
    Result := ScanArray(T, P, Depth)
  else if C = 34 then
    Result := ScanString(T, P)
  else if C = 116 then
    Result := ScanWord(T, P, 'true')
  else if C = 102 then
    Result := ScanWord(T, P, 'false')
  else if C = 110 then
    Result := ScanWord(T, P, 'null')
  else
    Result := ScanNumber(T, P);
end;

procedure AddSpan(KS, KE, VS, VE: Integer);
begin
  SetArrayLength(MKs, MCount + 1);
  SetArrayLength(MKe, MCount + 1);
  SetArrayLength(MVs, MCount + 1);
  SetArrayLength(MVe, MCount + 1);
  MKs[MCount] := KS;
  MKe[MCount] := KE;
  MVs[MCount] := VS;
  MVe[MCount] := VE;
  MCount := MCount + 1;
end;

{ Lists the members of the object starting at P0 ('{'); spans go to MKs/MKe (key token) and MVs/MVe (value). }
function ListMembers(const T: AnsiString; P0: Integer): Boolean;
var
  P, KS, KE, VS: Integer;
  More: Boolean;
begin
  MCount := 0;
  Result := False;
  P := P0 + 1;
  SkipWs(T, P);
  if (P <= Length(T)) and (Ord(T[P]) = 125) then
  begin
    Result := True;
    Exit;
  end;
  More := True;
  while More and (P <= Length(T)) do
  begin
    SkipWs(T, P);
    KS := P;
    if not ScanString(T, P) then
      Exit;
    KE := P - 1;
    SkipWs(T, P);
    if (P > Length(T)) or (Ord(T[P]) <> 58) then
      Exit;
    P := P + 1;
    SkipWs(T, P);
    VS := P;
    if not ScanValue(T, P, 1) then
      Exit;
    AddSpan(KS, KE, VS, P - 1);
    SkipWs(T, P);
    if P > Length(T) then
      Exit;
    if Ord(T[P]) = 44 then
      P := P + 1
    else
    begin
      More := False;
      Result := Ord(T[P]) = 125;
    end;
  end;
end;

{ Lists the elements of the array starting at P0 ('['); element spans go to MKs/MKe and MVs/MVe alike. }
function ListElements(const T: AnsiString; P0: Integer): Boolean;
var
  P, VS: Integer;
  More: Boolean;
begin
  MCount := 0;
  Result := False;
  P := P0 + 1;
  SkipWs(T, P);
  if (P <= Length(T)) and (Ord(T[P]) = 93) then
  begin
    Result := True;
    Exit;
  end;
  More := True;
  while More and (P <= Length(T)) do
  begin
    SkipWs(T, P);
    VS := P;
    if not ScanValue(T, P, 1) then
      Exit;
    AddSpan(VS, P - 1, VS, P - 1);
    SkipWs(T, P);
    if P > Length(T) then
      Exit;
    if Ord(T[P]) = 44 then
      P := P + 1
    else
    begin
      More := False;
      Result := Ord(T[P]) = 93;
    end;
  end;
end;

{ Index of the last listed member with this key (JSON.parse keeps the last duplicate), or -1. }
function FindMember(const T: AnsiString; const Key: String): Integer;
var
  I: Integer;
  Tok: String;
begin
  Result := -1;
  Tok := '"' + Key + '"';
  for I := 0 to MCount - 1 do
    if Copy(T, MKs[I], MKe[I] - MKs[I] + 1) = Tok then
      Result := I;
end;

function RootStart(const T: AnsiString): Integer;
var
  P: Integer;
begin
  P := 1;
  if (Length(T) >= 3) and (Ord(T[1]) = 239) and (Ord(T[2]) = 187) and (Ord(T[3]) = 191) then
    P := 4;
  SkipWs(T, P);
  if (P <= Length(T)) and (Ord(T[P]) = 123) then
    Result := P
  else
    Result := 0;
end;

{ 1 = found object, 2 = found but not an object, 0 = missing, -1 = parse error }
function LocateObject(const T: AnsiString; Parent: Integer; const Key: String; var Child: Integer): Integer;
var
  I: Integer;
begin
  Child := 0;
  Result := -1;
  if not ListMembers(T, Parent) then
    Exit;
  I := FindMember(T, Key);
  if I < 0 then
  begin
    Result := 0;
    Exit;
  end;
  Child := MVs[I];
  if Ord(T[Child]) = 123 then
    Result := 1
  else
    Result := 2;
end;

function CheckState(const T: AnsiString; var Why: String): Boolean;
var
  P, RS, A, Pr: Integer;
begin
  Result := False;
  P := 1;
  if (Length(T) >= 3) and (Ord(T[1]) = 239) and (Ord(T[2]) = 187) and (Ord(T[3]) = 191) then
    P := 4;
  SkipWs(T, P);
  if P > Length(T) then
  begin
    Why := 'empty file';
    Exit;
  end;
  if not ScanValue(T, P, 0) then
  begin
    Why := 'invalid JSON';
    Exit;
  end;
  SkipWs(T, P);
  if P <= Length(T) then
  begin
    Why := 'invalid JSON';
    Exit;
  end;
  RS := RootStart(T);
  if RS = 0 then
  begin
    Why := 'root is not an object';
    Exit;
  end;
  case LocateObject(T, RS, 'appState', A) of
    2:
      begin
        Why := 'appState is not an object';
        Exit;
      end;
    1:
      case LocateObject(T, A, 'preferences', Pr) of
        2:
          begin
            Why := 'preferences is not an object';
            Exit;
          end;
        -1:
          begin
            Why := 'invalid JSON';
            Exit;
          end;
      end;
    -1:
      begin
        Why := 'invalid JSON';
        Exit;
      end;
  end;
  Result := True;
end;

function PrefsStart(const T: AnsiString): Integer;
var
  RS, A, P: Integer;
begin
  Result := 0;
  RS := RootStart(T);
  if RS = 0 then
    Exit;
  if LocateObject(T, RS, 'appState', A) <> 1 then
    Exit;
  if LocateObject(T, A, 'preferences', P) <> 1 then
    Exit;
  Result := P;
end;

function GetPrefTrue(const T: AnsiString; const Key: String): Boolean;
var
  P, I: Integer;
begin
  Result := False;
  P := PrefsStart(T);
  if P = 0 then
    Exit;
  if not ListMembers(T, P) then
    Exit;
  I := FindMember(T, Key);
  if I < 0 then
    Exit;
  Result := Copy(T, MVs[I], MVe[I] - MVs[I] + 1) = 'true';
end;

{ ---- splice edits ---- }

procedure Splice(var T: AnsiString; S, E: Integer; const Repl: AnsiString);
begin
  T := Copy(T, 1, S - 1) + Repl + Copy(T, E + 1, Length(T) - E);
end;

function InsertMember(var T: AnsiString; ObjStart: Integer; const Member: String): Boolean;
var
  M: String;
begin
  Result := ListMembers(T, ObjStart);
  if not Result then
    Exit;
  M := Member;
  if MCount > 0 then
    M := M + ',';
  Splice(T, ObjStart + 1, ObjStart, M);
end;

function SetPrefTrue(var T: AnsiString; const Key: String): Boolean;
var
  RS, A, P, R, I: Integer;
begin
  Result := False;
  RS := RootStart(T);
  if RS = 0 then
    Exit;
  R := LocateObject(T, RS, 'appState', A);
  if R = 0 then
  begin
    Result := InsertMember(T, RS, '"appState": {"preferences": {"' + Key + '": true}}');
    Log('added appState.preferences.' + Key + ' (with appState)');
    Exit;
  end;
  if R <> 1 then
    Exit;
  R := LocateObject(T, A, 'preferences', P);
  if R = 0 then
  begin
    Result := InsertMember(T, A, '"preferences": {"' + Key + '": true}');
    Log('added appState.preferences.' + Key + ' (with preferences)');
    Exit;
  end;
  if R <> 1 then
    Exit;
  if not ListMembers(T, P) then
    Exit;
  I := FindMember(T, Key);
  if I < 0 then
  begin
    Result := InsertMember(T, P, '"' + Key + '": true');
    Log('added ' + Key);
    Exit;
  end;
  if Copy(T, MVs[I], MVe[I] - MVs[I] + 1) = 'true' then
  begin
    Result := True;
    Exit;
  end;
  Splice(T, MVs[I], MVe[I], 'true');
  Log('set ' + Key + ' to true');
  Result := True;
end;

{ Removes listed member/element I together with exactly one adjacent comma. }
procedure RemoveListed(var T: AnsiString; I: Integer);
var
  S, E, P: Integer;
begin
  S := MKs[I];
  E := MVe[I];
  if I < MCount - 1 then
  begin
    P := E + 1;
    SkipWs(T, P);
    Splice(T, S, P, '');
  end
  else if I > 0 then
  begin
    P := MVe[I - 1] + 1;
    SkipWs(T, P);
    Splice(T, P, E, '');
  end
  else
    Splice(T, S, E, '');
end;

function RemovePrefMember(var T: AnsiString; const Key: String): Boolean;
var
  P, I: Integer;
begin
  Result := False;
  P := PrefsStart(T);
  if P = 0 then
  begin
    Result := True;
    Exit;
  end;
  repeat
    if not ListMembers(T, P) then
      Exit;
    I := FindMember(T, Key);
    if I >= 0 then
    begin
      RemoveListed(T, I);
      Log('removed ' + Key);
    end;
  until I < 0;
  Result := True;
end;

function RemoveDisabledEntries(var T: AnsiString): Boolean;
var
  P, I, J, Found, AV: Integer;
begin
  Result := False;
  P := PrefsStart(T);
  if P = 0 then
  begin
    Result := True;
    Exit;
  end;
  if not ListMembers(T, P) then
    Exit;
  I := FindMember(T, 'disabledExtensions');
  if (I < 0) or (Ord(T[MVs[I]]) <> 91) then
  begin
    Result := True;
    Exit;
  end;
  AV := MVs[I];
  repeat
    if not ListElements(T, AV) then
      Exit;
    Found := -1;
    for J := 0 to MCount - 1 do
      if Copy(T, MVs[J], MVe[J] - MVs[J] + 1) = '"' + ExtensionName + '"' then
        Found := J;
    if Found >= 0 then
    begin
      RemoveListed(T, Found);
      Log('removed from disabledExtensions');
    end;
  until Found < 0;
  Result := True;
end;

{ ---- files ---- }

function TimeStamp: String;
begin
  Result := GetDateTimeString('yyyymmdd-hhnnss', #0, #0);
end;

procedure PruneBackups(const Dir: String);
var
  FR: TFindRec;
  L: TStringList;
begin
  L := TStringList.Create;
  try
    if FindFirst(Dir + '\state-*.json', FR) then
    try
      repeat
        if (FR.Attributes and $10) = 0 then
          L.Add(FR.Name);
      until not FindNext(FR);
    finally
      FindClose(FR);
    end;
    L.Sort;
    while L.Count > KeepBackups do
    begin
      DeleteFile(Dir + '\' + L[0]);
      L.Delete(0);
    end;
  finally
    L.Free;
  end;
end;

function CommitState(const Old, New: AnsiString; var Err: String): Boolean;
var
  BDir, Dest, Tmp, Stamp: String;
  N: Integer;
  Check: AnsiString;
begin
  Result := False;
  BDir := NotionDir + '\nfh-backups';
  if not DirExists(BDir) then
    ForceDirectories(BDir);
  Stamp := TimeStamp;
  Dest := BDir + '\state-' + Stamp + '.json';
  N := 1;
  while FileExists(Dest) do
  begin
    Dest := BDir + '\state-' + Stamp + '-' + IntToStr(N) + '.json';
    N := N + 1;
  end;
  if not CopyFile(StatePath, Dest, False) then
  begin
    Err := 'cannot back up state.json';
    Exit;
  end;
  if not LoadStringFromFile(Dest, Check) or (Check <> Old) then
  begin
    Err := 'the state.json backup does not match the original';
    Exit;
  end;
  Tmp := StatePath + '.nfh-tmp';
  if not SaveStringToFile(Tmp, New, False) then
  begin
    Err := 'cannot write ' + Tmp;
    Exit;
  end;
  if not LoadStringFromFile(Tmp, Check) or (Check <> New) then
  begin
    DeleteFile(Tmp);
    Err := 'the new state.json did not verify';
    Exit;
  end;
  if MoveFileExW(Tmp, StatePath, 1) = 0 then
  begin
    DeleteFile(Tmp);
    Err := 'cannot replace state.json';
    Exit;
  end;
  Log('backed up state.json to ' + Dest + ' and wrote the new state.json');
  PruneBackups(BDir);
  Result := True;
end;

function ResolveNotionDir: String;
var
  Base, Sub: String;
  FR: TFindRec;
begin
  if IsTestMode then
  begin
    Result := NfhTestDir;
    Exit;
  end;
  Result := ExpandConstant('{userappdata}\Notion');
  if DirExists(Result) then
    Exit;
  Base := ExpandConstant('{localappdata}\Packages');
  if FindFirst(Base + '\*Notion*', FR) then
  try
    repeat
      if (FR.Attributes and $10) <> 0 then
      begin
        Sub := Base + '\' + FR.Name + '\LocalCache\Roaming\Notion';
        if DirExists(Sub) then
        begin
          Result := Sub;
          Exit;
        end;
      end;
    until not FindNext(FR);
  finally
    FindClose(FR);
  end;
end;

{ A junction (dev-link install) is removed as a link only; its target is never touched. }
function RemoveExtDir(const Dir: String): Boolean;
var
  A: Cardinal;
begin
  A := GetFileAttributesW(Dir);
  if A = $FFFFFFFF then
  begin
    Result := True;
    Exit;
  end;
  if (A and $400) <> 0 then
  begin
    Log('removing reparse point ' + Dir);
    RemoveDir(Dir);
  end
  else
  begin
    Log('removing directory ' + Dir);
    DelTree(Dir, True, True, True);
  end;
  Result := GetFileAttributesW(Dir) = $FFFFFFFF;
end;

function NotionRunning: Boolean;
var
  Loc, Svc, Res: Variant;
begin
  Result := False;
  try
    Loc := CreateOleObject('WbemScripting.SWbemLocator');
    Svc := Loc.ConnectServer('.', 'root\cimv2');
    Res := Svc.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name=''Notion.exe''');
    Result := Res.Count > 0;
  except
    Log('WMI process query failed: ' + GetExceptionMessage);
  end;
end;

function WaitNotionQuit(Silent: Boolean): Boolean;
begin
  Result := True;
  if IsTestMode then
    Exit;
  while NotionRunning do
  begin
    if Silent then
    begin
      Result := False;
      Exit;
    end;
    if SuppressibleMsgBox(Msg('NotionRunning'), mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
    begin
      Result := False;
      Exit;
    end;
  end;
end;

function CanLaunchNotion: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Notion\Notion.exe'));
  if IsTestMode and (ExpandConstant('{param:NFHSHOWLAUNCH|}') <> '1') then
    Result := False;
end;

function DirIsEmpty(const Dir: String): Boolean;
var
  FR: TFindRec;
begin
  Result := True;
  if FindFirst(Dir + '\*', FR) then
  try
    repeat
      if (FR.Name <> '.') and (FR.Name <> '..') then
      begin
        Result := False;
        Exit;
      end;
    until not FindNext(FR);
  finally
    FindClose(FR);
  end;
end;

var
  DebugPage: TInputOptionWizardPage;

procedure Fail(const Text: String);
begin
  Log('FAIL: ' + Text);
  SuppressibleMsgBox(Text, mbError, MB_OK, IDOK);
end;

function InitializeSetup: Boolean;
var
  T: AnsiString;
  Why, Over: String;
begin
  Result := False;
  NotionDir := ResolveNotionDir;
  if not DirExists(NotionDir) then
  begin
    Fail(Msg('DirMissing'));
    Exit;
  end;
  if not FileExists(StatePath) then
  begin
    Fail(MsgArg('StateBad', 'state.json not found'));
    Exit;
  end;
  if not LoadStringFromFile(StatePath, T) then
  begin
    Fail(MsgArg('StateBad', 'cannot read the file'));
    Exit;
  end;
  if not CheckState(T, Why) then
  begin
    Fail(MsgArg('StateBad', Why));
    Exit;
  end;
  BlobMissing := not FileExists(NotionDir + '\state.blob');
  DebugDefault := BlobMissing or GetPrefTrue(T, 'isDebugMenuEnabled');
  Over := Lowercase(ExpandConstant('{param:DEBUGMENU|}'));
  if Over = 'on' then
    DebugDefault := True
  else if Over = 'off' then
    DebugDefault := False;
  Log('Notion data folder: ' + NotionDir + '; state.blob missing: ' + IntToStr(Ord(BlobMissing)));
  Result := True;
end;

procedure InitializeWizard;
begin
  DebugPage := CreateInputOptionPage(wpWelcome, CustomMessage('OptCaption'), CustomMessage('OptDesc'), CustomMessage('OptSub'), False, False);
  DebugPage.Add(CustomMessage('OptCheck'));
  DebugPage.Values[0] := DebugDefault;
end;

function ApplyInstallEdits(var Err: String): Boolean;
var
  Old, New: AnsiString;
  Why: String;
  Opt: Boolean;
begin
  Result := False;
  if not LoadStringFromFile(StatePath, Old) then
  begin
    Err := MsgArg('StateBad', 'cannot read the file');
    Exit;
  end;
  if not CheckState(Old, Why) then
  begin
    Err := MsgArg('StateBad', Why);
    Exit;
  end;
  Opt := DebugPage.Values[0];
  New := Old;
  if not SetPrefTrue(New, 'isChromeExtensionsEnabled') then
  begin
    Err := 'Could not edit state.json (isChromeExtensionsEnabled).';
    Exit;
  end;
  if Opt then
    Result := SetPrefTrue(New, 'isDebugMenuEnabled')
  else
    Result := RemovePrefMember(New, 'isDebugMenuEnabled');
  if not Result then
  begin
    Err := 'Could not edit state.json (isDebugMenuEnabled).';
    Exit;
  end;
  if not RemoveDisabledEntries(New) then
  begin
    Result := False;
    Err := 'Could not edit state.json (disabledExtensions).';
    Exit;
  end;
  if New = Old then
  begin
    Log('state.json needs no changes');
    Result := True;
    Exit;
  end;
  Result := False;
  if not CheckState(New, Why) or not GetPrefTrue(New, 'isChromeExtensionsEnabled') or (GetPrefTrue(New, 'isDebugMenuEnabled') <> Opt) then
  begin
    Err := 'The edited state.json did not verify (' + Why + '); nothing was written.';
    Exit;
  end;
  if not CommitState(Old, New, Err) then
  begin
    Err := 'Could not update state.json: ' + Err;
    Exit;
  end;
  Result := True;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Err: String;
begin
  Result := '';
  if not WaitNotionQuit(WizardSilent) then
  begin
    Result := Msg('NotionRunningErr');
    Exit;
  end;
  if not ApplyInstallEdits(Err) then
  begin
    Result := Err;
    Exit;
  end;
  if not RemoveExtDir(ExtPath) then
    Result := 'Could not remove the previous extension folder: ' + ExtPath;
end;

function FinishText: String;
begin
  if BlobMissing and DebugPage.Values[0] then
    Result := Msg('FinishBlobOn')
  else if BlobMissing then
    Result := Msg('FinishBlobOff')
  else if DebugPage.Values[0] then
    Result := Msg('FinishPresentOn')
  else
    Result := Msg('FinishPresentOff');
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
  begin
    WizardForm.FinishedLabel.Caption := FinishText;
    WizardForm.AdjustLabelHeight(WizardForm.FinishedLabel);
    WizardForm.RunList.Top := WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(16);
  end;
end;

function InitializeUninstall: Boolean;
begin
  NotionDir := ResolveNotionDir;
  Result := WaitNotionQuit(UninstallSilent);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Old, New: AnsiString;
  Why, Err: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  try
    if not DirExists(NotionDir) then
      Exit;
    if not RemoveExtDir(ExtPath) then
      Log('could not remove ' + ExtPath);
    if DirExists(NotionDir + '\extensions') and not DirIsEmpty(NotionDir + '\extensions') then
    begin
      Log('other extensions remain; isChromeExtensionsEnabled is left on');
      Exit;
    end;
    if not LoadStringFromFile(StatePath, Old) then
      Exit;
    if not CheckState(Old, Why) then
    begin
      Log('state.json not edited: ' + Why);
      Exit;
    end;
    New := Old;
    if not RemovePrefMember(New, 'isChromeExtensionsEnabled') then
    begin
      Log('could not remove isChromeExtensionsEnabled');
      Exit;
    end;
    if New = Old then
      Exit;
    if not CheckState(New, Why) then
    begin
      Log('edited state.json did not verify: ' + Why);
      Exit;
    end;
    if not CommitState(Old, New, Err) then
      Log('could not update state.json: ' + Err);
  except
    Log('uninstall cleanup failed: ' + GetExceptionMessage);
  end;
end;

