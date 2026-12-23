"""Classificacao grosseira do aplicativo ativo, so para o relatorio.

Mapeia o nome do processo para uma categoria legivel. O objetivo e dar ao
relatorio um agrupamento ("Trabalho", "Navegador", "Comunicacao") sem julgar
o funcionario, a leitura fina fica com quem le o relatorio.
"""
from __future__ import annotations

_MAPA = {
    "justisoft.exe": "Trabalho",
    "winword.exe": "Trabalho",
    "excel.exe": "Trabalho",
    "powerpnt.exe": "Trabalho",
    "outlook.exe": "Comunicacao",
    "acrobat.exe": "Trabalho",
    "acrord32.exe": "Trabalho",
    "chrome.exe": "Navegador",
    "msedge.exe": "Navegador",
    "firefox.exe": "Navegador",
    "whatsapp.exe": "Comunicacao",
    "telegram.exe": "Comunicacao",
    "teams.exe": "Comunicacao",
    "explorer.exe": "Sistema",
    "cmd.exe": "Sistema",
    "powershell.exe": "Sistema",
    "spotify.exe": "Midia",
    "vlc.exe": "Midia",
}


def classificar(processo: str) -> str:
    if not processo:
        return "Outro"
    return _MAPA.get(processo.lower(), "Outro")
