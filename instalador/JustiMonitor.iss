; Instalador do JustiMonitor (Inno Setup 6): avancar, avancar, concluir.
; Compilado por ferramentas\Publicar-Versao.ps1:
;   ISCC /DVersao=1.2.0 /DSha256=<do JustiMonitor.exe> /DTermo=<termo.txt> /DSaida=<pasta> JustiMonitor.iss
;
; O programa nao vai dentro: e baixado da Release do GitHub e so e aceito se o
; SHA-256 for o gravado aqui. Instala por usuario, sem administrador (so o
; agente de tela pede). O termo sai do proprio programa, para nao haver dois
; textos. Instalacao silenciosa e recusada: ninguem instala sem ver o termo.
#ifndef Versao
  #error Informe /DVersao
#endif
#ifndef Sha256
  #error Informe /DSha256
#endif
#ifndef Url
  #define Url "https://github.com/nihause/justimonitor/releases/download/v" + Versao + "/JustiMonitor.exe"
#endif

[Setup]
AppId={{B7C1E0D4-52A9-4F0B-9E57-6A1D3C8F2E40}
AppName=JustiMonitor
AppVersion={#Versao}
AppVerName=JustiMonitor {#Versao}
AppPublisher=RODSOFT
AppPublisherURL=https://rodsoft.com.br
AppSupportURL=https://rodsoft.com.br/suporte.php
VersionInfoVersion={#Versao}
VersionInfoCompany=RODSOFT
VersionInfoDescription=Instalador do JustiMonitor
DefaultDirName={localappdata}\JustiMonitor
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#Termo}
OutputDir={#Saida}
OutputBaseFilename=JustiMonitor-Instalador
SetupIconFile=rodsoft.ico
UninstallDisplayName=JustiMonitor
UninstallDisplayIcon={app}\JustiMonitor.exe
Compression=lzma2
WizardStyle=modern
ShowLanguageDialog=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
pt.WizardLicense=Termo de ciência
pt.LicenseLabel=Leia o termo antes de continuar.
pt.LicenseLabel3=Este computador passará a ser monitorado como descrito abaixo. Sem o aceite, nada é instalado.
pt.LicenseAccepted=Estou &ciente e de acordo
pt.LicenseNotAccepted=&Não concordo

[Files]
Source: "{tmp}\JustiMonitor.exe"; DestDir: "{app}"; Flags: external ignoreversion; ExternalSize: 35000000

[Icons]
Name: "{userprograms}\JustiMonitor"; Filename: "{app}\JustiMonitor.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\JustiMonitor.exe"; Description: "Abrir o JustiMonitor"; Flags: postinstall nowait skipifsilent; Check: FoiRegistrado

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM JustiMonitor.exe"; Flags: runhidden waituntilterminated; RunOnceId: "fecha"

[UninstallDelete]
Type: files; Name: "{app}\JustiMonitor.exe"
Type: files; Name: "{app}\JustiMonitor.exe.anterior"
Type: files; Name: "{app}\JustiMonitor.exe.novo"
Type: files; Name: "{app}\atualizar.cmd"
Type: dirifempty; Name: "{app}"

[Code]
const
  ChaveRun = 'Software\Microsoft\Windows\CurrentVersion\Run';
var
  PaginaCodigo: TInputQueryWizardPage;
  PaginaDownload: TDownloadWizardPage;
  CodigoDoArquivo, Resultado: String;
  Registrado: Boolean;

function CodigoValido(S: String): Boolean;
var
  I: Integer;
begin
  Result := Length(S) = 32;
  for I := 1 to Length(S) do
    if Pos(S[I], '0123456789abcdef') = 0 then
      Result := False;
end;

{ O link do painel entrega o arquivo ja com o codigo no nome. }
function CodigoNoNome: String;
var
  Nome: String;
  I: Integer;
begin
  Result := '';
  Nome := Lowercase(ExtractFileName(ExpandConstant('{srcexe}')));
  for I := 1 to Length(Nome) - 31 do
    if CodigoValido(Copy(Nome, I, 32)) then
    begin
      Result := Copy(Nome, I, 32);
      Exit;
    end;
end;

function Codigo: String;
begin
  Result := CodigoDoArquivo;
  if Result = '' then
    Result := Lowercase(Trim(PaginaCodigo.Values[0]));
end;

function FoiRegistrado: Boolean;
begin
  Result := Registrado;
end;

function InitializeSetup: Boolean;
begin
  Result := not WizardSilent;
end;

procedure InitializeWizard;
begin
  CodigoDoArquivo := CodigoNoNome;
  PaginaCodigo := CreateInputQueryPage(wpLicense, 'Código de instalação',
    'Este código liga o computador à pessoa que vai usá-lo.',
    'Cole o código que o administrador do escritório enviou. Ele vale uma instalação, por 24 horas.');
  PaginaCodigo.Add('Código:', False);
  PaginaDownload := CreateDownloadPage('Baixando o JustiMonitor', 'Aguarde, o programa está sendo baixado e conferido.', nil);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = PaginaCodigo.ID) and (CodigoDoArquivo <> '');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = PaginaCodigo.ID) and not CodigoValido(Codigo) then
  begin
    MsgBox('O código tem 32 letras e números. Copie de novo o que o administrador enviou.', mbError, MB_OK);
    Result := False;
  end
  else if CurPageID = wpReady then
  begin
    PaginaDownload.Clear;
    PaginaDownload.Add('{#Url}', 'JustiMonitor.exe', '{#Sha256}');
    PaginaDownload.Show;
    try
      try
        PaginaDownload.Download;
      except
        if not PaginaDownload.AbortedByUser then
          MsgBox('Não foi possível baixar o programa. Confira a internet e clique em Instalar de novo.' + #13#10#13#10 +
                 GetExceptionMessage, mbError, MB_OK);
        Result := False;
      end;
    finally
      PaginaDownload.Hide;
    end;
  end;
end;

{ Fecha a versao aberta para trocar o arquivo. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM JustiMonitor.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Sleep(1000);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  R: Integer;
  Arquivo: String;
  Texto: AnsiString;
begin
  if CurStep <> ssPostInstall then
    Exit;
  WizardForm.StatusLabel.Caption := 'Ligando este computador ao painel...';
  Arquivo := ExpandConstant('{tmp}\resultado.txt');
  Registrado := Exec(ExpandConstant('{app}\JustiMonitor.exe'),
    '--registrar ' + Codigo + ' --termo-aceito --resultado "' + Arquivo + '"',
    '', SW_SHOW, ewWaitUntilTerminated, R) and (R = 0);
  Texto := '';
  LoadStringFromFile(Arquivo, Texto);
  Resultado := String(Texto);
  if Registrado then
    RegWriteStringValue(HKCU, ChaveRun, 'JustiMonitor', '"' + ExpandConstant('{app}\JustiMonitor.exe') + '"')
  else
    MsgBox('O computador não foi ligado ao painel.' + #13#10#13#10 + Resultado, mbError, MB_OK);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID <> wpFinished then
    Exit;
  if Registrado then
    WizardForm.FinishedLabel.Caption := 'O JustiMonitor foi instalado.' + #13#10#13#10 + Resultado + #13#10#13#10 +
      'O ícone fica ao lado do relógio e o programa abre junto com o Windows.'
  else
    WizardForm.FinishedLabel.Caption := 'A instalação não terminou. Peça um código novo ao administrador e abra este instalador outra vez.';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKCU, ChaveRun, 'JustiMonitor');
end;
