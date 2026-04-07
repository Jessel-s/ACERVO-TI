[Setup]
; Configurações Gerais do Instalador
AppName=Acervo TI
AppVersion=1.0
AppPublisher=Seu Nome ou Sua Empresa
DefaultDirName={autopf}\AcervoTI
DefaultGroupName=Acervo TI
OutputDir=C:\DESENVOLVIMENTO\gestao_ativos_web\InstaladorFinal
OutputBaseFilename=Instalar_AcervoTI
Compression=lzma
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible

[Dirs]
; Dá permissão para o sistema criar o banco de dados e logs na pasta de instalação
Name: "{app}"; Permissions: users-modify

[Tasks]
; Opção para criar atalho na área de trabalho
Name: "desktopicon"; Description: "Criar um atalho na Área de Trabalho"; GroupDescription: "Ícones Adicionais:"

[Files]
; Puxa TODOS os arquivos blindados da pasta gerada pelo PyInstaller
Source: "C:\DESENVOLVIMENTO\gestao_ativos_web\blindado\dist\AcervoTI\AcervoTI.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "C:\DESENVOLVIMENTO\gestao_ativos_web\blindado\dist\AcervoTI\*"; DestDir: "{app}"; Excludes: "*.db, *.key, .sys_init"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Cria os atalhos no Menu Iniciar e na Área de Trabalho
Name: "{group}\Acervo TI"; Filename: "{app}\AcervoTI.exe"
Name: "{group}\Desinstalar Acervo TI"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Acervo TI"; Filename: "{app}\AcervoTI.exe"; Tasks: desktopicon

[Run]
; Inicia o sistema automaticamente após a instalação
Filename: "{app}\AcervoTI.exe"; Description: "Iniciar o Acervo TI agora"; Flags: nowait postinstall skipifsilent
