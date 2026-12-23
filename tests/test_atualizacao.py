import configparser
import hashlib
import hmac
import json
import os
import tempfile
import unittest
from unittest import mock

from justimonitor import atualizacao


def cfg():
    c = configparser.ConfigParser()
    c["Produtividade"] = {"UrlApi": "https://exemplo.test/api/monitor/monitor.php",
                          "ChaveId": "jm-abc12345", "Segredo": "s" * 64}
    return c


def anuncio(versao="1.2.0", conteudo=b"MZ" + b"x" * 100, segredo="s" * 64):
    sha = hashlib.sha256(conteudo).hexdigest()
    texto = f"{versao}|{sha}|{len(conteudo)}"
    return {"ok": True, "versao": versao, "sha256": sha, "tamanho": len(conteudo),
            "assinatura": hmac.new(segredo.encode(), texto.encode(), hashlib.sha256).hexdigest()}


class TesteAtualizacao(unittest.TestCase):
    def test_versao_tupla(self):
        self.assertEqual(atualizacao.versao_tupla("1.10.2"), (1, 10, 2))
        self.assertIsNone(atualizacao.versao_tupla("1.2"))
        self.assertGreater(atualizacao.versao_tupla("1.10.0"), atualizacao.versao_tupla("1.9.9"))

    def test_consultar_aceita_assinatura_correta(self):
        with mock.patch.object(atualizacao, "_pedir", return_value=json.dumps(anuncio()).encode()):
            self.assertEqual(atualizacao.consultar(cfg())["versao"], "1.2.0")

    def test_consultar_recusa_assinatura_errada(self):
        with mock.patch.object(atualizacao, "_pedir",
                               return_value=json.dumps(anuncio(segredo="x" * 64)).encode()):
            with self.assertRaises(ValueError):
                atualizacao.consultar(cfg())

    def test_consultar_sem_versao_publicada(self):
        with mock.patch.object(atualizacao, "_pedir", return_value=b'{"ok":true,"versao":""}'):
            self.assertIsNone(atualizacao.consultar(cfg()))

    def test_baixar_confere_hash_e_tamanho(self):
        a = anuncio()
        with tempfile.TemporaryDirectory() as d:
            destino = os.path.join(d, "novo.exe")
            with mock.patch.object(atualizacao, "_pedir", return_value=b"MZ" + b"x" * 100):
                atualizacao.baixar(cfg(), a, destino)
                self.assertTrue(os.path.exists(destino))
            adulterado = os.path.join(d, "ruim.exe")
            with mock.patch.object(atualizacao, "_pedir", return_value=b"MZ" + b"y" * 100):
                with self.assertRaises(ValueError):
                    atualizacao.baixar(cfg(), a, adulterado)
            self.assertFalse(os.path.exists(adulterado))

    def test_nao_atualiza_fora_do_executavel_instalado(self):
        self.assertFalse(atualizacao.pode_atualizar())


if __name__ == "__main__":
    unittest.main()
