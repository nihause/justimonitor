"""Detecta bloqueio, desbloqueio e logoff via janela oculta.

Cria uma janela sem interface que recebe WM_WTSSESSION_CHANGE e repassa os
eventos de jornada ao agente. Roda em thread propria com seu proprio laco de
mensagens, para nao concorrer com a bandeja.
"""
from __future__ import annotations

import threading
from typing import Callable

import win32api
import win32con
import win32gui
import win32ts

WM_WTSSESSION_CHANGE = 0x02B1
NOTIFY_FOR_THIS_SESSION = 0

# Constantes de WM_WTSSESSION_CHANGE (winuser.h), ausentes em win32con.
WTS_SESSION_LOGON = 5
WTS_SESSION_LOGOFF = 6
WTS_SESSION_LOCK = 7
WTS_SESSION_UNLOCK = 8

_EVENTOS = {
    WTS_SESSION_LOCK: ("BLOQUEIO", "Tela bloqueada"),
    WTS_SESSION_UNLOCK: ("DESBLOQUEIO", "Tela desbloqueada"),
    WTS_SESSION_LOGON: ("LOGON", "Logon na sessao"),
    WTS_SESSION_LOGOFF: ("LOGOFF", "Logoff da sessao"),
}


class NotificadorSessao(threading.Thread):
    def __init__(self, callback: Callable[[str, str], None]):
        super().__init__(daemon=True)
        self._callback = callback
        self._hwnd = None

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_WTSSESSION_CHANGE:
            par = _EVENTOS.get(wparam)
            if par:
                try:
                    self._callback(par[0], par[1])
                except Exception:
                    pass
            return 0
        if msg == win32con.WM_DESTROY:
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def run(self):
        hinst = win32api.GetModuleHandle(None)
        classe = win32gui.WNDCLASS()
        classe.lpszClassName = "JustiMonitorSessao"
        classe.lpfnWndProc = self._wndproc
        classe.hInstance = hinst
        atom = win32gui.RegisterClass(classe)
        self._hwnd = win32gui.CreateWindow(
            atom, "JustiMonitorSessao", 0, 0, 0, 0, 0, 0, 0, hinst, None
        )
        win32ts.WTSRegisterSessionNotification(self._hwnd, NOTIFY_FOR_THIS_SESSION)
        win32gui.PumpMessages()

    def parar(self):
        if self._hwnd:
            try:
                win32ts.WTSUnRegisterSessionNotification(self._hwnd)
            except Exception:
                pass
            win32gui.PostMessage(self._hwnd, win32con.WM_DESTROY, 0, 0)
