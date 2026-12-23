"""Dados da Central no Firebird: producao do dia, vinculo e auditoria.

Firebird dialeto 1: faixa de TIMESTAMP, nunca CAST AS DATE.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, time, timedelta


@contextmanager
def _conexao(cfg):
    from .. import banco as banco_mod  # importa o fdb so quando for usar

    bd = banco_mod.Banco(cfg)
    try:
        bd.conectar()
        yield bd._con
    finally:
        bd.fechar()


def _faixa(dia: date) -> tuple[datetime, datetime]:
    inicio = datetime.combine(dia, time.min)
    return inicio, inicio + timedelta(days=1)


def _linhas(cursor) -> list[dict]:
    colunas = [d[0].lower() for d in cursor.description]
    return [dict(zip(colunas, linha)) for linha in cursor.fetchall()]


def resumo_do_dia(cfg) -> list[dict]:
    """Uma entrada por maquina + usuario: vinculo, tempos e ultimo aplicativo."""
    inicio, fim = _faixa(date.today())
    with _conexao(cfg) as con:
        cur = con.cursor()
        cur.execute(
            "SELECT CD_MONITOR_MAQUINA, DS_MAQUINA, DS_USUARIO_WINDOWS, "
            "CD_USUARIO, DS_USUARIO, DS_MESH_NODEID FROM MONITOR_MAQUINA "
            "WHERE COALESCE(ATIVO, 'S') = 'S'")
        maquinas = _linhas(cur)
        cur.execute(
            "SELECT DS_MAQUINA, DS_USUARIO_WINDOWS, DT_FIM, QT_SEGUNDOS, "
            "DS_PROCESSO, OCIOSO FROM MONITOR_ATIVIDADE "
            "WHERE DT_INICIO >= ? AND DT_INICIO < ? ORDER BY DT_INICIO",
            (inicio, fim))
        atividades = _linhas(cur)
    return consolidar(maquinas, atividades)


def consolidar(maquinas: list[dict], atividades: list[dict]) -> list[dict]:
    def chave(item):
        return ((item["ds_maquina"] or "").upper(),
                (item["ds_usuario_windows"] or "").upper())

    por_chave = {}
    for m in maquinas:
        m.update(ativo=0, ocioso_seg=0, aplicativo="", ultimo=None)
        por_chave[chave(m)] = m
    for a in atividades:
        m = por_chave.get(chave(a))
        if m is None:
            continue
        campo = "ocioso_seg" if a["ocioso"] == "S" else "ativo"
        m[campo] += int(a["qt_segundos"] or 0)
        m["ultimo"] = a["dt_fim"]
        m["aplicativo"] = a["ds_processo"] or ""
    return list(por_chave.values())


def escolher_vinculo(resumo: list[dict], node_id: str, nome_maquina: str) -> dict | None:
    """Casa o computador do MeshCentral com MONITOR_MAQUINA: primeiro pelo node
    id gravado, depois pelo nome. Com varios usuarios, vale o mais recente."""
    candidatos = [m for m in resumo
                  if (m.get("ds_mesh_nodeid") or "").split("/")[-1] == node_id.split("/")[-1]]
    if not candidatos:
        candidatos = [m for m in resumo
                      if not m.get("ds_mesh_nodeid")
                      and (m.get("ds_maquina") or "").upper() == nome_maquina.upper()]
    if not candidatos:
        return None
    return max(candidatos, key=lambda m: m.get("ultimo") or datetime.min)


def historico_do_dia(cfg, maquina: str, usuario_win: str, dia: date) -> list[dict]:
    from .. import banco as banco_mod

    bd = banco_mod.Banco(cfg)
    try:
        bd.conectar()
        return bd.consultar_atividade_dia(maquina, usuario_win, dia)
    finally:
        bd.fechar()


def registrar_acesso(cfg, tipo: str, maquina: str, usuario_win: str,
                     cd_admin: int | None, motivo: str) -> None:
    """Grava em MONITOR_ACESSO_REMOTO. A PK segue o padrao do JustiSOFT
    (MAX+1 com nova tentativa), o mesmo usado pela tela tMonitorRemoto."""
    with _conexao(cfg) as con:
        for tentativa in range(5):
            cur = con.cursor()
            try:
                cur.execute("SELECT COALESCE(MAX(CD_MONITOR_ACESSO), 0) + 1 "
                            "FROM MONITOR_ACESSO_REMOTO")
                codigo = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO MONITOR_ACESSO_REMOTO "
                    "(CD_MONITOR_ACESSO, CD_USUARIO_ADMIN, DS_MAQUINA, "
                    "DS_USUARIO_WINDOWS, TIPO_ACESSO, DT_INICIO, DS_MOTIVO) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (codigo, cd_admin, maquina[:60], usuario_win[:60], tipo[:20],
                     datetime.now(), motivo[:250]))
                con.commit()
                return
            except Exception:
                con.rollback()
                if tentativa == 4:
                    raise


def salvar_vinculo(cfg, cd_monitor_maquina: int, cd_usuario: int | None,
                   node_id: str) -> None:
    with _conexao(cfg) as con:
        con.cursor().execute(
            "UPDATE MONITOR_MAQUINA SET CD_USUARIO = ?, DS_MESH_NODEID = ? "
            "WHERE CD_MONITOR_MAQUINA = ?",
            (cd_usuario, node_id[:80] or None, cd_monitor_maquina))
        con.commit()
