import unittest
from datetime import datetime

from justimonitor.central import dados, mesh


class TesteMesh(unittest.TestCase):
    def test_interpreta_dispositivos(self):
        saida = ('[{"_id":"node//abc","name":"PC1","rname":"PC1-WIN",'
                 '"osdesc":"Windows 11","ip":"192.168.2.10",'
                 '"users":["ANA"],"conn":1},'
                 '{"_id":"node//def","name":"PC2"}]')
        a, b = mesh.interpretar_dispositivos(saida)
        self.assertEqual((a.nome_maquina, a.usuarios, a.online), ("PC1-WIN", "ANA", True))
        self.assertEqual((b.nome_maquina, b.online), ("PC2", False))

    def test_texto_de_erro_vira_excecao(self):
        with self.assertRaisesRegex(mesh.ErroMesh, "Invalid login"):
            mesh.interpretar_dispositivos("Invalid login.")

    def test_link_da_tela(self):
        self.assertEqual(
            mesh.url_da_tela("https://servidor/", "node//a@b$c"),
            "https://servidor/?gotonode=a@b$c&viewmode=11&hide=31")


class TesteDados(unittest.TestCase):
    def maquinas(self):
        return [
            {"ds_maquina": "PC1", "ds_usuario_windows": "ana", "ds_mesh_nodeid": None},
            {"ds_maquina": "PC1", "ds_usuario_windows": "bia", "ds_mesh_nodeid": None},
        ]

    def test_soma_tempos_e_escolhe_usuario_mais_recente(self):
        def atividade(usuario, hora, ocioso, app):
            return {"ds_maquina": "pc1", "ds_usuario_windows": usuario,
                    "dt_fim": datetime(2026, 1, 1, hora), "qt_segundos": 60,
                    "ds_processo": app, "ocioso": ocioso}

        resumo = dados.consolidar(self.maquinas(), [
            atividade("ana", 9, "N", "word.exe"),
            atividade("bia", 10, "N", "excel.exe"),
            atividade("bia", 11, "S", "excel.exe")])
        escolhido = dados.escolher_vinculo(resumo, "node//x", "Pc1")
        self.assertEqual(escolhido["ds_usuario_windows"], "bia")
        self.assertEqual((escolhido["ativo"], escolhido["ocioso_seg"]), (60, 60))

    def test_node_gravado_tem_prioridade_e_nao_vaza_para_outro_pc(self):
        maquinas = self.maquinas()[:1]
        maquinas[0]["ds_mesh_nodeid"] = "abc"
        resumo = dados.consolidar(maquinas, [])
        self.assertIsNotNone(dados.escolher_vinculo(resumo, "node//abc", "OUTRO"))
        self.assertIsNone(dados.escolher_vinculo(resumo, "node//zzz", "PC1"))


if __name__ == "__main__":
    unittest.main()
