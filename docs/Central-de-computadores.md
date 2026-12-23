# Central de computadores

Painel do administrador (`python -m justimonitor.central`) sobre o MeshCentral.
O botao direito sobre um computador abre visualizacao, controle e consultas.

## Arquitetura escolhida

| Funcao | Quem faz |
|---|---|
| Captura de tela, teclado e mouse, multiplos monitores, qualidade, taxa de quadros, tela cheia | MeshCentral (MeshAgent e visualizador web) |
| Criptografia, identidade de cada dispositivo, contas, permissoes, revogacao, eventos de sessao | MeshCentral |
| Aviso na tela do funcionario e pedido de consentimento | MeshAgent, imposto por `userConsentFlags` no servidor |
| Lista, menu de contexto, producao do dia, auditoria no Firebird | Central (Python e Tkinter) |
| Acesso de casa | Tailscale, sem porta aberta no roteador |

WebRTC com PipeWire e XDG Desktop Portal escrito do zero foi descartado: exigiria
agente proprio de injecao de entrada por sistema. A "Tela ao vivo" por convite
(`ao_vivo.py`) continua como estava.

A tela abre em uma janela de aplicativo do Edge, Chrome ou Chromium, e nao
dentro do Tkinter. Os controles de qualidade, monitor, tela cheia e desconectar
sao os do visualizador do MeshCentral.

A conversa com o servidor usa o `meshctrl.js` oficial, via
`central/meshctrl_seguro.js`, que religa a conferencia do certificado (o
meshctrl vem com ela desligada) e tira a senha da linha de comando.

## Requisitos do computador do administrador

- Python 3.12 de 64 bits com `fdb` e acesso ao Firebird (sem auditoria gravada,
  a Central nao abre tela nem reinicia);
- Node.js e o pacote `meshcentral` na mesma versao do servidor;
- copia do `root-cert-public.crt` do servidor (somente o publico, nunca os
  arquivos `.key`), indicada em `[Central] CertificadoRaiz`;
- o mesmo certificado raiz instalado como confiavel no sistema, para o navegador.

## Servidor (uma vez)

MeshCentral em `C:\MeshCentral` com certificado para `192.168.2.200`, sem
`LANonly` (com ele o agente sai como `MeshServer=local` e depende de descoberta
na rede). A porta 80 fica com o Apache (`redirPort: 0`).

Duplo clique em `servidor\Instalar-Servidor.bat`: cria o servico, espera voce
criar a conta no navegador, pede o login, cria o grupo `Escritorio`, publica o
agente de tela para o download do site e libera a rede local e o Tailscale.

Depois da preparacao, ative a verificacao em duas etapas. Com ela ativa, o
login por senha do `meshctrl` pede o codigo, que nem a Central nem o script
enviam: use um token de login, criado em "My Account".

O arquivo baixado no site instala o agente de tela depois do aceite do termo,
com o pedido de administrador do Windows, e confere o SHA-256 anunciado pelo
site. Em HTTP essa conferencia nao protege contra alguem que altere o trafego
da rede: use HTTPS no site. Para remover o agente de tela de um computador,
desinstale o "Mesh Agent" como administrador.

Mudar o IP ou o nome do servidor depois de instalar os agentes exige reinstalar
ou reconfigurar os agentes. Defina o IP fixo antes.

## Visualizar sem poder controlar

Quem bloqueia teclado e mouse e o servidor, pela permissao da conta. A Central
usa um perfil de navegador para cada modo:

- janela de visualizacao: entrar com uma conta que tenha no grupo somente
  "Remote Control" e "Remote View Only" (sem terminal e sem arquivos);
- janela de controle: entrar com a conta que tem controle.

Se a conta de controle for usada na janela de visualizacao, o controle fica
liberado nela.

## Acesso de casa

Tailscale no servidor e no computador de casa, na mesma conta. No servidor,
anunciar a rede (`tailscale set --advertise-routes=192.168.2.0/24`), aprovar a
rota no painel do Tailscale e aceitar rotas no computador de casa. Se a rede de
casa tambem for `192.168.2.x`, havera conflito. O acesso ao Firebird de casa
tambem passa por essa rota e precisa da porta 3050 liberada para o Tailscale.

## Auditoria

A Central grava em `MONITOR_ACESSO_REMOTO` antes de abrir a sessao ou pedir o
reinicio, com o tipo, o motivo e o usuario do MeshCentral. A gravacao registra a
solicitacao, nao prova que a sessao conectou. `DT_FIM` fica vazio; inicio e fim
efetivos estao nos eventos do MeshCentral.

## Site de Produtividade (caminho simples, sem Firebird nas estacoes)

O agente envia o resumo do dia em JSON para
`produtividade/api/v1/monitor.php`, assinado com HMAC. A pagina
"Computadores" do site mostra o ultimo aplicativo recebido, o que foi feito no
dia e o botao "Ver tela", que abre o MeshCentral pelo nome do computador. Nada
disso entra em pontuacao ou ranking. Os resumos ficam em
`C:\Apache24\conf\private\monitor_dados` por 90 dias.

### Instalacao com um clique

Cada pessoa entra no site no proprio computador, abre "Computadores", clica em
"Baixar JustiMonitor", abre o arquivo e aceita o termo. O programa se cadastra
para o usuario logado, grava o ini, copia-se para
`%LOCALAPPDATA%\JustiMonitor` e passa a iniciar com o Windows (chave `Run` do
usuario, visivel em Gerenciador de Tarefas, Inicializar). O codigo no nome do
arquivo vale uma vez, por 24 horas: nao renomear o arquivo. Isso instala o
registro de atividades, nao o agente do MeshCentral.

Para atualizar o executavel oferecido pelo site: ajustar
`justimonitor\padrao.ini` se o endereco mudar, gerar com o PyInstaller e copiar
para `C:\Apache24\conf\private\monitor_dados\instalador\JustiMonitor.exe`.

Para desinstalar: "Sair" no icone, apagar a pasta
`%LOCALAPPDATA%\JustiMonitor` e desativar o item em Inicializar.

### Cadastro manual (alternativa)

No servidor do site:

```
php produtividade\bin\monitor-dispositivo.php --usuario=ID --nome="Nome" --maquina=NOMEDOPC --api=https://SITE/produtividade/api/v1/monitor.php
```

Copiar a secao gerada para o `C:\JustiSOFT\monitor\justimonitor.ini` do
computador. Para o envio a cada 5 horas, usar `IntervaloMinutos = 300`; a
coluna "Naquele momento" fica com a mesma defasagem.

- Cada pessoa ve o proprio computador. Ver a equipe e "Ver tela" exigem
  `PRODUTIVIDADE.AUDITORIA` ou `PRODUTIVIDADE.ADMIN`.
- No computador do administrador, `[Produtividade] UrlPainel` coloca
  "Ver computadores da equipe" no menu do icone da bandeja.
- Ao configurar o envio, o agente pede novamente o aceite do termo.
- HTTP so e aceito em endereco da rede interna ou do Tailscale.
- Cada ini vale para uma maquina e um usuario do JustiSOFT. Computador
  compartilhado por varios usuarios do Windows ainda nao e separado no site.

## Ainda nao implementado

- Central de Telas (mosaico de 1, 4, 6, 9 e 16);
- visualizacao em cartoes;
- janela de sessao propria, com indicadores de latencia, qualidade e taxa de
  quadros fora do visualizador do MeshCentral;
- lista de processos em execucao (ha o ultimo aplicativo e os usados no dia);
- heartbeat, monitores e resolucoes no agente JustiMonitor (presenca e dados da
  maquina vem do MeshAgent);
- instaladores do agente JustiMonitor e da Central para Windows e Linux.

## Testes

Feitos em 28/11/2026 no computador DROPBOX (Windows 10):

- MeshCentral 1.3.2 respondeu em `https://127.0.0.1`;
- contra uma instancia descartavel em `127.0.0.1:8443`: login valido, senha
  errada recusada, certificado errado recusado, lista, informacoes de um
  dispositivo ficticio sem agente e comando de reinicio (o servidor responde
  "ok" mesmo com o dispositivo offline);
- `python -m unittest discover -s tests -t .` (5 testes);
- janela com dados ficticios: lista, menu e bloqueio quando a auditoria falha.

Dependem de maquinas ou ambientes ainda nao disponiveis: agente conectado, tela
ao vivo, teclado e mouse, monitores, aviso e encerramento pelo funcionario,
permissao somente leitura, reconexao, Linux (X11 e Wayland), Tailscale,
auditoria gravada no Firebird real e consumo de CPU, memoria e rede. No Wayland,
o controle remoto do MeshAgent tem suporte limitado e precisa ser validado em
cada ambiente antes de contar com ele.
