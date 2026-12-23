"""Amostragem de atividade no Windows."""
import os

import win32api
import win32con
import win32gui
import win32process


from .captura import JanelaAtiva


def _nome_processo(hwnd: int) -> str:
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if not pid:
            return ""
        h = win32api.OpenProcess(
            win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        try:
            caminho = win32process.GetModuleFileNameEx(h, 0)
        finally:
            win32api.CloseHandle(h)
        return os.path.basename(caminho)
    except Exception:
        return ""


def segundos_ociosos() -> float:
    """Tempo em segundos desde a ultima entrada de mouse ou teclado."""
    ultimo = win32api.GetLastInputInfo()
    agora = win32api.GetTickCount()
    return (agora - ultimo) / 1000.0


def amostrar(limite_ocioso_seg: int) -> JanelaAtiva:
    hwnd = win32gui.GetForegroundWindow()
    titulo = ""
    processo = ""
    if hwnd:
        try:
            titulo = win32gui.GetWindowText(hwnd) or ""
        except Exception:
            titulo = ""
        processo = _nome_processo(hwnd)
    ocioso = segundos_ociosos() >= limite_ocioso_seg
    return JanelaAtiva(
        processo=processo[:100],
        titulo=titulo[:250],
        ocioso=ocioso,
    )


