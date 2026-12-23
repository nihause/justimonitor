"""Atualizacao automatica do JustiMonitor.

O agente pergunta ao site, em pedido assinado com a chave do proprio
computador, qual e a versao publicada. Se for maior que a instalada, baixa o
executavel e so o aceita se o tamanho e o SHA-256 batem com o anunciado e se o
anuncio vem assinado (HMAC com o segredo deste computador). So entao troca o
arquivo, depois que o programa em uso fecha, e abre a versao nova. A anterior
fica como JustiMonitor.exe.anterior, e se a troca falhar ela volta no lugar.
"""
from __future__ import annotations

import configparser
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

from . import __version__, produtividade

MAX_EXE = 100 * 1024 * 1024
INTERVALO_SEG = 6 * 3600


def versao_tupla(texto: str) -> tuple[int, int, int] | None:
    achado = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", texto or "")
    return tuple(int(x) for x in achado.groups()) if achado else None  # type: ignore[return-value]


def pasta_instalada() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "JustiMonitor")


def pode_atualizar() -> bool:
    """So a copia instalada (LOCALAPPDATA) de um executavel empacotado."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    return os.path.normcase(os.path.dirname(sys.executable)) == os.path.normcase(pasta_instalada())


def _pedir(cfg: configparser.ConfigParser, acao: str, limite: int, timeout: int):
    url_api = cfg.get("Produtividade", "UrlApi").strip()
    if not produtividade.url_permitida(url_api):
        raise ValueError("UrlApi invalida.")
    corpo = json.dumps({"acao": acao}).encode()
    momento = str(int(time.time()))
    segredo = cfg.get("Produtividade", "Segredo").strip()
    pedido = urllib.request.Request(
        url_api.rsplit("/", 1)[0] + "/monitor-atualizar.php", data=corpo, method="POST",
        headers={
            "Content-Type": "application/json", "User-Agent": "JustiMonitor/" + __version__,
            "X-Productivity-Key-Id": cfg.get("Produtividade", "ChaveId").strip(),
            "X-Productivity-Timestamp": momento,
            "X-Productivity-Signature": produtividade.assinar(segredo, momento, corpo),
        })
    abridor = urllib.request.build_opener(produtividade._SemRedirecionar)
    with abridor.open(pedido, timeout=timeout) as resposta:
        return resposta.read(limite + 1)


def consultar(cfg: configparser.ConfigParser) -> dict | None:
    """Anuncio da versao publicada, ja com a assinatura conferida. None se nao
    ha versao publicada ou se a assinatura nao confere."""
    dados = json.loads(_pedir(cfg, "versao", 4096, 20))
    if not dados.get("ok") or not dados.get("versao"):
        return None
    segredo = cfg.get("Produtividade", "Segredo").strip()
    texto = f'{dados["versao"]}|{dados["sha256"]}|{int(dados["tamanho"])}'
    esperado = hmac.new(segredo.encode(), texto.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperado, str(dados.get("assinatura", ""))):
        raise ValueError("Anuncio de versao com assinatura invalida.")
    if versao_tupla(dados["versao"]) is None or not re.fullmatch(r"[0-9a-f]{64}", dados["sha256"]):
        raise ValueError("Anuncio de versao malformado.")
    if not 0 < int(dados["tamanho"]) <= MAX_EXE:
        raise ValueError("Tamanho anunciado fora do limite.")
    return dados


def baixar(cfg: configparser.ConfigParser, anuncio: dict, destino: str) -> None:
    conteudo = _pedir(cfg, "baixar", MAX_EXE, 300)
    if (len(conteudo) != int(anuncio["tamanho"])
            or hashlib.sha256(conteudo).hexdigest() != anuncio["sha256"]
            or conteudo[:2] != b"MZ"):
        raise ValueError("O arquivo baixado difere do anunciado.")
    with open(destino, "wb") as fp:
        fp.write(conteudo)


SCRIPT = """@echo off
set "ATUAL={atual}"
set "NOVO={novo}"
for /l %%i in (1,1,60) do (
  tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul || goto trocar
  timeout /t 1 /nobreak >nul
)
exit /b 1
:trocar
del /q "%ATUAL%.anterior" 2>nul
move /y "%ATUAL%" "%ATUAL%.anterior" >nul || goto falhou
move /y "%NOVO%" "%ATUAL%" >nul || (move /y "%ATUAL%.anterior" "%ATUAL%" >nul & goto falhou)
:falhou
set PYINSTALLER_RESET_ENVIRONMENT=1
start "" "%ATUAL%"
del /q "%~f0"
"""


def preparar(cfg: configparser.ConfigParser) -> str | None:
    """Devolve o caminho do script de troca se ha versao nova, ja baixada e
    conferida. Quem chama deve fechar o programa em seguida."""
    if not pode_atualizar():
        return None
    anuncio = consultar(cfg)
    if not anuncio:
        return None
    nova, atual = versao_tupla(anuncio["versao"]), versao_tupla(__version__)
    if nova is None or atual is None or nova <= atual:
        return None
    pasta = pasta_instalada()
    novo = os.path.join(pasta, "JustiMonitor.exe.novo")
    baixar(cfg, anuncio, novo)
    script = os.path.join(pasta, "atualizar.cmd")
    with open(script, "w", encoding="ascii", errors="replace") as fp:
        fp.write(SCRIPT.format(atual=sys.executable, novo=novo, pid=os.getpid()))
    return script


def iniciar_troca(script: str) -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(["cmd", "/c", script], creationflags=flags, close_fds=True,
                     cwd=os.path.dirname(script))
