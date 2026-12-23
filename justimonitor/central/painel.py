"""Janela da Central: lista de computadores com menu no botao direito.

Rede e banco rodam em threads. Os resultados voltam pela fila, porque o Tkinter
so pode ser tocado pela thread principal.
"""
from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from datetime import date, datetime
from tkinter import messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from .. import config
from . import dados
from .mesh import CONTROLE, VISUALIZACAO, Mesh

INTERVALO_MS = 15000

COLUNAS = (
    ("nome", "Computador", 160), ("usuario", "Usuario", 150),
    ("sistema", "Sistema", 190), ("ip", "IP", 110), ("estado", "Estado", 70),
    ("visto", "Ultima atividade", 110), ("app", "Ultimo aplicativo", 150),
    ("ativo", "Ativo hoje", 80), ("ocioso", "Ocioso hoje", 80),
)


def duracao(segundos: int) -> str:
    horas, resto = divmod(int(segundos), 3600)
    return f"{horas}h {resto // 60:02d}min"


class Central:
    def __init__(self, raiz: tk.Tk):
        self.raiz = raiz
        self.cfg = config.carregar()
        self.mesh = Mesh(self.cfg)
        cd = self.cfg.get("Central", "CdUsuarioAdmin", fallback="").strip()
        self.cd_admin = int(cd) if cd.isdigit() else None
        self.fila: queue.Queue = queue.Queue()
        self.computadores: dict = {}
        self.vinculos: dict = {}
        self.consultando = False

        raiz.title("JustiMonitor - Central de computadores")
        raiz.geometry("1180x520")
        quadro = ttk.Frame(raiz)
        quadro.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        self.tabela = ttk.Treeview(quadro, columns=[c[0] for c in COLUNAS],
                                   show="headings", selectmode="browse")
        for chave, titulo, largura in COLUNAS:
            self.tabela.heading(chave, text=titulo)
            self.tabela.column(chave, width=largura, anchor=tk.W)
        barra = ttk.Scrollbar(quadro, command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=barra.set)
        barra.pack(side=tk.RIGHT, fill=tk.Y)
        self.tabela.pack(fill=tk.BOTH, expand=True)
        self.status = tk.StringVar(value="Conectando...")
        ttk.Label(raiz, textvariable=self.status).pack(fill=tk.X, padx=8, pady=(0, 6))

        self.menu = tk.Menu(raiz, tearoff=False)
        self.itens_online = []
        for rotulo, acao, precisa_online in (
            ("Visualizar tela ao vivo", lambda: self._acessar(VISUALIZACAO), True),
            ("Controlar computador remotamente", lambda: self._acessar(CONTROLE), True),
            (None, None, False),
            ("Informacoes do computador", self._informacoes, False),
            ("Aplicativos usados hoje", self._aplicativos, False),
            ("Historico de atividades", self._historico, False),
            ("Tempo de utilizacao", self._tempo, False),
            (None, None, False),
            ("Reiniciar computador...", self._reiniciar, True),
            ("Atualizar informacoes", self.atualizar, False),
            ("Configurar computador...", self._configurar, False),
        ):
            if rotulo is None:
                self.menu.add_separator()
                continue
            self.menu.add_command(label=rotulo, command=acao)
            if precisa_online:
                self.itens_online.append(self.menu.index(tk.END))
        self.tabela.bind("<Button-3>", self._abrir_menu)
        self.tabela.bind("<Double-1>", lambda _e: self._acessar(VISUALIZACAO))
        raiz.bind("<F5>", lambda _e: self.atualizar())

    # --- infraestrutura --------------------------------------------------
    def _em_segundo_plano(self, trabalho, pronto, falha=None):
        def executar():
            try:
                resultado = trabalho()
            except Exception as erro:
                self.fila.put((falha or self._erro, erro))
            else:
                self.fila.put((pronto, resultado))
        threading.Thread(target=executar, daemon=True).start()

    def _bombear(self):
        while not self.fila.empty():
            funcao, valor = self.fila.get()
            funcao(valor)
        self.raiz.after(100, self._bombear)

    def _erro(self, erro):
        messagebox.showerror("Central", str(erro), parent=self.raiz)

    def iniciar(self) -> bool:
        try:
            self.mesh.verificar_instalacao()
        except Exception as erro:
            self._erro(erro)
            return False
        usuario = simpledialog.askstring("Central", "Usuario do MeshCentral:",
                                         parent=self.raiz)
        senha = usuario and simpledialog.askstring(
            "Central", "Senha do MeshCentral:", show="*", parent=self.raiz)
        if not senha:
            return False
        self.mesh.definir_login(usuario.strip(), senha)
        self._bombear()
        self._ciclo()
        return True

    def _ciclo(self):
        self.atualizar()
        self.raiz.after(INTERVALO_MS, self._ciclo)

    # --- lista -----------------------------------------------------------
    def atualizar(self):
        if self.consultando:
            return
        self.consultando = True

        def consultar():
            computadores = self.mesh.listar()
            try:
                return computadores, dados.resumo_do_dia(self.cfg), ""
            except Exception as erro:
                return computadores, [], f"Banco indisponivel ({type(erro).__name__})."

        def falhou(erro):
            self.consultando = False
            # Sem resposta do servidor, o estado mostrado deixa de valer.
            for item in self.tabela.get_children():
                self.tabela.set(item, "estado", "?")
            self.status.set(f"Sem conexao com o MeshCentral: {erro}")

        self._em_segundo_plano(consultar, self._mostrar, falhou)

    def _mostrar(self, resultado):
        self.consultando = False
        computadores, resumo, aviso = resultado
        selecionado = self.tabela.selection()
        self.computadores = {c.node_id: c for c in computadores}
        self.vinculos = {}
        self.tabela.delete(*self.tabela.get_children())
        for c in sorted(computadores, key=lambda x: (not x.online, x.nome.lower())):
            m = dados.escolher_vinculo(resumo, c.node_id, c.nome_maquina)
            self.vinculos[c.node_id] = m
            m = m or {}
            ultimo = m.get("ultimo")
            self.tabela.insert("", tk.END, iid=c.node_id, values=(
                c.nome,
                m.get("ds_usuario") or c.usuarios or m.get("ds_usuario_windows") or "",
                c.sistema, c.ip, "Online" if c.online else "Offline",
                ultimo.strftime("%H:%M") if ultimo else "",
                m.get("aplicativo", ""),
                duracao(m["ativo"]) if m else "",
                duracao(m["ocioso_seg"]) if m else "",
            ))
        if selecionado and selecionado[0] in self.computadores:
            self.tabela.selection_set(selecionado[0])
        online = sum(c.online for c in computadores)
        self.status.set(f"{online} online de {len(computadores)}. Atualizado "
                        f"{datetime.now():%H:%M:%S}. {aviso}")

    def _abrir_menu(self, evento):
        item = self.tabela.identify_row(evento.y)
        if not item:
            return
        self.tabela.selection_set(item)
        estado = tk.NORMAL if self.computadores[item].online else tk.DISABLED
        for indice in self.itens_online:
            self.menu.entryconfigure(indice, state=estado)
        self.menu.tk_popup(evento.x_root, evento.y_root)

    def _selecionado(self):
        itens = self.tabela.selection()
        if not itens:
            return None, None
        return self.computadores.get(itens[0]), self.vinculos.get(itens[0])

    # --- acoes -----------------------------------------------------------
    def _auditar_e_executar(self, tipo, c, m, motivo, acao):
        """Sem registro na auditoria, a acao nao acontece."""
        maquina = (m or {}).get("ds_maquina") or c.nome_maquina
        usuario = (m or {}).get("ds_usuario_windows") or c.usuarios
        texto = f"[{self.mesh.usuario}] {motivo}"

        def registrar():
            try:
                dados.registrar_acesso(self.cfg, tipo, maquina, usuario,
                                       self.cd_admin, texto)
            except Exception as erro:
                raise RuntimeError(
                    "Nao foi possivel registrar na auditoria, por isso a acao "
                    f"nao foi executada.\n\n{type(erro).__name__}: {erro}")

        self._em_segundo_plano(registrar, lambda _r: acao())

    def _acessar(self, tipo):
        c, m = self._selecionado()
        if c is None:
            return
        if not c.online:
            self._erro("O computador esta offline.")
            return
        nome = "controlar" if tipo == CONTROLE else "visualizar"
        motivo = simpledialog.askstring(
            "Acesso remoto", f"Motivo para {nome} {c.nome}:", parent=self.raiz)
        if not motivo or not motivo.strip():
            return

        def abrir():
            try:
                self.mesh.abrir_tela(c.node_id, tipo)
            except Exception as erro:
                self._erro(erro)

        self._auditar_e_executar(tipo, c, m, motivo.strip(), abrir)

    def _reiniciar(self):
        c, m = self._selecionado()
        if c is None or not c.online:
            return
        if not messagebox.askyesno(
                "Reiniciar", f"Reiniciar {c.nome} agora?\nTrabalho nao salvo "
                "nesse computador pode ser perdido.", icon="warning",
                default="no", parent=self.raiz):
            return
        self._auditar_e_executar(
            "REINICIAR", c, m, "Reinicio confirmado pelo administrador",
            lambda: self._em_segundo_plano(
                lambda: self.mesh.reiniciar(c.node_id),
                lambda _r: self.status.set(f"Reinicio enviado para {c.nome}.")))

    def _janela_texto(self, titulo, texto):
        janela = tk.Toplevel(self.raiz)
        janela.title(titulo)
        janela.geometry("760x480")
        caixa = ScrolledText(janela, font=("Consolas", 10), wrap=tk.WORD)
        caixa.insert(tk.END, texto or "Nada registrado.")
        caixa.configure(state=tk.DISABLED)
        caixa.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

    def _informacoes(self):
        c, _m = self._selecionado()
        if c is not None:
            self._em_segundo_plano(
                lambda: self.mesh.informacoes(c.node_id),
                lambda t: self._janela_texto(f"Informacoes - {c.nome}", t))

    def _com_historico(self, dia, formatar, titulo):
        c, m = self._selecionado()
        if c is None:
            return
        if not m:
            self._erro("Este computador ainda nao tem registro do agente JustiMonitor.")
            return
        self._em_segundo_plano(
            lambda: dados.historico_do_dia(
                self.cfg, m["ds_maquina"], m["ds_usuario_windows"], dia),
            lambda linhas: self._janela_texto(
                f"{titulo} - {c.nome} - {dia:%d/%m/%Y}", formatar(linhas)))

    def _aplicativos(self):
        def formatar(linhas):
            totais: dict = {}
            for a in linhas:
                if a["ocioso"] != "S":
                    nome = a["ds_processo"] or "(sem janela)"
                    totais[nome] = totais.get(nome, 0) + int(a["qt_segundos"] or 0)
            return "\n".join(f"{n:<36} {duracao(s)}"
                             for n, s in sorted(totais.items(), key=lambda x: -x[1]))

        self._com_historico(date.today(), formatar, "Aplicativos usados")

    def _historico(self):
        texto = simpledialog.askstring(
            "Historico", "Data (dd/mm/aaaa):", parent=self.raiz,
            initialvalue=f"{date.today():%d/%m/%Y}")
        if not texto:
            return
        try:
            dia = datetime.strptime(texto.strip(), "%d/%m/%Y").date()
        except ValueError:
            self._erro("Data invalida.")
            return
        self._com_historico(dia, lambda linhas: "\n".join(
            f"{a['dt_inicio']:%H:%M}-{a['dt_fim']:%H:%M}  "
            f"{(a['ds_processo'] or '(sem janela)'):<24} {a['ds_titulo'] or ''}"
            + ("  [ocioso]" if a["ocioso"] == "S" else "")
            for a in linhas), "Historico")

    def _tempo(self):
        def formatar(linhas):
            if not linhas:
                return ""
            ocioso = sum(int(a["qt_segundos"] or 0) for a in linhas if a["ocioso"] == "S")
            total = sum(int(a["qt_segundos"] or 0) for a in linhas)
            return (f"Primeiro registro: {linhas[0]['dt_inicio']:%H:%M}\n"
                    f"Ultimo registro:   {linhas[-1]['dt_fim']:%H:%M}\n"
                    f"Tempo ativo:       {duracao(total - ocioso)}\n"
                    f"Tempo ocioso:      {duracao(ocioso)}")

        self._com_historico(date.today(), formatar, "Tempo de utilizacao")

    def _configurar(self):
        c, m = self._selecionado()
        if c is None:
            return
        if not m:
            self._erro("Instale e inicie o agente JustiMonitor neste computador. "
                       "O cadastro aparece depois do primeiro envio.")
            return
        valor = simpledialog.askstring(
            "Configurar", "Codigo do usuario no JustiSOFT (em branco para nenhum):",
            initialvalue=str(m.get("cd_usuario") or ""), parent=self.raiz)
        if valor is None:
            return
        valor = valor.strip()
        if valor and not valor.isdigit():
            self._erro("O codigo deve ser um numero.")
            return
        self._em_segundo_plano(
            lambda: dados.salvar_vinculo(
                self.cfg, m["cd_monitor_maquina"],
                int(valor) if valor else None, c.node_id),
            lambda _r: self.atualizar())


def main() -> int:
    raiz = tk.Tk()
    central = Central(raiz)
    if not central.iniciar():
        raiz.destroy()
        return 1
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
