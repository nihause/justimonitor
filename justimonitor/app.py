"""JustiMonitor, bandeja do sistema.

Monitoramento TRANSPARENTE de uso da maquina:
  - icone fixo na bandeja (o funcionario ve que esta ativo)
  - termo de ciencia no primeiro uso (por usuario do Windows), registrado no
    banco em MONITOR_MAQUINA.CIENCIA_ACEITA
  - menu "Ver o que esta sendo registrado hoje" e "Sobre o monitoramento"
Registra aplicativo ativo e tempo. NAO registra teclas, tela ou conteudo. O
suporte remoto (ver a tela e assumir o controle) e feito a parte, pelo
MeshCentral, sempre com aviso na tela do funcionario; o termo abaixo cobre isso.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import time
import tkinter as tk
from datetime import date
from tkinter import scrolledtext

import webbrowser
from tkinter import messagebox
from urllib.parse import urlsplit

if sys.platform == "win32":
    import pystray
    from PIL import Image, ImageDraw
    from . import sessao_win
else:
    from . import captura_linux

from . import agente as agente_mod
from . import banco as banco_mod
from . import atualizacao, config, instalacao, produtividade, spool

PASTA_MONITOR = config.PASTA_PADRAO

TEXTO_CIENCIA = (
    "MONITORAMENTO DE USO DO EQUIPAMENTO E SUPORTE REMOTO\n\n"
    "Este computador pertence ao escritorio e seu uso e monitorado para fins "
    "de organizacao do trabalho e seguranca da informacao.\n\n"
    "O JustiMonitor registra, enquanto voce usa a maquina:\n"
    "  - qual aplicativo esta em primeiro plano e o titulo da janela;\n"
    "  - o tempo de uso de cada aplicativo;\n"
    "  - periodos sem atividade de mouse ou teclado;\n"
    "  - inicio e fim da jornada, bloqueio e desbloqueio da tela.\n\n"
    "O JustiMonitor NAO registra as teclas digitadas, NAO le o conteudo da "
    "tela e NAO captura imagens da tela.\n\n"
    "SUPORTE REMOTO\n"
    "Para dar suporte, um administrador do escritorio pode, pela rede, "
    "visualizar a sua tela ao vivo. Pelo MeshCentral, tambem pode assumir o controle do mouse e do teclado "
    "desta maquina. Isso acontece sempre de forma transparente: enquanto a sua "
    "tela estiver sendo vista ou controlada, voce vera um aviso na propria "
    "tela. Pelo painel do JustiSOFT, cada solicitacao fica registrada (quem "
    "acessou, quando e com que finalidade).\n\n"
    "O instalador baixado no site tambem instala o agente do MeshCentral, um "
    "servico do Windows que inicia com o computador e permite esse acesso. O "
    "Windows pede permissao de administrador para isso, e fechar o JustiMonitor "
    "nao remove esse servico.\n\n"
    "A opcao Tela ao vivo abre o navegador e pede sua autorizacao a cada sessao.\n\n"
    "ENVIO AO PAINEL DA RODSOFT\n"
    "Quando configurado pelo escritorio, o registro acima (aplicativos, titulos "
    "de janela, horarios e tempo ocioso) e enviado periodicamente, pela internet "
    "e com conexao segura, ao painel da RODSOFT (rodsoft.com.br), ligado ao seu "
    "usuario. Voce ve o seu registro no icone ao lado do relogio; "
    "administradores autorizados veem o da equipe no painel.\n\n"
    "Este aceite vale para o seu usuario nesta maquina.\n\n"
    "Ao clicar em 'Estou ciente e de acordo', voce declara ciencia deste "
    "monitoramento e do suporte remoto descrito acima."
)


def _marca_ciencia(usuario_win: str) -> str:
    """Caminho do flag de aceite, POR USUARIO do Windows. Antes era um unico
    arquivo por maquina, e o segundo usuario da mesma maquina nunca via o termo.
    """
    seguro = re.sub(r"[^A-Za-z0-9_.-]", "_", usuario_win or "sem_usuario")
    return os.path.join(PASTA_MONITOR, f"ciencia_aceita_{seguro}.flag")


def _icone() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=(33, 99, 173, 255))
    d.ellipse((22, 22, 42, 42), fill=(255, 255, 255, 255))
    d.line((32, 32, 32, 16), fill=(255, 255, 255, 255), width=4)
    d.line((32, 32, 46, 38), fill=(255, 255, 255, 255), width=4)
    return img


class JustiMonitorApp:
    def __init__(self):
        self.cfg = config.carregar()
        self.agente = agente_mod.Agente(self.cfg)
        if sys.platform != "win32":
            return
        self.notificador = sessao_win.NotificadorSessao(
            self.agente.registrar_evento_externo
        )
        self.icone = pystray.Icon(
            "justimonitor",
            _icone(),
            "JustiMonitor - monitoramento ativo",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "Ver computadores da equipe", self._painel_equipe,
                    visible=bool(self._url_painel())),
                pystray.MenuItem("Meu relatorio do dia", self._meu_relatorio,
                                 default=True),
                pystray.MenuItem("Ver o que esta sendo registrado hoje",
                                 self._ver_hoje),
                pystray.MenuItem("Sobre o monitoramento", self._sobre),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Tela ao vivo", self._ao_vivo),
                pystray.MenuItem("Sair", self._sair),
            ),
        )

    # --- ciencia ---------------------------------------------------------
    def _marca_termo_site(self) -> str:
        return _marca_ciencia(self.agente.usuario_win) + ".rodsoft"

    def _ja_aceitou(self) -> bool:
        # O envio a RODSOFT exige aceite do termo atual. O aceite antigo, do
        # banco ou do site de Produtividade, nao basta.
        if produtividade.configurado(self.cfg):
            return os.path.exists(self._marca_termo_site())
        # Aceite por usuario do Windows: o flag local e o caminho rapido.
        if os.path.exists(_marca_ciencia(self.agente.usuario_win)):
            return True
        # Fallback: se o banco ja tem o aceite desta maquina + usuario (flag
        # apagado, reinstalacao), nao pede de novo. Banco fora do ar: trata
        # como ainda nao aceito e pede o termo, que e o lado seguro.
        try:
            bd = banco_mod.Banco(self.cfg)
            try:
                bd.conectar()
                return bd.ciencia_aceita(self.agente.maquina,
                                         self.agente.usuario_win)
            finally:
                bd.fechar()
        except Exception:
            return False

    def _pedir_ciencia(self) -> bool:
        aceitou = {"ok": False}
        root = tk.Tk()
        root.title("JustiMonitor")
        root.geometry("560x520")
        root.resizable(False, False)

        txt = scrolledtext.ScrolledText(root, wrap=tk.WORD, font=("Segoe UI", 10))
        txt.insert(tk.END, self._texto_ciencia())
        txt.configure(state=tk.DISABLED)
        txt.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        barra = tk.Frame(root)
        barra.pack(fill=tk.X, padx=12, pady=(0, 12))

        def aceitar():
            aceitou["ok"] = True
            root.destroy()

        def recusar():
            root.destroy()

        tk.Button(barra, text="Estou ciente e de acordo", command=aceitar,
                  width=26).pack(side=tk.RIGHT)
        tk.Button(barra, text="Fechar", command=recusar,
                  width=12).pack(side=tk.RIGHT, padx=8)
        root.mainloop()

        if aceitou["ok"]:
            self._registrar_aceite()
        return aceitou["ok"]

    def _registrar_aceite(self) -> None:
        marca = _marca_ciencia(self.agente.usuario_win)
        os.makedirs(os.path.dirname(marca), exist_ok=True)
        for arquivo in (marca, self._marca_termo_site()):
            with open(arquivo, "w", encoding="utf-8") as fp:
                fp.write(date.today().isoformat())
        self.agente.registrar_evento_externo("CIENCIA", "Termo aceito")
        # Grava o aceite no banco (CIENCIA_ACEITA = 'S'). Se o banco estiver
        # fora, o flag local ja vale; o aceite fica sem gravar no banco ate
        # a proxima vez com banco no ar, mas o funcionario nao e reperguntado.
        try:
            bd = banco_mod.Banco(self.cfg)
            try:
                bd.conectar()
                bd.garantir_maquina(self.agente.maquina,
                                    self.agente.usuario_win)
                bd.registrar_ciencia(self.agente.maquina,
                                    self.agente.usuario_win)
            finally:
                bd.fechar()
        except Exception:
            pass

    # --- menu ------------------------------------------------------------
    def _ver_hoje(self, *_):
        threading.Thread(target=self._janela_hoje, daemon=True).start()

    def _janela_hoje(self):
        # tambem conta o que ja subiu, relendo o arquivo inteiro
        linhas = []
        totais: dict[str, int] = {}
        caminho = os.path.join(spool.PASTA_SPOOL,
                               f"atividade_{date.today().isoformat()}.jsonl")
        import json
        if os.path.exists(caminho):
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
                        continue
                    seg = int(o.get("segundos", 0))
                    proc = o.get("processo") or "(sem janela)"
                    totais[proc] = totais.get(proc, 0) + seg

        root = tk.Tk()
        root.title("JustiMonitor - registrado hoje")
        root.geometry("520x460")
        txt = scrolledtext.ScrolledText(root, wrap=tk.WORD, font=("Consolas", 10))
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        if not totais:
            txt.insert(tk.END, "Nada registrado hoje ainda.")
        else:
            txt.insert(tk.END, "Tempo por aplicativo hoje:\n\n")
            for proc, seg in sorted(totais.items(), key=lambda x: -x[1]):
                m = seg // 60
                s = seg % 60
                txt.insert(tk.END, f"  {proc:<28} {m:>3}min {s:02d}s\n")
            txt.insert(tk.END,
                       "\n\nRegistramos aplicativo e tempo, nunca o que voce "
                       "digita ou o conteudo da tela.")
        txt.configure(state=tk.DISABLED)
        root.mainloop()

    def _meu_relatorio(self, *_):
        from . import relatorio
        threading.Thread(
            target=lambda: relatorio.abrir_relatorio(self.cfg), daemon=True
        ).start()

    def _url_painel(self) -> str:
        url = self.cfg.get("Produtividade", "UrlPainel", fallback="").strip()
        return url if url.startswith(("https://", "http://")) else ""

    def _painel_equipe(self, *_):
        # Quem controla o acesso e o login do site, nao este menu.
        webbrowser.open(self._url_painel())

    def _sobre(self, *_):
        threading.Thread(target=self._janela_sobre, daemon=True).start()

    def _janela_sobre(self):
        root = tk.Tk()
        root.title("Sobre o monitoramento")
        root.geometry("560x520")
        txt = scrolledtext.ScrolledText(root, wrap=tk.WORD, font=("Segoe UI", 10))
        txt.insert(tk.END, self._texto_ciencia())
        txt.configure(state=tk.DISABLED)
        txt.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        root.mainloop()

    def _texto_ciencia(self):
        if sys.platform == "win32":
            return TEXTO_CIENCIA
        return TEXTO_CIENCIA.replace(
            "inicio e fim da jornada, bloqueio e desbloqueio da tela",
            "inicio e fim do agente",
        )

    def _ao_vivo(self, *_):
        url = self.cfg.get("AoVivo", "UrlBase", fallback="").strip()
        try:
            partes = urlsplit(url)
            valida = bool(partes.hostname) and (
                partes.scheme == "https" or
                partes.scheme == "http" and partes.hostname in {"localhost", "127.0.0.1"}
            )
        except ValueError:
            valida = False
        if valida and webbrowser.open(url):
            return
        messagebox.showinfo("Tela ao vivo",
                            "Configure [AoVivo] UrlBase no arquivo " + config.INI_PADRAO)

    def _rodar_linux(self):
        try:
            captura_linux.verificar()
        except Exception as erro:
            ativo = False
            status = f"Registro de aplicativos indispon?vel. {erro}"
        else:
            ativo = self._ja_aceitou() or self._pedir_ciencia()
            status = "Registro de aplicativos ativo." if ativo else "Registro de aplicativos desativado."

        root = tk.Tk()
        root.title("JustiMonitor")
        tk.Label(root, text=status, wraplength=470, justify=tk.LEFT).pack(padx=20, pady=16)
        tk.Button(root, text="Tela ao vivo", command=self._ao_vivo).pack(pady=6)
        if ativo:
            tk.Button(root, text="Meu relat?rio do dia", command=self._meu_relatorio).pack(pady=6)
            thread = threading.Thread(target=self.agente.executar)
            thread.start()
        tk.Button(root, text="Sair", command=root.destroy).pack(pady=(6, 16))
        try:
            root.mainloop()
        finally:
            self.agente.parar()

    def _vigiar_atualizacao(self):
        """Confere a versao no site 1 minuto depois de abrir e a cada 6 horas."""
        if not (atualizacao.pode_atualizar() and produtividade.configurado(self.cfg)):
            return
        espera = 60
        while True:
            time.sleep(espera)
            espera = atualizacao.INTERVALO_SEG
            try:
                script = atualizacao.preparar(self.cfg)
            except Exception:
                continue  # sem rede ou site fora: tenta de novo na proxima
            if script:
                atualizacao.iniciar_troca(script)
                self._sair()
                return

    def _sair(self, *_):
        self.agente.parar()
        self.notificador.parar()
        self.icone.stop()

    # --- execucao --------------------------------------------------------
    def rodar(self):
        if sys.platform != "win32":
            self._rodar_linux()
            return
        if not self._ja_aceitou():
            if not self._pedir_ciencia():
                # sem ciencia, nao inicia a captura
                return
        self.notificador.start()
        t = threading.Thread(target=self.agente.executar, daemon=True)
        t.start()
        threading.Thread(target=self._vigiar_atualizacao, daemon=True).start()
        self.icone.run()


def _instalar(codigo: str) -> None:
    """Primeira execucao do arquivo baixado no site. O aceite vem antes de
    qualquer instalacao ou envio."""
    app = JustiMonitorApp()
    if not app._pedir_ciencia():
        return
    raiz = tk.Tk()
    raiz.withdraw()
    try:
        url = instalacao.url_api_padrao()
        # Copia antes de usar o codigo: se falhar, o download continua valendo.
        destino = instalacao.instalar_programa()
        dados = instalacao.resgatar(url, codigo, app.agente.maquina)
        instalacao.gravar_config(url, dados)
        instalacao.abrir(destino)
        tela = instalacao.instalar_tela(url, dados)
        messagebox.showinfo(
            "JustiMonitor",
            f"Instalado para {dados.get('nome', '')}.\n\nO icone fica ao lado do "
            f"relogio e o programa inicia junto com o Windows.\n\n{tela}",
            parent=raiz)
    except Exception as erro:
        messagebox.showerror("JustiMonitor", f"Nao foi possivel instalar.\n\n{erro}",
                             parent=raiz)
    finally:
        raiz.destroy()


def _registrar(argumentos: list[str]) -> int:
    """Chamado pelo instalador (instalador/JustiMonitor.iss) depois que a pessoa
    aceitou o termo na propria tela dele. Liga este computador ao codigo e
    escreve no arquivo de resultado a frase que o instalador mostra."""
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--registrar", required=True)
    p.add_argument("--termo-aceito", action="store_true", required=True)
    p.add_argument("--resultado", required=True)
    a = p.parse_args(argumentos)
    try:
        app = JustiMonitorApp()
        url = instalacao.url_api_padrao()
        dados = instalacao.resgatar(url, a.registrar.strip().lower(), app.agente.maquina)
        instalacao.gravar_config(url, dados)
        app.cfg = config.carregar()
        app._registrar_aceite()
        frase = (f"Computador ligado a {dados.get('nome', '')}.\r\n"
                 + instalacao.instalar_tela(url, dados))
        codigo = 0
    except Exception as erro:
        frase, codigo = str(erro), 1
    with open(a.resultado, "w", encoding="mbcs", errors="replace", newline="") as fp:
        fp.write(frase)
    return codigo


def main():
    if "--registrar" in sys.argv:
        sys.exit(_registrar(sys.argv[1:]))
    codigo = instalacao.codigo_de_instalacao()
    if codigo:
        _instalar(codigo)
        return
    JustiMonitorApp().rodar()


if __name__ == "__main__":
    main()
