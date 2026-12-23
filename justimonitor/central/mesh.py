"""Cliente do MeshCentral usado pela Central.

Toda a conversa com o servidor passa pelo meshctrl.js oficial, atraves de
meshctrl_seguro.js. As permissoes sao aplicadas pelo servidor MeshCentral.
"""
from __future__ import annotations

import configparser
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

from .. import config

ADAPTADOR = Path(__file__).with_name("meshctrl_seguro.js")
PASTA_MESH = r"C:\MeshCentral" if sys.platform == "win32" else "/opt/meshcentral"

VISUALIZACAO = "VISUALIZACAO"
CONTROLE = "CONTROLE"


class ErroMesh(Exception):
    pass


@dataclass
class Computador:
    node_id: str
    nome: str
    nome_maquina: str
    sistema: str
    ip: str
    usuarios: str
    online: bool


def interpretar_dispositivos(saida: str) -> list[Computador]:
    """Converte o JSON de `meshctrl listdevices --json`."""
    try:
        itens = json.loads(saida)
    except json.JSONDecodeError:
        # Em erro o meshctrl devolve texto puro (senha errada, sem permissao).
        raise ErroMesh(saida.strip()[:300] or "O MeshCentral nao respondeu.")
    if not isinstance(itens, list):
        raise ErroMesh("Resposta inesperada do MeshCentral.")
    lista = []
    for n in itens:
        lista.append(Computador(
            node_id=n.get("_id", ""),
            nome=n.get("name", ""),
            nome_maquina=n.get("rname") or n.get("name", ""),
            sistema=n.get("osdesc", ""),
            ip=n.get("ip") or n.get("host", ""),
            usuarios=", ".join(n.get("users") or []),
            online=bool(int(n.get("conn") or 0) & 1),
        ))
    return lista


def url_da_tela(url_base: str, node_id: str) -> str:
    """Link direto para a aba Desktop, sem cabecalho e menus do MeshCentral."""
    curto = node_id.split("/")[-1]
    return f"{url_base.rstrip('/')}/?gotonode={quote(curto, safe='@$')}&viewmode=11&hide=31"


class Mesh:
    def __init__(self, cfg: configparser.ConfigParser):
        def ler(chave, padrao):
            return cfg.get("Central", chave, fallback="").strip() or padrao

        self.url_base = ler("UrlBase", "https://192.168.2.200")
        pasta = Path(ler("PastaMeshCentral", PASTA_MESH))
        self.meshctrl = pasta / "node_modules" / "meshcentral" / "meshctrl.js"
        self.certificado = ler("CertificadoRaiz",
                               str(pasta / "meshcentral-data" / "root-cert-public.crt"))
        self.node = ler("Node", shutil.which("node") or "node")
        self.usuario = ""
        self._senha = ""

    def definir_login(self, usuario: str, senha: str) -> None:
        # A senha fica so na memoria, enquanto a Central estiver aberta.
        self.usuario, self._senha = usuario, senha

    def verificar_instalacao(self) -> None:
        partes = urlsplit(self.url_base)
        if partes.scheme != "https" or not partes.hostname:
            raise ErroMesh("[Central] UrlBase precisa ser um endereco https://")
        if not self.meshctrl.is_file():
            raise ErroMesh(f"meshctrl.js nao encontrado em {self.meshctrl}")
        if not os.path.isfile(self.certificado):
            raise ErroMesh(f"Certificado raiz nao encontrado em {self.certificado}")

    def _executar(self, *argumentos: str) -> str:
        self.verificar_instalacao()
        partes = urlsplit(self.url_base)
        ambiente = dict(os.environ, JM_SENHA=self._senha, JM_CA=self.certificado)
        comando = [self.node, str(ADAPTADOR), str(self.meshctrl), *argumentos,
                   "--url", f"wss://{partes.netloc}", "--loginuser", self.usuario]
        try:
            r = subprocess.run(
                comando, env=ambiente, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as erro:
            raise ErroMesh(f"Falha ao consultar o MeshCentral: {type(erro).__name__}")
        if r.returncode != 0 and not r.stdout.strip():
            ultima = (r.stderr.strip().splitlines() or ["erro desconhecido"])[-1]
            raise ErroMesh(ultima[:300])
        return r.stdout.strip()

    def listar(self) -> list[Computador]:
        return interpretar_dispositivos(self._executar("listdevices", "--json"))

    def informacoes(self, node_id: str) -> str:
        return self._executar("deviceinfo", "--id", node_id)

    def reiniciar(self, node_id: str) -> str:
        resposta = self._executar("devicepower", "--id", node_id, "--reset")
        if resposta.lower() != "ok":
            raise ErroMesh(resposta or "O MeshCentral nao confirmou o reinicio.")
        return resposta

    def abrir_tela(self, node_id: str, modo: str) -> None:
        """Abre a sessao numa janela propria.

        Cada modo usa um perfil de navegador separado, para que a janela de
        visualizacao fique logada numa conta somente leitura e a de controle
        numa conta com controle. Quem bloqueia teclado e mouse na visualizacao
        e o servidor, pela permissao da conta.
        """
        url = url_da_tela(self.url_base, node_id)
        navegador = _navegador_com_janela_de_aplicativo()
        if navegador:
            perfil = os.path.join(config.PASTA_PADRAO, "perfil-central", modo.lower())
            subprocess.Popen([navegador, f"--app={url}", f"--user-data-dir={perfil}",
                              "--no-first-run", "--start-maximized"])
        elif not webbrowser.open(url):
            raise ErroMesh("Nenhum navegador disponivel para abrir a sessao.")


def _navegador_com_janela_de_aplicativo() -> str | None:
    if sys.platform == "win32":
        for raiz in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            for resto in (r"Microsoft\Edge\Application\msedge.exe",
                          r"Google\Chrome\Application\chrome.exe"):
                caminho = os.path.join(os.environ.get(raiz, ""), resto)
                if os.environ.get(raiz) and os.path.isfile(caminho):
                    return caminho
        return None
    for nome in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        if shutil.which(nome):
            return shutil.which(nome)
    return None
