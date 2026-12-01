import unittest

from tests.apoio_evolucao import BaseEvolucao


class TestPatente(unittest.TestCase):
    def test_faixas(self):
        from services.aprendizado.regras import patente_do_xp
        self.assertEqual("Cadete", patente_do_xp(0)["patente"])
        self.assertEqual("Piloto", patente_do_xp(300)["patente"])
        self.assertEqual(0.5, patente_do_xp(600)["progresso_patente"])
        self.assertEqual("Almirante estelar", patente_do_xp(50000)["patente"])
        self.assertIsNone(patente_do_xp(50000)["proxima_patente"])
        self.assertEqual("Cadete", patente_do_xp(-40)["patente"])


class TestPatenteNaApi(BaseEvolucao):
    def test_erros_nao_rebaixam(self):
        self.novo_aluno("pat")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=True)   # +15
        self.responder(desafio, 1, certa=False)  # −4
        me = self.client.get("/api/learning/me").get_json()
        self.assertEqual(15, me["xp_acumulado"])
        self.assertEqual("Cadete", me["patente"])
        self.assertEqual(0.05, me["progresso_patente"])
        self.assertEqual(11, me["aluno"]["pontos"])  # o total oficial continua o mesmo


if __name__ == "__main__":
    unittest.main()
