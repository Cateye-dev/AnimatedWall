; Установщик для Inno Setup 6.3 и новее. Собирает tools/build.py, версия приходит оттуда же: iscc /DVersion=1.0.0 installer.iss
; Ставится только для этого человека, права администратора не нужны.

#ifndef Version
  #error Запускай через tools/build.py
#endif

[Setup]
AppId={{A678CB1F-51E4-4F4B-B341-11B157F87F89}
AppName=Animated Wall
AppVersion={#Version}
AppVerName=Animated Wall {#Version}
AppPublisher=Cateye-dev
AppPublisherURL=https://github.com/Cateye-dev/AnimatedWall
AppSupportURL=https://github.com/Cateye-dev/AnimatedWall/issues
AppUpdatesURL=https://github.com/Cateye-dev/AnimatedWall/releases
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Animated Wall
DisableDirPage=auto
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=..\animated_wall\window\icon.ico
UninstallDisplayIcon={app}\Animated Wall.exe
UninstallDisplayName=Animated Wall
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
OutputDir=..\dist
OutputBaseFilename=AnimatedWall-{#Version}-setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
en.DeleteWalls=Delete the wallpapers you made in Animated Wall, too?%n%nThe ones already added to Lively and Wallpaper Engine will stay there.
ru.DeleteWalls=Удалить и обои, которые ты сделал в Animated Wall?%n%nТе, что уже добавлены в Lively и Wallpaper Engine, там и останутся.
en.StillOpen=Animated Wall is still open. Close it and press OK.
ru.StillOpen=Animated Wall ещё открыта. Закрой её и нажми «ОК».

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; от прошлой версии не должно остаться лишних файлов
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licenses"

[Files]
Source: "..\dist\Animated Wall\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Animated Wall"; Filename: "{app}\Animated Wall.exe"; AppUserModelID: "AnimatedWall"
Name: "{autodesktop}\Animated Wall"; Filename: "{app}\Animated Wall.exe"; AppUserModelID: "AnimatedWall"; Tasks: desktopicon

[Run]
Filename: "{app}\Animated Wall.exe"; Description: "{cm:LaunchProgram,Animated Wall}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; то, что WebView2 хранил для окна, вчерашние ответы собраний и журнал: без программы они не нужны
Type: filesandordirs; Name: "{localappdata}\Animated Wall\window"
Type: filesandordirs; Name: "{localappdata}\Animated Wall\find"
Type: files; Name: "{localappdata}\Animated Wall\log.txt*"

[Code]
function InitializeUninstall(): Boolean;
begin
  // пока программа открыта, её файлы заняты, и половина осталась бы на диске. Имя то же, что в animated_wall/single.py
  Result := True;
  while Result and CheckForMutexes('AnimatedWall') do
    Result := SuppressibleMsgBox(CustomMessage('StillOpen'), mbError, MB_OKCANCEL, IDCANCEL) = IDOK;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Home: String;
begin
  Home := ExpandConstant('{localappdata}\Animated Wall');
  if (Step = usPostUninstall) and DirExists(Home + '\walls') and not UninstallSilent then
    if MsgBox(CustomMessage('DeleteWalls'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      // только своё: если человек положил рядом что-то ещё, оно останется
      DelTree(Home + '\walls', True, True, True);
      DelTree(Home + '\draft', True, True, True);
      DelTree(Home + '\trash', True, True, True);
      DeleteFile(Home + '\settings.json');
      RemoveDir(Home);
    end;
end;
