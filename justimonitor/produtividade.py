"""Envio do resumo de atividade, em JSON, ao site de Produtividade.

Cada envio leva o dia inteiro e substitui o anterior no site. Se a rede cair,
o proximo envio completa tudo. Dias passados ainda nao confirmados sao
reenviados a partir do spool local (ate 7 dias).
"""
from __future__ import annotations

import configparser
import hashlib
import hmac
import ipaddress
import json
import os
import time
import urllib.request
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from . import spool

MAX_ATIVIDADES = 1500


def configurado(cfg: configparser.ConfigParser) -> bool:
    return all(cfg.get("Produtividade", c, fallback="").strip()
               for c in ("UrlApi", "ChaveId", "Segredo"))


def url_permitida(url: str) -> bool:
    """HTTPS sempre. HTTP so dentro da rede do escritorio ou do Tailscale,
    porque o resumo leva titulos de janelas, que podem ter dado sigiloso."""
    partes = urlsplit(url)
    if partes.scheme == "https":
        return bool(partes.hostname)
    if partes.scheme != "http" or not partes.hostname:
        return False
    if partes.hostname == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(partes.hostname)
    except ValueError:
        return False
    return ip.is_private or ip in ipaddress.ip_network("100.64.0.0/10")


def montar_resumo(blocos: list[dict], maquina: str, usuario: str, dia: date,
                  atual: dict | None = None) -> dict:
    """Resumo de um dia a partir dos blocos deste usuario no spool."""
    meus = [b for b in blocos
            if b.get("_tipo") != "sessao" and b.get("usuario_win") == usuario
            and str(b.get("dt_inicio", "")).startswith(dia.isoformat())]
    if atual:
        meus.append(atual)
    ativo = ocioso = 0
    por_app: dict[str, int] = {}
    for b in meus:
        segundos = int(b.get("segundos", 0))
        if b.get("ocioso"):
            ocioso += segundos
            continue
        ativo += segundos
        nome = b.get("processo") or "(sem janela)"
        por_app[nome] = por_app.get(nome, 0) + segundos
    return {
        "maquina": maquina,
        "usuario_windows": usuario,
        "dia": dia.isoformat(),
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "agora": None if not atual else {
            "aplicativo": atual.get("processo") or "",
            "titulo": atual.get("titulo") or "",
            "ocioso": bool(atual.get("ocioso")),
        },
        "totais": {"ativo": ativo, "ocioso": ocioso},
        "aplicativos": [{"nome": n, "segundos": s} for n, s in
                        sorted(por_app.items(), key=lambda x: -x[1])[:100]],
        "atividades": [{
            "inicio": b.get("dt_inicio", ""), "fim": b.get("dt_fim", ""),
            "aplicativo": b.get("processo") or "", "titulo": b.get("titulo") or "",
            "ocioso": bool(b.get("ocioso")),
        } for b in meus[-MAX_ATIVIDADES:]],
    }


def assinar(segredo: str, momento: str, corpo: bytes) -> str:
    return hmac.new(segredo.encode(), momento.encode() + b"." + corpo,
                    hashlib.sha256).hexdigest()


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def enviar(cfg: configparser.ConfigParser, resumo: dict) -> None:
    """Levanta excecao se o site nao confirmar o recebimento."""
    url = cfg.get("Produtividade", "UrlApi").strip()
    if not url_permitida(url):
        raise ValueError("UrlApi precisa ser https:// (http so na rede interna).")
    corpo = json.dumps(resumo, ensure_ascii=False).encode("utf-8", errors="replace")
    momento = str(int(time.time()))
    pedido = urllib.request.Request(url, data=corpo, method="POST", headers={
        "Content-Type": "application/json",
        "User-Agent": "JustiMonitor",
        "X-Productivity-Key-Id": cfg.get("Produtividade", "ChaveId").strip(),
        "X-Productivity-Timestamp": momento,
        "X-Productivity-Signature": assinar(
            cfg.get("Produtividade", "Segredo").strip(), momento, corpo),
    })
    with urllib.request.build_opener(_SemRedirecionar).open(pedido, timeout=20) as r:
        if not json.loads(r.read(4096)).get("ok"):
            raise RuntimeError("O site nao confirmou o recebimento.")


def _marca(dia: date, usuario: str) -> str:
    seguro = "".join(c if c.isalnum() else "_" for c in usuario)
    return os.path.join(spool.PASTA_SPOOL, f"atividade_{dia.isoformat()}.{seguro}.enviado")


def sincronizar(cfg: configparser.ConfigParser, maquina: str, usuario: str,
                atual: dict | None = None, hoje: date | None = None) -> None:
    hoje = hoje or date.today()
    for atras in range(7, -1, -1):
        dia = hoje - timedelta(days=atras)
        caminho = os.path.join(spool.PASTA_SPOOL, f"atividade_{dia.isoformat()}.jsonl")
        if atras and (os.path.exists(_marca(dia, usuario)) or not os.path.exists(caminho)):
            continue
        blocos = []
        if os.path.exists(caminho):
            with open(caminho, encoding="utf-8") as fp:
                for linha in fp:
                    try:
                        blocos.append(json.loads(linha))
                    except json.JSONDecodeError:
                        continue
        resumo = montar_resumo(blocos, maquina, usuario, dia,
                               atual if not atras else None)
        if resumo["atividades"]:
            enviar(cfg, resumo)
        if atras:
            with open(_marca(dia, usuario), "w", encoding="utf-8") as fp:
                fp.write(datetime.now().isoformat())
