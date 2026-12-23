"""Interface de amostragem e identidade da esta??o."""
import getpass
import os
import socket
import sys
from dataclasses import dataclass


@dataclass
class JanelaAtiva:
    processo: str
    titulo: str
    ocioso: bool


if sys.platform == "win32":
    from .captura_win import amostrar, segundos_ociosos
elif sys.platform.startswith("linux"):
    from .captura_linux import amostrar, segundos_ociosos


def nome_maquina() -> str:
    return (os.environ.get("COMPUTERNAME") or socket.gethostname()).strip()[:60]


def usuario_windows() -> str:
    # Mant?m o identificador e o campo legado usados pelo Firebird.
    return (os.environ.get("USERNAME") or getpass.getuser()).strip()[:60]
