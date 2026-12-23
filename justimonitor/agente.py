"""Laco de captura e envio, roda em thread separada da bandeja.

Agrega amostras da janela ativa em blocos: enquanto o processo, o titulo e o
estado (ativo/ocioso) nao mudam, o bloco cresce. Fecha o bloco quando algo
muda ou quando passa de BlocoMaximoSeg, grava no spool e, periodicamente,
sobe o spool para o Firebird.
"""
from __future__ import annotations

import os
import threading
from datetime import date, datetime

from . import banco as banco_mod
from . import captura, categoria, config, produtividade, spool


class BlocoEmAberto:
    def __init__(self, amostra: captura.JanelaAtiva, agora: datetime,
                 maquina: str, usuario_win: str):
        self.processo = amostra.processo
        self.titulo = amostra.titulo
        self.ocioso = amostra.ocioso
        self.inicio = agora
        self.fim = agora
        self.maquina = maquina
        self.usuario_win = usuario_win

    def mesma_atividade(self, a: captura.JanelaAtiva) -> bool:
        return (a.processo == self.processo
                and a.titulo == self.titulo
                and a.ocioso == self.ocioso)

    def para_dict(self) -> dict:
        return {
            "maquina": self.maquina,
            "usuario_win": self.usuario_win,
            "dt_inicio": self.inicio.isoformat(timespec="seconds"),
            "dt_fim": self.fim.isoformat(timespec="seconds"),
            "segundos": max(0, int((self.fim - self.inicio).total_seconds())),
            "processo": self.processo,
            "titulo": self.titulo,
            "categoria": categoria.classificar(self.processo),
            "ocioso": self.ocioso,
        }


class Agente:
    def __init__(self, cfg):
        self.cfg = cfg
        self.maquina = captura.nome_maquina()
        self.usuario_win = captura.usuario_windows()
        self._parar = threading.Event()
        self._bloco: BlocoEmAberto | None = None
        self._ultimo_envio = datetime.now()

        cap = cfg["Captura"]
        self.intervalo = cap.getint("IntervaloAmostragemSeg", 2)
        self.limite_ocioso = cap.getint("LimiteOciosoSeg", 180)
        self.bloco_max = cap.getint("BlocoMaximoSeg", 300)
        self.intervalo_envio = cfg["Envio"].getint("IntervaloEnvioSeg", 120)

        self.intervalo_site = max(1, cfg.getint(
            "Produtividade", "IntervaloMinutos", fallback=5)) * 60
        self._ultimo_site: datetime | None = None
        self._envio_site: threading.Thread | None = None

        cd = cfg["Identidade"].get("CdUsuario", "").strip()
        self.cd_usuario_forcado = int(cd) if cd.isdigit() else None

    # --- ciclo de vida ---------------------------------------------------
    def parar(self):
        self._parar.set()

    def executar(self):
        self._evento_sessao("INICIO_AGENTE", "Agente iniciado")
        try:
            while not self._parar.is_set():
                self._tick()
                self._talvez_enviar_ao_site()
                self._parar.wait(self.intervalo)
        finally:
            self._fechar_bloco()
            self._evento_sessao("FIM_AGENTE", "Agente encerrado")
            self._enviar()
            if produtividade.configurado(self.cfg):
                self._enviar_ao_site(None)

    # --- site de Produtividade --------------------------------------------
    def _talvez_enviar_ao_site(self):
        if not produtividade.configurado(self.cfg):
            return
        agora = datetime.now()
        if (self._ultimo_site is not None
                and (agora - self._ultimo_site).total_seconds() < self.intervalo_site):
            return
        if self._envio_site is not None and self._envio_site.is_alive():
            return
        self._ultimo_site = agora
        atual = self._bloco.para_dict() if self._bloco else None
        # Em outra thread, para rede lenta nao interromper a captura.
        self._envio_site = threading.Thread(
            target=self._enviar_ao_site, args=(atual,), daemon=True)
        self._envio_site.start()

    def _enviar_ao_site(self, atual):
        try:
            produtividade.sincronizar(self.cfg, self.maquina, self.usuario_win, atual)
        except Exception as erro:
            # O spool continua em disco e o proximo ciclo reenvia o dia inteiro.
            self._anotar_falha_site(erro)

    def _anotar_falha_site(self, erro):
        try:
            with open(os.path.join(config.PASTA_PADRAO, "produtividade_erro.txt"),
                      "w", encoding="utf-8") as fp:
                fp.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} "
                         f"{type(erro).__name__}: {erro}\n")
        except OSError:
            pass

    # --- captura ---------------------------------------------------------
    def _tick(self):
        agora = datetime.now()
        amostra = captura.amostrar(self.limite_ocioso)

        if self._bloco is None:
            self._bloco = BlocoEmAberto(amostra, agora, self.maquina,
                                        self.usuario_win)
            return

        duracao = (agora - self._bloco.inicio).total_seconds()
        if self._bloco.mesma_atividade(amostra) and duracao < self.bloco_max:
            self._bloco.fim = agora
        else:
            self._fechar_bloco()
            self._bloco = BlocoEmAberto(amostra, agora, self.maquina,
                                        self.usuario_win)

        if (agora - self._ultimo_envio).total_seconds() >= self.intervalo_envio:
            self._enviar()
            self._ultimo_envio = agora

    def _fechar_bloco(self):
        if self._bloco is None:
            return
        # descarta bloco de duracao zero (troca de janela instantanea)
        if (self._bloco.fim - self._bloco.inicio).total_seconds() >= 1:
            spool.gravar_bloco(self._bloco.para_dict())
        self._bloco = None

    def _evento_sessao(self, tipo: str, obs: str):
        spool.gravar_evento_sessao({
            "maquina": self.maquina,
            "usuario_win": self.usuario_win,
            "dt_evento": datetime.now().isoformat(timespec="seconds"),
            "tipo_evento": tipo,
            "observacao": obs,
        })

    def registrar_evento_externo(self, tipo: str, obs: str):
        """Chamado pela bandeja em bloqueio/desbloqueio/logoff."""
        self._evento_sessao(tipo, obs)

    # --- envio -----------------------------------------------------------
    def _enviar(self):
        hoje = date.today()
        pendentes, _ = spool.ler_pendentes(hoje)
        if not pendentes:
            return
        bd = banco_mod.Banco(self.cfg)
        try:
            bd.conectar()
            bd.garantir_maquina(self.maquina, self.usuario_win)
            cd = self.cd_usuario_forcado
            if cd is None:
                cd = bd.resolver_cd_usuario(self.maquina, self.usuario_win)

            atividades = [p for p in pendentes if p.get("_tipo") != "sessao"]
            sessoes = [p for p in pendentes if p.get("_tipo") == "sessao"]
            if atividades:
                bd.inserir_atividade(atividades, cd)
            if sessoes:
                bd.inserir_sessao(sessoes, cd)

            ultima = max(p["_linha"] for p in pendentes)
            spool.marcar_enviado(hoje, ultima)
        except Exception:
            # banco fora do ar: o spool continua em disco, sobe no proximo ciclo
            pass
        finally:
            bd.fechar()
