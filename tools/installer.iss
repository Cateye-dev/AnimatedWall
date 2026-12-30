; Установщик для Inno Setup 6.7 и новее. Собирает tools/build.py, версия приходит оттуда же: iscc /DVersion=1.0.0 installer.iss
; Ставится только для этого человека, права администратора не нужны.
; Обложка и логотип в tools/installer/ собираются скриптом tools/installer_art.py.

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
DisableWelcomePage=no
DisableDirPage=auto
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern dark hidebevels
WizardBackColor=#0f0d0b
WizardBackImageFile=installer\back-100.png,installer\back-150.png,installer\back-200.png
WizardImageFile=
WizardSmallImageFile=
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
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
en.WelcomeLabel1=[name/ver]
en.WelcomeLabel2=Turn any picture into live wallpaper offline in ~10 seconds — with 1-click export to Wallpaper Engine and Lively.
en.ClickNext=Installs for your user only, no administrator rights needed.
en.WizardSelectDir=Install location
en.SelectDirDesc=Where should [name] be installed?
en.SelectDirLabel3=[name] will be installed into this folder.
en.SelectDirBrowseLabel=Click Browse if you want to pick another folder.
en.WizardSelectTasks=Desktop shortcut
en.SelectTasksDesc=Want a quick way to open [name]?
en.SelectTasksLabel2=Choose below and click Install:
en.WizardInstalling=Installing
en.InstallingLabel=Hold on a few seconds while [name] installs...
en.FinishedHeadingLabel=All set!
en.FinishedLabelNoIcons=[name] is installed and ready.
en.FinishedLabel=[name] is installed and ready.
en.ClickFinish=Drop your first picture into the window and watch it come alive.
ru.WelcomeLabel1=[name/ver]
ru.WelcomeLabel2=Живые обои из любых картинок без интернета за ~10 секунд — с экспортом в Wallpaper Engine и Lively в один клик.
ru.ClickNext=Поставится только для тебя, права администратора не нужны.
ru.WizardSelectDir=Папка установки
ru.SelectDirDesc=Куда поставить [name]?
ru.SelectDirLabel3=Программа поставится в эту папку.
ru.SelectDirBrowseLabel=Если хочешь выбрать другую — нажми «Обзор».
ru.WizardSelectTasks=Ярлык на рабочем столе
ru.SelectTasksDesc=Нужен ли значок для быстрого запуска?
ru.SelectTasksLabel2=Отметь, если хочешь, и нажми «Установить»:
ru.WizardInstalling=Установка
ru.InstallingLabel=Подожди пару секунд, ставим [name]...
ru.FinishedHeadingLabel=Готово!
ru.FinishedLabelNoIcons=[name] установлена и готова к работе.
ru.FinishedLabel=[name] установлена и готова к работе.
ru.ClickFinish=Перетащи первую картинку в окно — и она оживёт сама.
de.WelcomeLabel1=[name/ver]
de.WelcomeLabel2=Live-Hintergründe aus jedem Bild, offline in ca. 10 Sekunden, mit 1-Klick-Export in Wallpaper Engine und Lively.
de.ClickNext=Wird nur für dein Konto installiert, keine Administratorrechte nötig.
de.WizardSelectDir=Installationsordner
de.SelectDirDesc=Wohin soll [name] installiert werden?
de.SelectDirLabel3=[name] wird in diesem Ordner installiert.
de.SelectDirBrowseLabel=Für einen anderen Ordner klicke auf „Durchsuchen“.
de.WizardSelectTasks=Desktop-Verknüpfung
de.SelectTasksDesc=Soll ein Symbol zum schnellen Starten angelegt werden?
de.SelectTasksLabel2=Bei Bedarf anhaken und auf „Installieren“ klicken:
de.WizardInstalling=Installation
de.InstallingLabel=Einen Moment Geduld, [name] wird installiert...
de.FinishedHeadingLabel=Fertig!
de.FinishedLabelNoIcons=[name] ist installiert und einsatzbereit.
de.FinishedLabel=[name] ist installiert und einsatzbereit.
de.ClickFinish=Ziehe das erste Bild ins Fenster, und es wird von selbst belebt.

[CustomMessages]
en.DeleteWalls=Delete the wallpapers you made in Animated Wall, too?%n%nThe ones already added to Lively and Wallpaper Engine will stay there.
ru.DeleteWalls=Удалить и обои, которые ты сделал в Animated Wall?%n%nТе, что уже добавлены в Lively и Wallpaper Engine, там и останутся.
de.DeleteWalls=Auch die in Animated Wall erstellten Hintergründe löschen?%n%nDie bereits zu Lively und Wallpaper Engine hinzugefügten bleiben dort erhalten.
en.StillOpen=Animated Wall is still open. Close it and press OK.
ru.StillOpen=Animated Wall ещё открыта. Закрой её и нажми «ОК».
de.StillOpen=Animated Wall ist noch geöffnet. Schließe das Programm und klicke auf „OK“.
en.InstallMeta=Windows 10/11 · 100% offline · MIT License
ru.InstallMeta=Windows 10/11 · Без интернета · Открытый код (MIT)
de.InstallMeta=Windows 10/11 · 100% offline · Open Source (MIT)

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; от прошлой версии не должно остаться лишних файлов
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licenses"

[Files]
Source: "..\dist\Animated Wall\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "installer\logo-100.png"; Flags: dontcopy noencryption
Source: "installer\logo-150.png"; Flags: dontcopy noencryption
Source: "installer\logo-200.png"; Flags: dontcopy noencryption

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
procedure PlaceLogo(Parent: TWinControl; LeftPos, TopPos, Size: Integer);
var
  Name: String;
  Img: TBitmapImage;
begin
  if Size >= 80 then
    Name := 'logo-200.png'
  else if Size >= 60 then
    Name := 'logo-150.png'
  else
    Name := 'logo-100.png';
  ExtractTemporaryFile(Name);
  Img := TBitmapImage.Create(WizardForm);
  Img.Parent := Parent;
  Img.Left := LeftPos;
  Img.Top := TopPos;
  Img.Width := Size;
  Img.Height := Size;
  Img.Stretch := True;
  Img.BackColor := clNone;
  Img.PngImage.LoadFromFile(ExpandConstant('{tmp}\') + Name);
end;

procedure InitializeWizard();
var
  LeftCol, TextW, LogoSize, Gap: Integer;
  Meta: TNewStaticText;
begin
  WizardForm.WizardBitmapImage.Visible := False;
  WizardForm.WizardBitmapImage2.Visible := False;

  LeftCol := ScaleX(30);
  LogoSize := ScaleX(48);
  TextW := (WizardForm.WelcomePage.ClientWidth * 54) div 100;
  Gap := ScaleY(14);

  { Первый экран: логотип и текст слева, на тёмной части обложки }
  PlaceLogo(WizardForm.WelcomePage, LeftCol, ScaleY(30), LogoSize);

  WizardForm.WelcomeLabel1.Left := LeftCol;
  WizardForm.WelcomeLabel1.Top := ScaleY(30) + LogoSize + ScaleY(16);
  WizardForm.WelcomeLabel1.Width := TextW;
  WizardForm.WelcomeLabel1.Font.Size := 16;
  WizardForm.WelcomeLabel1.StyleElements := WizardForm.WelcomeLabel1.StyleElements - [seFont];
  WizardForm.WelcomeLabel1.Font.Color := $00DAE8F1; { #f1e8da }

  WizardForm.WelcomeLabel2.Left := LeftCol;
  WizardForm.WelcomeLabel2.Top := WizardForm.WelcomeLabel1.Top + WizardForm.WelcomeLabel1.Height + Gap;
  WizardForm.WelcomeLabel2.Width := TextW;
  WizardForm.WelcomeLabel2.Height := ScaleY(120);
  WizardForm.WelcomeLabel2.StyleElements := WizardForm.WelcomeLabel2.StyleElements - [seFont];
  WizardForm.WelcomeLabel2.Font.Color := $00B0C3CF; { тёплый приглушённый текст }

  Meta := TNewStaticText.Create(WizardForm);
  Meta.Parent := WizardForm.WelcomePage;
  Meta.Left := LeftCol;
  Meta.Top := WizardForm.WelcomePage.ClientHeight - ScaleY(30);
  Meta.Width := TextW;
  Meta.Caption := CustomMessage('InstallMeta');
  Meta.Font.Size := 8;
  Meta.StyleElements := Meta.StyleElements - [seFont];
  Meta.Font.Color := $009CC8E3; { #e3c89c }

  { Финальный экран в той же композиции }
  PlaceLogo(WizardForm.FinishedPage, LeftCol, ScaleY(30), LogoSize);

  WizardForm.FinishedHeadingLabel.Left := LeftCol;
  WizardForm.FinishedHeadingLabel.Top := ScaleY(30) + LogoSize + ScaleY(16);
  WizardForm.FinishedHeadingLabel.Width := TextW;
  WizardForm.FinishedHeadingLabel.Font.Size := 16;
  WizardForm.FinishedHeadingLabel.StyleElements := WizardForm.FinishedHeadingLabel.StyleElements - [seFont];
  WizardForm.FinishedHeadingLabel.Font.Color := $00DAE8F1; { #f1e8da }

  WizardForm.FinishedLabel.Left := LeftCol;
  WizardForm.FinishedLabel.Top := WizardForm.FinishedHeadingLabel.Top + WizardForm.FinishedHeadingLabel.Height + Gap;
  WizardForm.FinishedLabel.Width := TextW;
  WizardForm.FinishedLabel.AutoSize := True;
  WizardForm.FinishedLabel.StyleElements := WizardForm.FinishedLabel.StyleElements - [seFont];
  WizardForm.FinishedLabel.Font.Color := $00B0C3CF;

  WizardForm.RunList.Left := LeftCol;
  WizardForm.RunList.Width := ScaleX(245);

  { Внутренние страницы: держим подписи в тёмной левой зоне, чтобы текст не заходил на луну }
  WizardForm.PageNameLabel.Width := TextW;
  WizardForm.PageNameLabel.StyleElements := WizardForm.PageNameLabel.StyleElements - [seFont];
  WizardForm.PageNameLabel.Font.Color := $00DAE8F1;

  WizardForm.PageDescriptionLabel.Width := TextW;
  WizardForm.PageDescriptionLabel.StyleElements := WizardForm.PageDescriptionLabel.StyleElements - [seFont];
  WizardForm.PageDescriptionLabel.Font.Color := $0097AAB7; { #b7aa97 }

  WizardForm.SelectDirLabel.Width := TextW;
  WizardForm.SelectDirBrowseLabel.Width := TextW;
  WizardForm.SelectTasksLabel.Width := TextW;
  WizardForm.TasksList.Width := TextW;
  WizardForm.StatusLabel.Width := TextW;
  WizardForm.FilenameLabel.Width := TextW;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  { Без страницы Ready кнопка на экране задач сразу запускает установку — подписываем её честно }
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)
  else if (CurPageID = wpWelcome) or (CurPageID = wpSelectDir) then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonNext);

  if CurPageID = wpFinished then
  begin
    WizardForm.RunList.Top := WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(20);
    WizardForm.RunList.Height := ScaleY(40);
    WizardForm.RunList.Invalidate;
  end;
end;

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
