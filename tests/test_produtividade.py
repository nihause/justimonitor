import unittest
from datetime import date

from justimonitor import produtividade


class TesteProdutividade(unittest.TestCase):
    def test_http_so_na_rede_interna(self):
        for url in ("https://site.exemplo/api", "http://192.168.2.200/api",
                    "http://100.100.1.2/api", "http://localhost/api"):
            self.assertTrue(produtividade.url_permitida(url), url)
        for url in ("http://site.exemplo/api", "http://8.8.8.8/api", "file:///c:/x"):
            self.assertFalse(produtividade.url_permitida(url), url)

    def test_resumo_separa_ocioso_usuario_e_dia(self):
        def bloco(usuario, dia, segundos, ocioso=False):
            return {"usuario_win": usuario, "dt_inicio": f"{dia}T08:00:00",
                    "segundos": segundos, "processo": "a.exe", "ocioso": ocioso}

        r = produtividade.montar_resumo(
            [bloco("ana", "2026-01-02", 10), bloco("ana", "2026-01-02", 5, True),
             bloco("bia", "2026-01-02", 99), bloco("ana", "2026-01-01", 99),
             {"_tipo": "sessao", "usuario_win": "ana"}],
            "PC", "ana", date(2026, 1, 2))
        self.assertEqual(r["totais"], {"ativo": 10, "ocioso": 5})
        self.assertEqual(r["aplicativos"], [{"nome": "a.exe", "segundos": 10}])
        self.assertEqual(len(r["atividades"]), 2)
        self.assertIsNone(r["agora"])


if __name__ == "__main__":
    unittest.main()
