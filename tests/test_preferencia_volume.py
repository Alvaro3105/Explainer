"""Preferência nova de volume dos sons: opcional, validada e guardada na conta."""
from tests.apoio_evolucao import BaseEvolucao


class TestVolume(BaseEvolucao):

    def test_nao_aparece_antes_de_salvar(self):
        self.novo_aluno("vol")
        self.assertNotIn("volume", self.client.get("/api/learning/preferences").get_json()["preferencias"])

    def test_salva_cada_valor_aceito(self):
        self.novo_aluno("vol")
        for valor in ("baixo", "alto", "medio"):
            with self.subTest(valor=valor):
                resposta = self.client.patch("/api/learning/preferences", json={"volume": valor})
                self.assertEqual(200, resposta.status_code, resposta.get_data(as_text=True))
                self.assertEqual(valor, self.client.get("/api/learning/preferences").get_json()["preferencias"]["volume"])

    def test_valor_invalido_e_recusado(self):
        self.novo_aluno("vol")
        for valor in ("altissimo", 3, True, None):
            with self.subTest(valor=valor):
                self.assertEqual(400, self.client.patch("/api/learning/preferences", json={"volume": valor}).status_code)

    def test_volume_nao_muda_as_outras(self):
        self.novo_aluno("vol")
        self.client.patch("/api/learning/preferences", json={"sons": False})
        self.client.patch("/api/learning/preferences", json={"volume": "baixo"})
        dados = self.client.get("/api/learning/preferences").get_json()["preferencias"]
        self.assertFalse(dados["sons"])
        self.assertEqual("baixo", dados["volume"])
