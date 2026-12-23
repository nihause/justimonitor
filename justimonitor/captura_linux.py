"""Amostragem de janela ativa e ociosidade em uma sessão X11."""
import os
import threading
from pathlib import Path

from .captura import JanelaAtiva

_conexao = threading.local()


def _display():
    from Xlib import display

    if not hasattr(_conexao, "display"):
        _conexao.display = display.Display()
    return _conexao.display


def verificar():
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("O registro de aplicativos precisa de uma sessão X11. "
                           "Para compartilhar a tela no Wayland, use Tela ao vivo no navegador.")
    segundos_ociosos()


def segundos_ociosos() -> float:
    d = _display()
    if not d.has_extension("MIT-SCREEN-SAVER"):
        raise RuntimeError("A sessão X11 não disponibiliza a extensão MIT-SCREEN-SAVER.")
    return d.screen().root.screensaver_query_info().idle / 1000


def amostrar(limite_ocioso_seg: int) -> JanelaAtiva:
    from Xlib import X, Xatom, error

    d = _display()
    ocioso = segundos_ociosos() >= limite_ocioso_seg
    processo = titulo = ""
    try:
        ativa = d.screen().root.get_full_property(
            d.intern_atom("_NET_ACTIVE_WINDOW"), Xatom.WINDOW
        )
        if ativa is not None and len(ativa.value) and ativa.value[0]:
            janela = d.create_resource_object("window", int(ativa.value[0]))
            nome = janela.get_full_property(d.intern_atom("_NET_WM_NAME"), X.AnyPropertyType)
            titulo = nome.value.decode("utf-8", errors="replace") if nome and isinstance(nome.value, bytes) else janela.get_wm_name() or ""
            pid = janela.get_full_property(d.intern_atom("_NET_WM_PID"), Xatom.CARDINAL)
            if pid is not None and len(pid.value):
                try:
                    processo = Path(os.readlink(f"/proc/{int(pid.value[0])}/exe")).name
                except OSError:
                    pass
            if not processo:
                classes = janela.get_wm_class()
                if classes:
                    processo = classes[-1]
    except error.BadWindow:
        pass  # A janela pode fechar entre a leitura do ID e a consulta.
    return JanelaAtiva(processo[:100], str(titulo)[:250], ocioso)
