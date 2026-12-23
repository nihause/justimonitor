"""Relatorio do dia para o proprio usuario.

Gera um HTML com o resumo do que foi feito hoje nesta maquina: tempo ativo x
ocioso, ranking de aplicativos, tempo por categoria e a linha do tempo. Abre no
navegador. Le do Firebird; se o banco estiver fora do ar, cai no spool local,
assim o funcionario sempre consegue ver o proprio dia.
"""
from __future__ import annotations

import html
import json
import os
import tempfile
import webbrowser
from datetime import date, datetime

from . import banco as banco_mod
from . import captura, categoria, spool


def _fmt_dur(seg: int) -> str:
    seg = int(seg)
    h, resto = divmod(seg, 3600)
    m, s = divmod(resto, 60)
    if h:
        return f"{h}h {m:02d}min"
    if m:
        return f"{m}min {s:02d}s"
    return f"{s}s"


def _carregar_do_banco(cfg, maquina, usuario_win, dia):
    bd = banco_mod.Banco(cfg)
    try:
        bd.conectar()
        ativ = bd.consultar_atividade_dia(maquina, usuario_win, dia)
        sess = bd.consultar_sessao_dia(maquina, usuario_win, dia)
        return ativ, sess, "banco"
    finally:
        bd.fechar()


def _carregar_do_spool(dia):
    """Fallback: le o .jsonl do dia e devolve no mesmo formato do banco."""
    caminho = os.path.join(spool.PASTA_SPOOL,
                           f"atividade_{dia.isoformat()}.jsonl")
    ativ, sess = [], []
    if not os.path.exists(caminho):
        return ativ, sess
    with open(caminho, encoding="utf-8") as fp:
        for linha in fp:
            linha = linha.strip()
            if not linha:
                continue
            try:
                o = json.loads(linha)
            except json.JSONDecodeError:
                continue
            if o.get("_tipo") == "sessao":
                sess.append({
                    "dt_evento": datetime.fromisoformat(o["dt_evento"]),
                    "tipo_evento": o.get("tipo_evento"),
                    "ds_observacao": o.get("observacao"),
                })
            else:
                ativ.append({
                    "dt_inicio": datetime.fromisoformat(o["dt_inicio"]),
                    "dt_fim": datetime.fromisoformat(o["dt_fim"]),
                    "qt_segundos": int(o.get("segundos", 0)),
                    "ds_processo": o.get("processo"),
                    "ds_titulo": o.get("titulo"),
                    "ds_categoria": o.get("categoria"),
                    "ocioso": "S" if o.get("ocioso") else "N",
                })
    return ativ, sess


def _barras(itens: list[tuple[str, int]], total: int) -> str:
    linhas = []
    for nome, seg in itens:
        pct = (seg / total * 100) if total else 0
        linhas.append(
            f'<div class="linha"><div class="rot">{html.escape(nome)}</div>'
            f'<div class="barra"><div class="preenche" style="width:{pct:.1f}%">'
            f'</div></div><div class="val">{_fmt_dur(seg)}</div></div>'
        )
    return "\n".join(linhas) or '<p class="vazio">Nada registrado.</p>'


def _timeline(ativ: list[dict]) -> str:
    if not ativ:
        return '<p class="vazio">Sem atividade registrada.</p>'
    linhas = []
    for a in ativ:
        ini = a["dt_inicio"].strftime("%H:%M")
        fim = a["dt_fim"].strftime("%H:%M")
        proc = a.get("ds_processo") or "(sem janela)"
        titulo = (a.get("ds_titulo") or "").strip()
        ocioso = (a.get("ocioso") == "S")
        cls = "ocioso" if ocioso else ""
        tag = " · ocioso" if ocioso else ""
        linhas.append(
            f'<div class="ev {cls}"><span class="hora">{ini}&ndash;{fim}</span>'
            f'<span class="proc">{html.escape(proc)}</span>'
            f'<span class="tit">{html.escape(titulo[:80])}{tag}</span></div>'
        )
    return "\n".join(linhas)


def gerar_html(cfg, dia: date | None = None) -> str:
    dia = dia or date.today()
    maquina = captura.nome_maquina()
    usuario_win = captura.usuario_windows()

    fonte = "spool"
    try:
        ativ, sess, fonte = _carregar_do_banco(cfg, maquina, usuario_win, dia)
    except Exception:
        ativ, sess = _carregar_do_spool(dia)

    total = sum(int(a.get("qt_segundos", 0)) for a in ativ)
    total_ocioso = sum(int(a.get("qt_segundos", 0)) for a in ativ
                       if a.get("ocioso") == "S")
    total_ativo = total - total_ocioso

    por_app: dict[str, int] = {}
    por_cat: dict[str, int] = {}
    for a in ativ:
        seg = int(a.get("qt_segundos", 0))
        if a.get("ocioso") == "S":
            continue  # ranking so de tempo ativo
        proc = a.get("ds_processo") or "(sem janela)"
        cat = a.get("ds_categoria") or categoria.classificar(proc)
        por_app[proc] = por_app.get(proc, 0) + seg
        por_cat[cat] = por_cat.get(cat, 0) + seg

    top_app = sorted(por_app.items(), key=lambda x: -x[1])[:15]
    top_cat = sorted(por_cat.items(), key=lambda x: -x[1])

    primeira = ativ[0]["dt_inicio"].strftime("%H:%M") if ativ else "--:--"
    ultima = ativ[-1]["dt_fim"].strftime("%H:%M") if ativ else "--:--"

    aviso_fonte = ("" if fonte == "banco" else
                   '<div class="nota">Mostrando dados locais desta maquina '
                   '(o servidor nao respondeu agora). Vao sincronizar sozinhos.</div>')

    return f"""<!doctype html>
<html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Meu dia - {dia.strftime('%d/%m/%Y')}</title>
<style>
  :root {{
    --bg:#f5f6f8; --card:#fff; --tinta:#1b2733; --suave:#6b7785;
    --azul:#2163ad; --barra:#e3e8ee; --ocioso:#c9ced6;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#11151a; --card:#1b212a; --tinta:#e7ecf2; --suave:#95a1b0;
      --azul:#4a90d9; --barra:#2a323d; --ocioso:#3a4250; }}
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--tinta);
    font-family:"Segoe UI",system-ui,sans-serif; padding:24px; }}
  .topo {{ max-width:860px; margin:0 auto 16px; }}
  h1 {{ font-size:20px; margin:0 0 2px; }}
  .sub {{ color:var(--suave); font-size:13px; }}
  .grade {{ max-width:860px; margin:0 auto; display:grid; gap:16px;
    grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); }}
  .card {{ background:var(--card); border-radius:12px; padding:16px 18px;
    box-shadow:0 1px 3px rgba(0,0,0,.08); }}
  .card.largo {{ grid-column:1/-1; }}
  .num {{ font-size:26px; font-weight:600; }}
  .rotgrande {{ color:var(--suave); font-size:12px; text-transform:uppercase;
    letter-spacing:.04em; }}
  h2 {{ font-size:14px; margin:0 0 12px; color:var(--suave);
    text-transform:uppercase; letter-spacing:.04em; }}
  .linha {{ display:flex; align-items:center; gap:10px; margin:6px 0;
    font-size:13px; }}
  .rot {{ width:150px; overflow:hidden; text-overflow:ellipsis;
    white-space:nowrap; }}
  .barra {{ flex:1; background:var(--barra); border-radius:6px; height:14px; }}
  .preenche {{ background:var(--azul); height:100%; border-radius:6px; }}
  .val {{ width:90px; text-align:right; color:var(--suave); }}
  .ev {{ display:flex; gap:12px; font-size:13px; padding:4px 0;
    border-bottom:1px solid var(--barra); }}
  .ev.ocioso {{ opacity:.55; }}
  .hora {{ width:100px; color:var(--suave); font-variant-numeric:tabular-nums; }}
  .proc {{ width:150px; font-weight:600; }}
  .tit {{ flex:1; color:var(--suave); overflow:hidden; text-overflow:ellipsis;
    white-space:nowrap; }}
  .vazio {{ color:var(--suave); font-size:13px; }}
  .nota {{ max-width:860px; margin:0 auto 16px; background:#fff6e0;
    color:#7a5b00; padding:10px 14px; border-radius:8px; font-size:13px; }}
  .rodape {{ max-width:860px; margin:18px auto 0; color:var(--suave);
    font-size:12px; }}
</style></head>
<body>
  <div class="topo">
    <h1>Meu dia</h1>
    <div class="sub">{usuario_win} em {maquina} &middot; {dia.strftime('%d/%m/%Y')}</div>
  </div>
  {aviso_fonte}
  <div class="grade">
    <div class="card"><div class="rotgrande">Tempo ativo</div>
      <div class="num">{_fmt_dur(total_ativo)}</div></div>
    <div class="card"><div class="rotgrande">Tempo ocioso</div>
      <div class="num">{_fmt_dur(total_ocioso)}</div></div>
    <div class="card"><div class="rotgrande">Da maquina</div>
      <div class="num" style="font-size:18px">{primeira} &ndash; {ultima}</div></div>

    <div class="card largo"><h2>Tempo por aplicativo (ativo)</h2>
      {_barras(top_app, total_ativo)}</div>
    <div class="card largo"><h2>Tempo por categoria</h2>
      {_barras(top_cat, total_ativo)}</div>
    <div class="card largo"><h2>Linha do tempo</h2>
      {_timeline(ativ)}</div>
  </div>
  <div class="rodape">Registramos aplicativo ativo e tempo de uso. Nunca o que
  voce digita, nem o conteudo da tela.</div>
</body></html>"""


def abrir_relatorio(cfg, dia: date | None = None) -> str:
    conteudo = gerar_html(cfg, dia)
    destino = os.path.join(tempfile.gettempdir(),
                           f"justimonitor_meu_dia_{(dia or date.today()).isoformat()}.html")
    with open(destino, "w", encoding="utf-8") as fp:
        fp.write(conteudo)
    webbrowser.open(f"file:///{destino.replace(os.sep, '/')}")
    return destino
