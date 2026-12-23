"""Configuracao do JustiMonitor.

Le o proprio ini (nao o banco_principal.ini do JustiSOFT, que guarda a conexao
ofuscada). O administrador preenche a secao [Banco] uma vez por maquina.

Local padrao do ini: C:\\JustiSOFT\\monitor\\justimonitor.ini
"""
from __future__ import annotations

import configparser
import os
import sys
from pathlib import Path

PASTA_PADRAO = r"C:\JustiSOFT\monitor"
if sys.platform.startswith("linux"):
    estado = os.environ.get("XDG_STATE_HOME")
    base = Path(estado) if estado and Path(estado).is_absolute() else Path.home() / ".local" / "state"
    PASTA_PADRAO = str(base / "justimonitor")

INI_PADRAO = os.path.join(PASTA_PADRAO, "justimonitor.ini")

BIBLIOTECA_PADRAO = r"C:\Windows\System32\fbclient.dll" if sys.platform == "win32" else ""

INI_MODELO = """\
; Configuracao do JustiMonitor. Monitoramento transparente de uso da maquina.
; Preenchido pelo administrador. O funcionario e avisado na bandeja e aceita
; o termo de ciencia na primeira execucao.

[Banco]
; DEIXE EM BRANCO para reaproveitar a conexao que o JustiSOFT ja tem nesta
; maquina (le e decodifica C:\\JustiSOFT\\ini\\banco_principal.ini).
; So preencha Host/Caminho/Usuario/Senha se quiser forcar outra conexao.
Host =
Caminho =
Porta = 3050
Usuario = SYSDBA
Senha =
Charset = WIN1252
; fbclient.dll de 64 bits (o Python aqui e 64 bits). O do JustiSOFT e 32 bits.
BibliotecaCliente = {biblioteca}

[Captura]
; Janela ativa amostrada a cada N segundos.
IntervaloAmostragemSeg = 2
; Sem mouse nem teclado por N segundos = ocioso.
LimiteOciosoSeg = 180
; Grava um bloco quando a janela ativa continua a mesma por ate N segundos,
; para nao inflar a tabela. Blocos sao fechados na troca de janela tambem.
BlocoMaximoSeg = 300

[Envio]
; Sobe o spool local para o Firebird a cada N segundos. Se o banco cair,
; nada se perde: o .jsonl do dia fica em disco e sobe depois.
IntervaloEnvioSeg = 120

[Identidade]
; Em branco: o agente casa o usuario do Windows com o CD_USUARIO do JustiSOFT
; pela tabela MONITOR_MAQUINA (campo DS_USUARIO_WINDOWS). Preencha para forcar.
CdUsuario =

[AoVivo]
; URL HTTPS do servidor de compartilhamento.
UrlBase =

[Produtividade]
; Envio do resumo do dia (JSON) ao painel da RODSOFT. Os tres primeiros sao
; gravados pelo instalador baixado no link gerado em Computadores.
UrlApi =
ChaveId =
Segredo =
; De quantos em quantos minutos enviar (300 = a cada 5 horas).
IntervaloMinutos = 5
; Somente no computador do administrador: endereco da pagina Computadores,
; que passa a aparecer no menu do icone da bandeja.
UrlPainel =

[Central]
; Somente no computador do administrador.
; Endereco do MeshCentral. O nome ou IP precisa constar no certificado dele.
UrlBase = https://192.168.2.200
; Pasta onde o MeshCentral esta instalado (usa o meshctrl.js dela).
PastaMeshCentral =
; Em branco: PastaMeshCentral\\meshcentral-data\\root-cert-public.crt
CertificadoRaiz =
; Em branco: o node encontrado no PATH.
Node =
; Codigo do administrador no JustiSOFT, gravado na auditoria.
CdUsuarioAdmin =
""".format(biblioteca=BIBLIOTECA_PADRAO)


def garantir_ini(caminho: str = INI_PADRAO) -> str:
    """Cria o ini modelo se nao existir. Devolve o caminho."""
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), mode=0o700, exist_ok=True)
    if not os.path.exists(caminho):
        with open(caminho, "w", encoding="utf-8") as fp:
            fp.write(INI_MODELO)
    return caminho


def carregar(caminho: str = INI_PADRAO) -> configparser.ConfigParser:
    garantir_ini(caminho)
    cfg = configparser.ConfigParser()
    cfg.read(caminho, encoding="utf-8")
    return cfg


def dsn(cfg: configparser.ConfigParser) -> str:
    """Monta o DSN do fdb: host/porta:caminho."""
    b = cfg["Banco"]
    host = b.get("Host", "").strip()
    porta = b.get("Porta", "3050").strip()
    caminho = b.get("Caminho", "").strip()
    if host:
        return f"{host}/{porta}:{caminho}"
    return caminho
