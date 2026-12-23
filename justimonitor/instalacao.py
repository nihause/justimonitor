"""Instalacao com um clique do executavel baixado no site de Produtividade.

O nome do arquivo traz um codigo de uso unico, gerado para quem estava logado
no site. Depois do aceite do termo, o programa troca o codigo pela chave deste
computador, grava o ini e passa a iniciar com o Windows. Nenhuma senha passa
pelo programa. Sem aceite, nada e instalado.
"""
from __future__ import annotations

import configparser
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config, produtividade

PADRAO = Path(__file__).with_name("padrao.ini")
CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


class ErroInstalacao(Exception):
    pass


def codigo_do_nome(caminho: str) -> str | None:
    """JustiMonitor-<32 hex>.exe, tolerando o " (1)" que o navegador acrescenta."""
    achado = re.fullmatch(r"JustiMonitor-([0-9a-f]{32})(?: ?\(\d+\))?\.exe",
                          os.path.basename(caminho), re.IGNORECASE)
    return achado.group(1).lower() if achado else None


def codigo_de_instalacao() -> str | None:
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    return codigo_do_nome(sys.executable)


def url_api_padrao() -> str:
    cfg = configparser.ConfigParser()
    cfg.read(PADRAO, encoding="utf-8")
    return cfg.get("Produtividade", "UrlApi", fallback="").strip()


def resgatar(url_api: str, codigo: str, maquina: str) -> dict:
    if not produtividade.url_permitida(url_api):
        raise ErroInstalacao("Endereco do servidor invalido no instalador.")
    url = url_api.rsplit("/", 1)[0] + "/monitor-instalar.php"
    pedido = urllib.request.Request(
        url, method="POST",
        data=json.dumps({"codigo": codigo, "maquina": maquina}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "JustiMonitor"})
    try:
        abridor = urllib.request.build_opener(produtividade._SemRedirecionar)
        with abridor.open(pedido, timeout=20) as resposta:
            dados = json.loads(resposta.read(8192))
    except urllib.error.HTTPError as erro:
        if erro.code == 403:
            raise ErroInstalacao("Este download ja foi usado ou venceu. Baixe de "
                                 "novo na pagina Computadores do site.")
        raise ErroInstalacao(f"O site respondeu com erro {erro.code}.")
    except (OSError, ValueError):
        raise ErroInstalacao("Nao consegui falar com o site. Confira a rede e "
                             "abra o arquivo de novo.")
    if not (dados.get("ok") and dados.get("chave_id") and dados.get("segredo")):
        raise ErroInstalacao("Resposta inesperada do site.")
    return dados


def gravar_config(url_api: str, dados: dict, caminho: str = config.INI_PADRAO) -> None:
    cfg = config.carregar(caminho)
    if not cfg.has_section("Produtividade"):
        cfg.add_section("Produtividade")
    for chave, valor in (("UrlApi", url_api), ("ChaveId", dados["chave_id"]),
                         ("Segredo", dados["segredo"]),
                         ("UrlPainel", dados.get("url_painel", ""))):
        cfg.set("Produtividade", chave, str(valor).replace("%", "%%"))
    if not cfg.get("Produtividade", "IntervaloMinutos", fallback=""):
        cfg.set("Produtividade", "IntervaloMinutos", "5")
    with open(caminho, "w", encoding="utf-8") as fp:
        cfg.write(fp)


def instalar_programa() -> str:
    """Copia o executavel para a pasta do usuario e registra o inicio com o
    Windows (aparece em Gerenciador de Tarefas, aba Inicializar)."""
    import winreg

    pasta = os.path.join(os.environ["LOCALAPPDATA"], "JustiMonitor")
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, "JustiMonitor.exe")
    try:
        shutil.copy2(sys.executable, destino)
    except PermissionError:
        raise ErroInstalacao("O JustiMonitor ja esta aberto. Clique em Sair no "
                             "icone da bandeja e abra o arquivo de novo.")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
        winreg.SetValueEx(chave, "JustiMonitor", 0, winreg.REG_SZ, f'"{destino}"')
    return destino


SERVICO_TELA = "Mesh Agent"
MAX_AGENTE = 40 * 1024 * 1024


def baixar_agente_tela(url_api: str, dados: dict, pasta: str) -> str:
    """Baixa o instalador do agente de tela e confere o SHA-256 anunciado."""
    corpo = json.dumps({"agente": "tela"}).encode()
    momento = str(int(time.time()))
    pedido = urllib.request.Request(
        url_api.rsplit("/", 1)[0] + "/monitor-tela.php", data=corpo, method="POST",
        headers={
            "Content-Type": "application/json", "User-Agent": "JustiMonitor",
            "X-Productivity-Key-Id": dados["chave_id"],
            "X-Productivity-Timestamp": momento,
            "X-Productivity-Signature": produtividade.assinar(
                dados["segredo"], momento, corpo),
        })
    abridor = urllib.request.build_opener(produtividade._SemRedirecionar)
    with abridor.open(pedido, timeout=120) as resposta:
        conteudo = resposta.read(MAX_AGENTE + 1)
    if (len(conteudo) > MAX_AGENTE
            or hashlib.sha256(conteudo).hexdigest() != dados.get("tela_sha256")):
        raise ErroInstalacao("O agente de tela chegou diferente do anunciado.")
    destino = os.path.join(pasta, "MeshAgent.exe")
    with open(destino, "wb") as fp:
        fp.write(conteudo)
    return destino


def tela_instalada() -> bool:
    import win32service

    gerente = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_CONNECT)
    try:
        try:
            servico = win32service.OpenService(
                gerente, SERVICO_TELA, win32service.SERVICE_QUERY_STATUS)
        except win32service.error:
            return False
        win32service.CloseServiceHandle(servico)
        return True
    finally:
        win32service.CloseServiceHandle(gerente)


def _executar_como_administrador(programa: str, parametros: str) -> None:
    """O Windows mostra o pedido de permissao. Quem recusa nao instala."""
    import win32con
    import win32event
    from win32com.shell import shell, shellcon

    processo = shell.ShellExecuteEx(
        lpVerb="runas", lpFile=programa, lpParameters=parametros,
        fMask=shellcon.SEE_MASK_NOCLOSEPROCESS, nShow=win32con.SW_HIDE)
    win32event.WaitForSingleObject(processo["hProcess"], 180000)


def instalar_tela(url_api: str, dados: dict) -> str:
    """Instala o Ver tela. Devolve a frase para o usuario. Falha aqui nao
    desfaz o registro de atividades, que ja esta instalado."""
    try:
        if tela_instalada():
            return "Ver tela: ja estava instalado neste computador."
        if not dados.get("tela_sha256"):
            return ("Ver tela: ainda nao disponivel no servidor. Baixe de novo "
                    "depois que ele for preparado.")
        with tempfile.TemporaryDirectory(prefix="justimonitor-") as pasta:
            _executar_como_administrador(
                baixar_agente_tela(url_api, dados, pasta), "-fullinstall")
            for _ in range(30):
                if tela_instalada():
                    return "Ver tela: instalado."
                time.sleep(1)
        return "Ver tela: o Windows nao confirmou a instalacao."
    except Exception as erro:
        return (f"Ver tela: nao foi instalado ({erro}). O registro de atividades "
                "funciona normalmente. Para tentar de novo, baixe outra vez.")


def abrir(destino: str) -> None:
    # Sem isso, a copia herdaria a pasta temporaria deste executavel unico.
    ambiente = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([destino], env=ambiente, close_fds=True,
                     cwd=os.path.dirname(destino))
