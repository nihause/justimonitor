# JustiMonitor

Monitoramento **transparente** de uso das maquinas do escritorio, em Python.
Agente na bandeja do sistema que registra qual aplicativo esta ativo e por
quanto tempo, grava um spool local e sobe para o Firebird do JustiSOFT.

## O que registra (e o que nao registra)

Registra, enquanto a maquina esta em uso:

- processo e titulo da janela em primeiro plano;
- tempo acumulado em cada aplicativo;
- periodos ociosos (sem mouse/teclado alem do limite);
- jornada: inicio/fim do agente, logon, logoff, bloqueio e desbloqueio de tela.

O agente de atividade registra metadados da janela e do tempo de uso. O
compartilhamento de tela ? uma sess?o separada, iniciada pelo funcion?rio.

## Tela ao vivo no Windows e no Linux

O funcion?rio abre **Tela ao vivo**, escolhe o que compartilhar no navegador
e envia o convite de uso ?nico ? pessoa que vai assistir. A sess?o pode ser
encerrada por qualquer um dos participantes. O v?deo segue por WebRTC entre
os navegadores, sem ?udio nem grava??o pelo JustiMonitor.

O servidor de sinaliza??o roda em Windows ou Linux com Python 3.12:

```sh
python -m justimonitor.ao_vivo --porta 8765
```

Para testar no mesmo computador, abra `http://127.0.0.1:8765` e use duas abas.
Para duas esta??es, publique o servi?o em um endere?o dedicado na rede interna
com HTTPS. O processo Python escuta apenas em loopback. Exemplo com Caddy
no mesmo servidor, usando porta 8443 para permitir coexist?ncia com o MeshCentral:

```caddyfile
tela.escritorio.interno:8443 {
    tls internal
    reverse_proxy 127.0.0.1:8765
}
```

Aponte o DNS interno ao servidor, libere a porta no firewall para a rede do
escrit?rio e distribua a CA interna do Caddy ?s esta??es como confi?vel.
Use Chrome ou Edge desktop com captura de tela dispon?vel. No Linux Wayland,
a sele??o de tela depende de PipeWire e do portal de captura do ambiente
gr?fico. A conex?o de v?deo precisa de comunica??o direta entre as esta??es.
Esta configura??o atende a rede interna e n?o inclui relay TURN.

No arquivo `justimonitor.ini` de cada esta??o, preencha:

```ini
[AoVivo]
UrlBase = https://tela.escritorio.interno:8443/
```

1. O funcion?rio clica em **Compartilhar minha tela** e escolhe a tela ou janela.
2. Ele envia o convite diretamente ? pessoa autorizada. O link funciona como
   chave de acesso para um ?nico visualizador e expira em cinco minutos se
   ningu?m concluir a conex?o.
3. Quem recebe clica em **Abrir transmiss?o**. **Encerrar sess?o** termina
   a conex?o nas duas pontas.

Servidor restrito ? rede interna e convites em mem?ria. O compartilhamento
por convite n?o identifica o visualizador no Firebird. O acesso auditado pelo
painel do JustiSOFT e o controle de mouse e teclado continuam dispon?veis pelo
MeshCentral conforme a implanta??o do escrit?rio.

Refer?ncias: [W3C Screen Capture](https://www.w3.org/TR/screen-capture/),
[WebRTC](https://webrtc.org/getting-started/peer-connections) e
[Caddy TLS](https://caddyserver.com/docs/caddyfile/directives/tls).

## Central de computadores (administrador)

`python -m justimonitor.central` lista os computadores e abre a tela ou o
controle pelo botao direito. Arquitetura, instalacao, limitacoes e o que falta
testar: [Central de computadores](docs/Central-de-computadores.md).

## Suporte remoto pelo MeshCentral

O painel de suporte do JustiSOFT segue integrado ao MeshCentral.
Veja [Fase 1, MeshCentral](docs/Fase1-MeshCentral.md) para o servi?o existente.
Para Linux Wayland, use **Tela ao vivo** para visualiza??o.

Transparencia embutida:

- icone fixo na bandeja (o funcionario ve que esta ativo);
- termo de ciencia exibido no primeiro uso, **por usuario do Windows** (cada
  usuario da maquina aceita por si); sem o aceite, a captura nao inicia. O aceite
  e gravado em `MONITOR_MAQUINA.CIENCIA_ACEITA`, nao so num flag local;
- termo cobre tambem a visualizacao de tela e o controle remoto de suporte;
- menu "Ver o que esta sendo registrado hoje".

## Arquitetura

```
captura.py   seleciona o backend Windows ou Linux X11
agente.py    agrega amostras em blocos e dispara o envio
spool.py     buffer .jsonl por dia (C:\JustiSOFT\monitor\spool) + offset
banco.py     grava no Firebird via fdb (driver 64 bits)
sessao_win.py  janela oculta p/ bloqueio/desbloqueio (WM_WTSSESSION_CHANGE)
app.py       bandeja no Windows, janela no Linux, termo e relat?rio
config.py    diret?rio de estado e configura??o por plataforma
ao_vivo.py   sinaliza??o do compartilhamento WebRTC
```

O spool resolve a queda de rede/banco: cada bloco vai para o `.jsonl` do dia na
hora; o envio periodico sobe o que conseguir e grava um offset. Se o banco
estiver fora, nada se perde, sobe no proximo ciclo.

## Agente no Linux

No Debian/Ubuntu, instale Python 3 com Tk, ambiente virtual e a biblioteca
cliente do Firebird (`python3-tk`, `python3-venv` e `libfbclient2`).
Na pasta do projeto, execute como o usu?rio da sess?o gr?fica:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m justimonitor
```

O agente abre uma janela com **Tela ao vivo** e, em sess?o X11 com a extens?o
MIT-SCREEN-SAVER, **Meu relat?rio do dia**. Em Wayland, o bot?o de tela ao vivo
continua dispon?vel e o registro de aplicativos fica desativado. O agente
Linux registra in?cio e fim do agente, sem eventos de bloqueio do Windows.

No Linux, o INI e o spool ficam em `~/.local/state/justimonitor` ou em
`$XDG_STATE_HOME/justimonitor`. Para envio ao Firebird, preencha `[Banco]`
com o host, caminho ou alias no servidor e credenciais. Deixe
`BibliotecaCliente` em branco para buscar a biblioteca instalada no sistema,
ou informe o caminho da biblioteca. O relat?rio usa o spool quando o
Firebird est? indispon?vel.

## Pr?-requisitos no Windows

- Python 3.12 **64 bits** (o `fbclient.dll` do System32 e 64 bits; o do
  JustiSOFT e 32 bits e nao serve ao Python).
- Pacotes: `pywin32`, `fdb`, `pystray`, `pillow` (ja presentes nesta maquina).

```
python -m pip install pywin32 fdb pystray pillow
```

## Banco de dados

Antes de rodar o agente, aplicar a migracao que cria as tabelas, **nos dois
bancos** (local e servidor), como todo DDL do JustiSOFT:

```
JustiSOFT - Fontes/sql/migracoes/2026_10_12_monitor_atividade.sql
```

Cria `MONITOR_MAQUINA`, `MONITOR_ATIVIDADE` e `MONITOR_SESSAO`.

## Configura??o no Windows

Por padrao **nao precisa configurar conexao**: o JustiMonitor le e decodifica
a conexao que o JustiSOFT ja tem na maquina
(`C:\JustiSOFT\ini\banco_principal.ini`, linha `JSBC1:`, reimplementada em
`ler_conexao.py`). No primeiro arranque ele cria
`C:\JustiSOFT\monitor\justimonitor.ini` com a secao `[Banco]` em branco. So
preencha `[Banco]` se quiser forcar outra conexao.

## Relatorio do dia (para o proprio funcionario)

Menu da bandeja "Meu relatorio do dia" (acao padrao do icone): abre no
navegador um HTML com, referente a hoje nesta maquina:

- tempo ativo x ocioso e o periodo de uso da maquina;
- ranking de tempo por aplicativo e por categoria;
- linha do tempo do dia.

Le do Firebird; se o banco nao responder, mostra o spool local (e avisa), para
o funcionario sempre ver o proprio dia. `relatorio.gerar_html` /
`relatorio.abrir_relatorio`.

## Executar

```
cd "JustiMonitor - Fontes"
python -m justimonitor
```

### Executavel

`dist\JustiMonitor.exe` (gerado com PyInstaller, arquivo unico, sem console,
dispensa Python na maquina do funcionario). Para recompilar:

```
python -m PyInstaller --noconfirm JustiMonitor.spec
```

### Iniciar junto com o Windows

Copie `JustiMonitor.exe` e os dois `.bat` para a mesma pasta na maquina e rode:

- `Instalar-Inicializacao.bat` cria um atalho do executavel na pasta de
  Inicializacao do usuario (o proprio .exe sobe no logon, sem janela de
  console) e ja inicia o agente.
- `Remover-Inicializacao.bat` desfaz e encerra o processo.

Para quem prefere Python puro, sem o .exe:
`pythonw.exe -m justimonitor` (usar `pythonw` para nao abrir console).

## Vinculo maquina -> usuario do JustiSOFT

O agente cadastra cada par maquina + usuario do Windows em `MONITOR_MAQUINA`
(sem `CD_USUARIO`). O administrador vincula ao `CD_USUARIO` do JustiSOFT uma
vez; dai em diante os registros ja sobem com o usuario certo. Ate vincular,
sobem com `CD_USUARIO` nulo (nao se perdem). Para forcar, preencher
`[Identidade] CdUsuario` no ini da maquina.
