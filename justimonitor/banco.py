"""Acesso ao Firebird do JustiSOFT via fdb (driver 64 bits).

Grava nas tabelas da migracao 2026_10_12_monitor_atividade.sql:
MONITOR_MAQUINA, MONITOR_ATIVIDADE, MONITOR_SESSAO.

Firebird dialeto 1: nada de CAST(x AS DATE) nem CURRENT_DATE. TIMESTAMP e OK.
Os IDs vem dos generators da propria migracao, via trigger BI, entao o INSERT
nao informa a PK.
"""
from __future__ import annotations

import configparser
import sys
from datetime import datetime

from . import config, ler_conexao


class Banco:
    def __init__(self, cfg: configparser.ConfigParser):
        self._cfg = cfg
        self._con = None

    def _resolver_conexao(self) -> tuple[str, str, str]:
        """Devolve (dsn, usuario, senha).

        Preferencia: se o justimonitor.ini tiver [Banco] Caminho preenchido,
        usa ele (sobrescrita manual). Senao, reaproveita a conexao que o
        JustiSOFT ja tem no banco_principal.ini da maquina."""
        b = self._cfg["Banco"]
        caminho_manual = b.get("Caminho", "").strip()
        if caminho_manual:
            return (config.dsn(self._cfg),
                    b.get("Usuario", "SYSDBA"),
                    b.get("Senha", ""))
        conx = ler_conexao.ler_principal() if sys.platform == "win32" else None
        if conx is not None:
            return conx.database, conx.usuario, conx.senha
        # ultimo recurso: o que estiver no ini do monitor
        return (config.dsn(self._cfg),
                b.get("Usuario", "SYSDBA"),
                b.get("Senha", ""))

    def conectar(self) -> None:
        if self._con is not None:
            return
        # Firebird e opcional: sem o fdb, o agente ainda registra e envia ao site.
        import fdb

        b = self._cfg["Banco"]
        dsn, usuario, senha = self._resolver_conexao()
        self._con = fdb.connect(
            dsn=dsn,
            user=usuario,
            password=senha,
            charset=b.get("Charset", "WIN1252"),
            fb_library_name=b.get("BibliotecaCliente") or None,
            sql_dialect=1,
        )

    def fechar(self) -> None:
        if self._con is not None:
            try:
                self._con.close()
            finally:
                self._con = None

    def resolver_cd_usuario(self, maquina: str, usuario_win: str) -> int | None:
        """Casa a maquina + usuario do Windows com o CD_USUARIO do JustiSOFT
        pela tabela MONITOR_MAQUINA. Se nao houver vinculo, devolve None, e o
        registro sobe com CD_USUARIO nulo ate o administrador vincular na tela."""
        cur = self._con.cursor()
        cur.execute(
            "SELECT CD_USUARIO FROM MONITOR_MAQUINA "
            "WHERE UPPER(DS_MAQUINA) = ? AND UPPER(DS_USUARIO_WINDOWS) = ? "
            "AND COALESCE(ATIVO, 'S') = 'S'",
            (maquina.upper(), usuario_win.upper()),
        )
        row = cur.fetchone()
        return row[0] if row else None

    def garantir_maquina(self, maquina: str, usuario_win: str) -> None:
        """Cria o vinculo da maquina se ainda nao existe (sem CD_USUARIO)."""
        cur = self._con.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM MONITOR_MAQUINA "
            "WHERE UPPER(DS_MAQUINA) = ? AND UPPER(DS_USUARIO_WINDOWS) = ?",
            (maquina.upper(), usuario_win.upper()),
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                "INSERT INTO MONITOR_MAQUINA "
                "(DS_MAQUINA, DS_USUARIO_WINDOWS, ATIVO, CIENCIA_ACEITA) "
                "VALUES (?, ?, 'S', 'N')",
                (maquina, usuario_win),
            )
            self._con.commit()

    def registrar_ciencia(self, maquina: str, usuario_win: str) -> None:
        cur = self._con.cursor()
        cur.execute(
            "UPDATE MONITOR_MAQUINA SET CIENCIA_ACEITA = 'S', "
            "DT_CIENCIA = ? WHERE UPPER(DS_MAQUINA) = ? "
            "AND UPPER(DS_USUARIO_WINDOWS) = ?",
            (datetime.now(), maquina.upper(), usuario_win.upper()),
        )
        self._con.commit()

    def ciencia_aceita(self, maquina: str, usuario_win: str) -> bool:
        """True se este par maquina + usuario do Windows ja aceitou o termo.
        O aceite e por usuario: dois usuarios da mesma maquina sao linhas
        distintas em MONITOR_MAQUINA e aceitam cada um por si."""
        cur = self._con.cursor()
        cur.execute(
            "SELECT CIENCIA_ACEITA FROM MONITOR_MAQUINA "
            "WHERE UPPER(DS_MAQUINA) = ? AND UPPER(DS_USUARIO_WINDOWS) = ?",
            (maquina.upper(), usuario_win.upper()),
        )
        row = cur.fetchone()
        return bool(row) and (row[0] or "").upper() == "S"

    def inserir_atividade(self, blocos: list[dict], cd_usuario: int | None) -> None:
        cur = self._con.cursor()
        for b in blocos:
            cur.execute(
                "INSERT INTO MONITOR_ATIVIDADE "
                "(CD_USUARIO, DS_MAQUINA, DS_USUARIO_WINDOWS, DT_INICIO, DT_FIM, "
                " QT_SEGUNDOS, DS_PROCESSO, DS_TITULO, DS_CATEGORIA, OCIOSO) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    cd_usuario,
                    b.get("maquina"),
                    b.get("usuario_win"),
                    datetime.fromisoformat(b["dt_inicio"]),
                    datetime.fromisoformat(b["dt_fim"]),
                    int(b.get("segundos", 0)),
                    b.get("processo"),
                    b.get("titulo"),
                    b.get("categoria"),
                    "S" if b.get("ocioso") else "N",
                ),
            )
        self._con.commit()

    def consultar_atividade_dia(self, maquina: str, usuario_win: str,
                                dia) -> list[dict]:
        """Blocos de atividade do dia para esta maquina/usuario Windows.
        Dialeto 1: faixa de TIMESTAMP, nunca CAST AS DATE."""
        from datetime import datetime, time, timedelta
        ini = datetime.combine(dia, time.min)
        fim = ini + timedelta(days=1)
        cur = self._con.cursor()
        cur.execute(
            "SELECT DT_INICIO, DT_FIM, QT_SEGUNDOS, DS_PROCESSO, DS_TITULO, "
            "DS_CATEGORIA, OCIOSO FROM MONITOR_ATIVIDADE "
            "WHERE UPPER(DS_MAQUINA) = ? AND UPPER(DS_USUARIO_WINDOWS) = ? "
            "AND DT_INICIO >= ? AND DT_INICIO < ? ORDER BY DT_INICIO",
            (maquina.upper(), usuario_win.upper(), ini, fim),
        )
        cols = [d[0].lower() for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def consultar_sessao_dia(self, maquina: str, usuario_win: str,
                             dia) -> list[dict]:
        from datetime import datetime, time, timedelta
        ini = datetime.combine(dia, time.min)
        fim = ini + timedelta(days=1)
        cur = self._con.cursor()
        cur.execute(
            "SELECT DT_EVENTO, TIPO_EVENTO, DS_OBSERVACAO FROM MONITOR_SESSAO "
            "WHERE UPPER(DS_MAQUINA) = ? AND UPPER(DS_USUARIO_WINDOWS) = ? "
            "AND DT_EVENTO >= ? AND DT_EVENTO < ? ORDER BY DT_EVENTO",
            (maquina.upper(), usuario_win.upper(), ini, fim),
        )
        cols = [d[0].lower() for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def inserir_sessao(self, eventos: list[dict], cd_usuario: int | None) -> None:
        cur = self._con.cursor()
        for e in eventos:
            cur.execute(
                "INSERT INTO MONITOR_SESSAO "
                "(CD_USUARIO, DS_MAQUINA, DS_USUARIO_WINDOWS, DT_EVENTO, "
                " TIPO_EVENTO, DS_OBSERVACAO) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    cd_usuario,
                    e.get("maquina"),
                    e.get("usuario_win"),
                    datetime.fromisoformat(e["dt_evento"]),
                    e.get("tipo_evento"),
                    e.get("observacao"),
                ),
            )
        self._con.commit()
