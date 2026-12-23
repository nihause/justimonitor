# JustiMonitor, instrucoes para o agente

Monitoramento transparente de uso das maquinas do escritorio + suporte remoto.
Agente Python na bandeja + camada de tela/controle via MeshCentral + tela de
administracao no JustiSOFT. Leia este arquivo antes de mexer; ele tem o que
quebra em silencio e as convencoes que combinamos.

## O que o sistema e (visao geral)

Duas camadas, amarradas pela tabela `MONITOR_MAQUINA` do Firebird:

1. **Producao e jornada, agente Python (este projeto).** Amostra a janela ativa,
   agrega em blocos, grava num spool JSONL local e sobe para o Firebird. NAO
   captura teclas, NAO le conteudo de tela, NAO tira screenshot. Essa limitacao
   e proposital (keylogger/print e o que torna o monitoramento ilegal e
   imprestavel como prova trabalhista).
2. **Tela ao vivo e controle remoto, MeshCentral self-hosted.** Nao e feito em
   Python, e por isso: streaming de video e injecao de input de baixa latencia
   e projeto de meses e sai lento/inseguro se feito a mao. Ver
   `docs/Fase1-MeshCentral.md`. A tela `tMonitorRemoto` no JustiSOFT lista as
   maquinas e abre a sessao do MeshCentral por link direto, registrando cada
   acesso em `MONITOR_ACESSO_REMOTO`.

## Ambiente

- Python **3.12 64 bits**. O `fbclient.dll` do `C:\Windows\System32` e 64 bits;
  o do JustiSOFT e 32 bits e NAO serve ao Python.
- Pacotes: `pywin32`, `fdb`, `pystray`, `pillow`.
  `python -m pip install pywin32 fdb pystray pillow`
- Rodar em desenvolvimento: `python -m justimonitor` (ou `pythonw -m justimonitor`
  para nao abrir console).

## Build do executavel

PyInstaller, arquivo unico, sem console:

```
python -m PyInstaller --noconfirm JustiMonitor.spec
```

Saida em `dist\JustiMonitor.exe`. `build/`, `dist/` e `__pycache__/` ficam FORA
do git (ver `.gitignore`). Nao commite esses artefatos.

## Banco de dados (Firebird)

- **Firebird dialeto 1.** Nada de `CAST(x AS DATE)` nem `CURRENT_DATE`. Para
  faixa de dia use `campo >= :INI and campo < :FIM` com `TIMESTAMP`
  (`AsDateTime`), ou literais `'yyyy-mm-dd hh:nn:ss'`. `CURRENT_TIMESTAMP` e OK.
- **Sao DOIS bancos** (local e servidor). Toda migracao vai nos DOIS, como todo
  DDL do JustiSOFT.
- O agente NAO precisa de conexao configurada: ele le e decodifica a conexao que
  o JustiSOFT ja tem na maquina (`C:\JustiSOFT\ini\banco_principal.ini`, linha
  `JSBC1:`, reimplementada em `ler_conexao.py`). So preencha `[Banco]` no
  `C:\JustiSOFT\monitor\justimonitor.ini` para forcar outra conexao.

### Tabelas do monitoramento

Criadas por migracoes no repo do JustiSOFT (`JustiSOFT - Fontes/sql/migracoes/`):

- `2026_10_12_monitor_atividade.sql`: `MONITOR_MAQUINA`, `MONITOR_ATIVIDADE`,
  `MONITOR_SESSAO`.
- `2026_10_21_monitor_acesso_remoto.sql`: colunas `DS_MESH_NODEID` /
  `DS_MESH_GRUPO` em `MONITOR_MAQUINA` e a tabela `MONITOR_ACESSO_REMOTO`.

A mesma DDL tambem roda sozinha no startup do JustiSOFT, em
`GarantirCamposCriticosBanco` (uDM.pas). **Ao adicionar DDL la, incremente
`VERSAO_SCHEMA_ESPERADA` no mesmo commit**, senao a varredura e pulada e o campo
novo nunca e criado em base existente.

## Transparencia (regra de ouro, nao negociavel)

Este sistema so se sustenta juridicamente se for transparente. Ao mexer, preserve:

- icone fixo na bandeja;
- termo de ciencia no primeiro uso, **por usuario do Windows** (flag
  `C:\JustiSOFT\monitor\ciencia_aceita_<usuario>.flag` + coluna
  `MONITOR_MAQUINA.CIENCIA_ACEITA`). Cada usuario da mesma maquina aceita por si;
- o termo cobre tambem a visualizacao de tela e o controle remoto de suporte;
- aviso em tempo real quando a tela esta sendo vista/controlada: fica na **barra
  de sessao do MeshCentral** (ligada no grupo de dispositivos, Fase 1), nao no
  agente;
- cada acesso remoto gravado em `MONITOR_ACESSO_REMOTO` (quem, quando, tipo,
  motivo). Sem registro, a tela do JustiSOFT nao abre o acesso.

Nunca adicione keylogger, captura de tela/print no agente, nem acesso remoto
oculto. Se pedirem, explique por que quebra a validade como prova e pare.

## Arquitetura do agente

```
captura.py     amostra a janela ativa (GetForegroundWindow + GetLastInputInfo)
agente.py      agrega amostras em blocos e dispara o envio
spool.py       buffer .jsonl por dia (C:\JustiSOFT\monitor\spool) + offset
banco.py       grava no Firebird via fdb (driver 64 bits)
ler_conexao.py decodifica a conexao do banco_principal.ini do JustiSOFT
sessao_win.py  janela oculta p/ bloqueio/desbloqueio (WM_WTSSESSION_CHANGE)
relatorio.py   HTML do dia para o proprio funcionario (banco, fallback spool)
app.py         bandeja (pystray), termo de ciencia, visao do dia
config.py      le C:\JustiSOFT\monitor\justimonitor.ini
```

O spool resolve queda de rede/banco: o bloco vai pro `.jsonl` do dia na hora; o
envio sobe o que consegue e grava um offset. Banco fora do ar nao perde nada.

## Git

- **Repositorio unico (monorepo)** em `C:\# GIT\Todas-as-Fontes`. JustiMonitor,
  JustiSOFT e os demais `- Fontes` sao pastas do MESMO repo, nao repos
  separados. Remoto: `https://github.com/nihause/Todas-as-Fontes.git`.
- Para "um commit por projeto", faca `git add` so dos caminhos daquele projeto e
  commits separados; nao e um repo por pasta.
- Commit em portugues, sem acento no assunto (o historico segue esse padrao).
- Push por HTTPS precisa de credencial do GitHub na maquina (git credential
  manager ou `gh auth login`); em ambiente sem isso, o push pede usuario/senha e
  falha. Deixe o push para a maquina que tem a credencial.

## JustiSOFT (o outro lado)

A tela de administracao e `tMonitorRemoto` (uMonitorRemoto.pas/.dfm no repo do
JustiSOFT). Convencoes de la, resumidas (ver `JustiSOFT - Fontes/CLAUDE.md`):

- Delphi, Firebird dialeto 1, dbExpress (`TSQLConnection`/`TSQLQuery`/
  `TClientDataSet`). Tela herda de `TJustiForm`; mensagem por `AvisoMessageBox`;
  PK nova por `uGeradorChaves` (MAX+1 com retry), nao generator direto.
- **Compilar: o Studio nesta maquina e a versao 37.0**, nao a 20.0 que o
  `CLAUDE.md` do JustiSOFT ainda cita. Use
  `C:\Program Files (x86)\Embarcadero\Studio\37.0\bin\rsvars.bat` e
  `msbuild justiSOFT.dproj /t:Build /p:Config=Debug /p:DCC_ExeOutput=<pasta_temp>`
  (o `DCC_ExeOutput` nao e opcional: a saida padrao e `C:\JustiSOFT\justiSOFT.exe`,
  que costuma estar em uso).
- Antes de commitar tela nova, rode `Validar-DFM.ps1` (o compilador nao valida
  o .dfm contra o .pas; rename so num lado estoura em runtime).
- Tela nova precisa estar registrada em: `uses` + dispatch de `AbrirTelaPorNome`
  (uPrincipal.pas), lista de `uTelas.pas`, e `DCCReference`/`contains` do
  `.dpr`/`.dproj`.

## Config do MeshCentral (usado pela tela do JustiSOFT)

URL do servidor em `C:\JustiSOFT\ini\monitor.ini`, secao `[MeshCentral]`,
chave `UrlBase` (ex.: `https://192.168.0.10`). O node de cada maquina vai em
`MONITOR_MAQUINA.DS_MESH_NODEID`, cadastrado na propria tela `tMonitorRemoto`.
