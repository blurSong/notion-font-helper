; Notion Font Helper installer (Inno Setup 7). All logic is Inno Pascal Script: no PowerShell, no helper executables.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{B1A4A6F5-3C8D-4EAB-93E7-EA43DAC63E1C}
AppName=Notion Font Helper
AppVersion={#AppVersion}
AppPublisher=blurSong
AppPublisherURL=https://github.com/blurSong/notion-font-helper
AppSupportURL=https://github.com/blurSong/notion-font-helper
AppUpdatesURL=https://github.com/blurSong/notion-font-helper/releases
VersionInfoVersion={#AppVersion}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Notion Font Helper
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=no
CloseApplications=no
WizardStyle=modern
SetupIconFile=icon.ico
WizardSmallImageFile=..\extension\icons\icon128.png
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
OutputBaseFilename=NotionFontHelper-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
#ifdef UninstallInTest
Uninstallable=yes
#else
Uninstallable=not IsTestMode
#endif
CreateUninstallRegKey=not IsTestMode

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Files]
Source: "..\extension\*"; DestDir: "{code:ExtDir}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Run]
Filename: "{localappdata}\Programs\Notion\Notion.exe"; Description: "{cm:OpenNotion}"; Flags: postinstall nowait skipifsilent; Check: CanLaunchNotion

[CustomMessages]
english.OptCaption=Debug menu
english.OptDesc=On a first install, Notion's extension feature is turned on from its Debug menu.
english.OptSub=Notion hides its Debug menu by default. A first install needs it to tick Extensions Enabled; once that is done, you can run this installer again and clear this option to hide the menu.
english.OptCheck=Show Notion's Debug menu
english.NotionRunning=Notion is running. Fully quit Notion from its tray icon, then click Retry.
english.NotionRunningErr=Notion is running. Fully quit Notion and try again.
english.DirMissing=Notion's data folder (%%APPDATA%%\Notion) was not found. Install Notion Desktop, open it once, then run this installer again.
english.StateBad=Cannot read Notion's state.json (%1). Nothing was changed.
english.FinishBlobOn=Notion Font Helper is installed. One last step in Notion:%n%n1. Open Notion and press Alt to show the menu bar%n2. Debug → tick Extensions Enabled%n3. Fully quit Notion from its tray icon, then open it again%n%nThen open the settings from Alt → View → Extensions → Notion Font Helper.
english.FinishBlobOff=Notion Font Helper is installed, but Notion's Extensions Enabled switch is still off, so the extension will not load yet.%n%nRun this installer again with "Show Notion's Debug menu" ticked, then tick Extensions Enabled in Notion's Debug menu.
english.FinishPresentOn=Notion Font Helper is installed and takes effect when Notion starts. Open the settings from Alt → View → Extensions → Notion Font Helper.%n%nIf the View menu has no Extensions: tick Extensions Enabled in the Debug menu, then fully quit and reopen Notion.
english.FinishPresentOff=Notion Font Helper is installed and takes effect when Notion starts. Open the settings from Alt → View → Extensions → Notion Font Helper.%n%nIf the View menu has no Extensions: run this installer again with "Show Notion's Debug menu" ticked, then tick Extensions Enabled in the Debug menu.
english.OpenNotion=Open Notion
chinesesimplified.OptCaption=Debug 菜单
chinesesimplified.OptDesc=首次安装时，需要在 Notion 的 Debug 菜单里打开扩展功能。
chinesesimplified.OptSub=Notion 默认隐藏 Debug 菜单。首次安装需要显示它，以便勾选 Extensions Enabled；勾选完成后，可以重新运行安装程序取消此项，把菜单藏起来。
chinesesimplified.OptCheck=显示 Notion 的 Debug 菜单
chinesesimplified.NotionRunning=Notion 正在运行。请从任务栏托盘图标完全退出 Notion，然后点「重试」。
chinesesimplified.NotionRunningErr=Notion 正在运行。请完全退出 Notion 后再试。
chinesesimplified.DirMissing=未找到 Notion 的数据目录（%%APPDATA%%\Notion）。请先安装 Notion 桌面版并至少打开一次，然后再运行安装程序。
chinesesimplified.StateBad=无法读取 Notion 的 state.json（%1）。没有做任何修改。
chinesesimplified.FinishBlobOn=Notion Font Helper 已安装。还差最后一步，需要在 Notion 里完成：%n%n1. 打开 Notion，按 Alt 调出菜单栏%n2. 选择 Debug → 勾选 Extensions Enabled%n3. 从任务栏托盘图标完全退出 Notion，再重新打开%n%n之后按 Alt → 视图 → Extensions → Notion Font Helper 打开设置。
chinesesimplified.FinishBlobOff=Notion Font Helper 已安装，但 Notion 的 Extensions Enabled 开关还没打开，扩展暂时不会加载。%n%n请重新运行安装程序并勾选「显示 Notion 的 Debug 菜单」，然后在 Notion 的 Debug 菜单里勾选 Extensions Enabled。
chinesesimplified.FinishPresentOn=Notion Font Helper 已安装，打开 Notion 后生效。按 Alt → 视图 → Extensions → Notion Font Helper 打开设置。%n%n如果「视图」菜单里没有 Extensions：在 Debug 菜单里勾选 Extensions Enabled，然后完全退出并重新打开 Notion。
chinesesimplified.FinishPresentOff=Notion Font Helper 已安装，打开 Notion 后生效。按 Alt → 视图 → Extensions → Notion Font Helper 打开设置。%n%n如果「视图」菜单里没有 Extensions：重新运行安装程序并勾选「显示 Notion 的 Debug 菜单」，再在 Debug 菜单里勾选 Extensions Enabled。
chinesesimplified.OpenNotion=打开 Notion

[Code]
#include "nfh-code.iss"
