"""Buffer local em JSONL, um arquivo por dia.

O agente agrega a atividade em blocos e grava cada bloco como uma linha JSON.
Se o Firebird estiver fora do ar, nada se perde: o envio le o arquivo, sobe o
que conseguir e marca ate onde foi. Cada linha tem um 'id' local para o envio
saber o que ja subiu.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime

from .config import PASTA_PADRAO

PASTA_SPOOL = os.path.join(PASTA_PADRAO, "spool")


def _arquivo_do_dia(dia: date) -> str:
    os.makedirs(PASTA_SPOOL, exist_ok=True)
    return os.path.join(PASTA_SPOOL, f"atividade_{dia.isoformat()}.jsonl")


def _arquivo_offset(dia: date) -> str:
    return os.path.join(PASTA_SPOOL, f"atividade_{dia.isoformat()}.offset")


def gravar_bloco(bloco: dict) -> None:
    """Acrescenta um bloco de atividade ao arquivo do dia."""
    dia = datetime.fromisoformat(bloco["dt_inicio"]).date()
    caminho = _arquivo_do_dia(dia)
    with open(caminho, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(bloco, ensure_ascii=False) + "\n")


def gravar_evento_sessao(evento: dict) -> None:
    """Eventos de jornada (logon, bloqueio, etc.) vao para o mesmo spool,
    marcados com _tipo='sessao', para subir na mesma passada."""
    evento = dict(evento)
    evento["_tipo"] = "sessao"
    dia = datetime.fromisoformat(evento["dt_evento"]).date()
    caminho = _arquivo_do_dia(dia)
    with open(caminho, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(evento, ensure_ascii=False) + "\n")


def ler_pendentes(dia: date) -> tuple[list[dict], int]:
    """Devolve (linhas ainda nao enviadas, offset inicial em linhas)."""
    caminho = _arquivo_do_dia(dia)
    if not os.path.exists(caminho):
        return [], 0
    offset = 0
    off_path = _arquivo_offset(dia)
    if os.path.exists(off_path):
        try:
            with open(off_path, encoding="utf-8") as fp:
                offset = int(fp.read().strip() or "0")
        except Exception:
            offset = 0
    pendentes = []
    with open(caminho, encoding="utf-8") as fp:
        for i, linha in enumerate(fp):
            if i < offset:
                continue
            linha = linha.strip()
            if not linha:
                continue
            try:
                obj = json.loads(linha)
                obj["_linha"] = i
                pendentes.append(obj)
            except json.JSONDecodeError:
                continue
    return pendentes, offset


def marcar_enviado(dia: date, ate_linha: int) -> None:
    """Grava o offset: todas as linhas ate 'ate_linha' (inclusive) subiram."""
    with open(_arquivo_offset(dia), "w", encoding="utf-8") as fp:
        fp.write(str(ate_linha + 1))
