"""Servidor de sinalização para compartilhamento de tela um a um."""
import argparse
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

WEB = Path(__file__).with_name("web")
SESSOES = {}
LOCK = Lock()
VALIDADE = 8 * 60 * 60
ESPERA = 300


def sinalizar(dados):
    if not isinstance(dados, dict):
        raise ValueError
    agora = time.monotonic()
    with LOCK:
        for codigo, s in list(SESSOES.items()):
            if s["expira"] <= agora:
                del SESSOES[codigo]
        acao = dados.get("acao")
        if acao == "criar":
            if len(SESSOES) >= 128:
                return 503, {"erro": "Servidor ocupado. Tente mais tarde."}
            codigo = secrets.token_urlsafe(24)
            dono = secrets.token_urlsafe(24)
            SESSOES[codigo] = {"dono": dono, "expira": agora + ESPERA}
            return 200, {"codigo": codigo, "chave": dono}
        codigo = dados.get("codigo")
        chave = dados.get("chave")
        if not isinstance(codigo, str) or not isinstance(chave, str):
            raise ValueError
        s = SESSOES.get(codigo)
        if s is None:
            return 410, {"erro": "Sessão encerrada ou expirada."}
        dono = chave == s["dono"]
        if acao == "entrar" and not chave and "visitante" not in s:
            s["visitante"] = secrets.token_urlsafe(24)
            return 200, {"chave": s["visitante"]}
        if not dono and chave != s.get("visitante"):
            return 403, {"erro": "Convite indisponível ou já utilizado."}
        if acao == "sair":
            del SESSOES[codigo]
            return 200, {}
        if acao == "estado":
            if dono:
                return 200, {"resposta": s.get("resposta"), "visitante": "visitante" in s}
            return 200, {"oferta": s.get("oferta")}
        campo = "oferta" if dono else "resposta"
        if acao == campo and campo not in s and (dono or "oferta" in s):
            sdp = dados.get("sdp")
            if not isinstance(sdp, str) or not sdp.startswith("v=0"):
                raise ValueError
            s[campo] = sdp
            if not dono:
                s["expira"] = agora + VALIDADE
            return 200, {}
        return 409, {"erro": "Operação incompatível com a sessão."}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def responder(self, status, tipo, corpo):
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        arquivos = {
            "/": ("index.html", "text/html"),
            "/tela.js": ("tela.js", "text/javascript"),
            "/tela.css": ("tela.css", "text/css"),
        }
        if self.path not in arquivos:
            self.send_error(404)
            return
        nome, tipo = arquivos[self.path]
        self.responder(200, tipo + "; charset=utf-8", (WEB / nome).read_bytes())

    def do_POST(self):
        if self.path != "/sinal":
            self.send_error(404)
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < tamanho <= 65536:
                raise ValueError
            status, resposta = sinalizar(json.loads(self.rfile.read(tamanho)))
        except (ValueError, TypeError):
            status, resposta = 400, {"erro": "Requisição inválida."}
        self.responder(status, "application/json; charset=utf-8", json.dumps(resposta).encode())

    def log_message(self, formato, *args):
        # Os registros gravam apenas método, rota, código HTTP e endereço local.
        if self.path in ("/", "/sinal", "/tela.css", "/tela.js"):
            super().log_message(formato, *args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--porta", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.porta), Handler) as servidor:
        print(f"Tela ao vivo em http://127.0.0.1:{servidor.server_port}", flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
