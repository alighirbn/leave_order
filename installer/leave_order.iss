; ملف تثبيت «نظام الأوامر والإجازات» — يُبنى بـ Inno Setup 6:
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\leave_order.iss   ← الناتج dist\LeaveOrder_Setup.exe
; يثبّت بدون إنترنت: بايثون (من wheels) إن لم يوجد، ثم المكتبات من wheels، واختصار على سطح المكتب.
; data.json وsettings.json تُثبَّت مرة واحدة فقط (لا تُستبدل عند إعادة التثبيت ولا تُحذف عند الإزالة).

#define AppName "نظام الأوامر والإجازات"
#define AppVersion "1.0"

[Setup]
AppId={{5B7C2E1A-3D4F-4A8B-9C6E-1F2A3B4C5D6E}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=قسم محو الأمية والتعليم المسرع
DefaultDirName=C:\leave_order
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=LeaveOrder_Setup
SetupIconFile=..\web\app.ico
UninstallDisplayIcon={app}\web\app.ico
Compression=lzma2/normal
SolidCompression=no
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Tasks]
Name: "desktopicon"; Description: "اختصار على سطح المكتب"; GroupDescription: "اختصارات:"

[Files]
; البرنامج (بدون: سجل git، النماذج، النسخ الاحتياطية، الأرشيف، ملفات مؤقتة)
Source: "..\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; \
  Excludes: ".git\*,samples\*,backups\*,orders\*,dist\*,installer\*,__pycache__,*.pyc,install_log.txt,*.xlsx,CLAUDE.md,.gitignore,~$*,data.json,settings.json"
; البيانات: مرة واحدة فقط، ولا تُحذف عند إزالة البرنامج
Source: "..\data.json"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\settings.json"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\start.bat"; WorkingDir: "{app}"; IconFilename: "{app}\web\app.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\start.bat"; WorkingDir: "{app}"; IconFilename: "{app}\web\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\wheels\python-3.14.10-amd64.exe"; Parameters: "/quiet InstallAllUsers=0 PrependPath=1 Include_test=0"; \
  StatusMsg: "تثبيت بايثون... (دقيقة أو اثنتان)"; Check: NeedPython; Flags: waituntilterminated
Filename: "{code:PythonExe}"; Parameters: "-m pip install --no-index --find-links ""{app}\wheels"" -r ""{app}\requirements.txt"""; \
  WorkingDir: "{app}"; StatusMsg: "تثبيت المكتبات بدون إنترنت... (دقيقة أو اثنتان)"; Flags: runhidden waituntilterminated
Filename: "{app}\start.bat"; WorkingDir: "{app}"; Description: "تشغيل البرنامج الآن"; Flags: postinstall nowait skipifsilent shellexec

[UninstallDelete]
Type: filesandordirs; Name: "{app}\core\__pycache__"
Type: filesandordirs; Name: "{app}\tests\__pycache__"
Type: files; Name: "{app}\install_log.txt"

[Code]
{ مسار python.exe: من سجل ويندوز (للمستخدم ثم للجهاز)، وإلا المكان الافتراضي.
  لا نعتمد على «python» في PATH لأن ويندوز الجديد فيه اختصار وهمي يفتح متجر مايكروسوفت. }
function FindPython(): String;
var Dir: String;
begin
  Result := '';
  if RegQueryStringValue(HKCU, 'Software\Python\PythonCore\3.14\InstallPath', '', Dir) and FileExists(AddBackslash(Dir) + 'python.exe') then
    Result := AddBackslash(Dir) + 'python.exe'
  else if RegQueryStringValue(HKLM64, 'Software\Python\PythonCore\3.14\InstallPath', '', Dir) and FileExists(AddBackslash(Dir) + 'python.exe') then
    Result := AddBackslash(Dir) + 'python.exe'
  else if FileExists(ExpandConstant('{localappdata}\Programs\Python\Python314\python.exe')) then
    Result := ExpandConstant('{localappdata}\Programs\Python\Python314\python.exe');
end;

function NeedPython(): Boolean;
begin
  Result := FindPython() = '';
end;

function PythonExe(Param: String): String;
begin
  Result := FindPython();
  if Result = '' then
    Result := ExpandConstant('{localappdata}\Programs\Python\Python314\python.exe');
end;
