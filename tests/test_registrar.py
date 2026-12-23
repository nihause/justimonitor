import os
import tempfile
import unittest
from unittest import mock

from justimonitor import app, instalacao


class TesteRegistrar(unittest.TestCase):
    def rodar(self, **resgate):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(app, "JustiMonitorApp") as falso, \
                mock.patch.object(app.config, "carregar"), \
                mock.patch.object(instalacao, "gravar_config") as gravar, \
                mock.patch.object(instalacao, "instalar_tela", return_value="Ver tela: ok."), \
                mock.patch.object(instalacao, "resgatar", **resgate):
            arquivo = os.path.join(d, "r.txt")
            codigo = app._registrar(["--registrar", "A" * 32, "--termo-aceito",
                                     "--resultado", arquivo])
            with open(arquivo, encoding="mbcs") as fp:
                return codigo, fp.read(), gravar, falso.return_value

    def test_sucesso_grava_config_e_aceite(self):
        codigo, texto, gravar, falso = self.rodar(return_value={"nome": "Ana"})
        self.assertEqual(codigo, 0)
        self.assertIn("Ana", texto)
        gravar.assert_called_once()
        falso._registrar_aceite.assert_called_once()

    def test_codigo_recusado_nao_grava_nada(self):
        codigo, texto, gravar, falso = self.rodar(
            side_effect=instalacao.ErroInstalacao("vencido"))
        self.assertEqual((codigo, texto), (1, "vencido"))
        gravar.assert_not_called()
        falso._registrar_aceite.assert_not_called()

    def test_sem_termo_aceito_nao_registra(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            app._registrar(["--registrar", "a" * 32, "--resultado", "x"])


if __name__ == "__main__":
    unittest.main()
