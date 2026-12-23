# Fase 1, MeshCentral na rede do escritorio

Tela ao vivo e controle remoto das estacoes, servidor proprio, trafego dentro
da rede (sem nuvem de terceiros). Produto separado do JustiMonitor: o
JustiMonitor segue medindo producao; o MeshCentral cuida de tela e controle. Os
dois se amarram depois, na Fase 2, pela tabela MONITOR_MAQUINA.

Fazer no SERVIDOR do escritorio (o mesmo do Firebird serve, se tiver folga de
CPU/RAM). Nao e para rodar na maquina de desenvolvimento.

## 1. Pre-requisitos no servidor

- Windows Server (ou um Windows que fique sempre ligado).
- Node.js LTS 64 bits (versao 20 ou superior). Baixar de nodejs.org, instalar
  com as opcoes padrao. Conferir no PowerShell:

  ```
  node --version
  npm --version
  ```

- IP fixo do servidor na rede (ex.: 192.168.0.10). Anotar, as estacoes vao
  falar com esse IP.
- Liberar no firewall do servidor a porta TCP 443 (painel + agentes).

## 2. Instalar o MeshCentral

Numa pasta propria no servidor, ex.: C:\MeshCentral

```
mkdir C:\MeshCentral
cd C:\MeshCentral
npm install meshcentral
```

Primeira subida manual, so para gerar a configuracao e os certificados:

```
node node_modules\meshcentral
```

Ele cria C:\MeshCentral\meshcentral-data\config.json e sobe em
https://localhost . Parar com Ctrl+C depois que aparecer "Server has started".

## 3. Configurar modo LAN e transparencia

Editar C:\MeshCentral\meshcentral-data\config.json. O bloco "settings" e o
bloco "domains" ficam assim (ajustar o IP):

```json
{
  "settings": {
    "cert": "192.168.0.10",
    "LANonly": true,
    "WANonly": false,
    "port": 443,
    "redirPort": 80,
    "AllowFraming": false
  },
  "domains": {
    "": {
      "title": "Suporte do Escritorio",
      "newAccounts": false,
      "userNameIsEmail": false
    }
  }
}
```

- `LANonly: true` mantem tudo dentro da rede, sem relay externo.
- `cert` com o IP do servidor, para as estacoes resolverem sem DNS.
- `newAccounts: false`, so o administrador tem conta (criada no proximo passo).

## 4. Rodar como servico do Windows

Para subir sozinho no boot e nao depender de janela aberta:

```
cd C:\MeshCentral
node node_modules\meshcentral --install
```

Isso registra o servico "MeshCentral". Iniciar:

```
net start MeshCentral
```

## 5. Primeira conta de administrador

Abrir no navegador do servidor: https://192.168.0.10

Como `newAccounts: false`, a PRIMEIRA conta criada vira administrador. Criar o
usuario do administrador (voce) com uma senha forte. Dai em diante ninguem mais
cria conta sozinho.

## 6. Grupo de dispositivos e transparencia

No painel, menu "My Devices":

1. "Add Device Group". Nome: `Escritorio`. Tipo: "Software agent".
2. Abrir o grupo, aba "Settings", e LIGAR a transparencia (equivalente, no lado
   da tela, ao termo de ciencia do JustiMonitor):
   - **User Consent**: marcar "Desktop" (e opcionalmente "Terminal" e "Files").
     Com isso, antes de assumir o controle, aparece um pedido na tela do
     funcionario.
   - **Notify user**: ligado. O funcionario ve um aviso durante a sessao
     remota.
   - **Privacy Bar**: ligado. Barra visivel enquanto a tela esta sendo vista.

   Observacao: para suporte com consentimento explicito, deixe o User Consent
   ligado. Se em algum momento o escritorio decidir por acesso sem o clique do
   funcionario, isso TEM que estar coberto no termo de ciencia (Fase 4) e
   continuar com a barra de aviso ligada, nunca acesso oculto.

## 7. Instalar o agente nas estacoes

Ainda no grupo `Escritorio`, "Add Agent":

1. Baixar o instalador do agente Windows 64 bits (gerado ja apontando para o
   servidor).
2. Rodar o instalador em cada estacao como administrador. Ele se instala como
   servico "Mesh Agent" e sobe no boot.
3. Em segundos a maquina aparece na lista do painel, online.

Para varias maquinas de uma vez, o mesmo .exe aceita instalacao silenciosa:

```
MeshAgent.exe -fullinstall
```

(distribuivel por GPO/script de logon, se o escritorio tiver dominio.)

## 8. Testar

No painel, clicar numa maquina online, aba "Desktop", "Connect". Deve abrir a
tela ao vivo. Com o User Consent ligado, o funcionario recebe o pedido; ao
aceitar, voce ve a tela e pode assumir o controle (botao de mouse/teclado no
topo do visualizador).

Pronto: tela + controle funcionando, dentro da rede. As Fases 2 e 3 amarram
isso ao JustiSOFT, para voce abrir a maquina certa direto do painel de
producao, e a Fase 4 ajusta o termo de ciencia.

## Link direto para uma maquina (usado na Fase 3)

A tela do JustiSOFT vai abrir a maquina certa por link direto. O formato e:

```
https://192.168.0.10/?gotonode=<NODEID>&viewmode=11
```

O `<NODEID>` de cada maquina aparece na URL do painel quando voce abre aquela
maquina, e e o valor que a Fase 2 guarda em MONITOR_MAQUINA.DS_MESH_NODEID.
