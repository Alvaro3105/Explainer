import json
import unittest

from tests.apoio_evolucao import BaseEvolucao


class TestPreferencias(BaseEvolucao):
    def test_padroes_reproduzem_o_comportamento_antigo(self):
        self.novo_aluno("pref")
        dados = self.client.get("/api/learning/preferences").get_json()["preferencias"]
        self.assertEqual({"tema": "escuro", "sons": True, "voz_comemoracao": True, "movimento": "sistema",
                          "avanco_automatico": True, "tempo_explicacao": "padrao", "tamanho_texto": "normal",
                          "vibracao": False, "meta_diaria_questoes": 0}, dados)

    def test_salva_e_persiste_na_conta(self):
        aluno = self.novo_aluno("pref")
        resposta = self.client.patch("/api/learning/preferences", json={"sons": False, "tempo_explicacao": "manual",
                                                                         "meta_diaria_questoes": 20})
        self.assertEqual(200, resposta.status_code, resposta.get_data(as_text=True))
        self.client.post("/api/auth/logout")
        outro = self.client.application.test_client()
        outro.post("/api/auth/login", json={"email": aluno["email"], "senha": "senha-segura-123"})
        dados = outro.get("/api/learning/preferences").get_json()["preferencias"]
        self.assertFalse(dados["sons"])
        self.assertEqual("manual", dados["tempo_explicacao"])
        self.assertEqual(20, dados["meta_diaria_questoes"])

    def test_chave_desconhecida_e_ignorada_e_nao_fica_gravada(self):
        self.novo_aluno("pref")
        resposta = self.client.patch("/api/learning/preferences", json={"hackear": True, "sons": False}).get_json()
        self.assertIn("hackear", resposta["ignoradas"])
        self.assertNotIn("hackear", self.client.get("/api/learning/preferences").get_json()["preferencias"])

    def test_valor_fora_da_lista_e_recusado(self):
        self.novo_aluno("pref")
        for corpo in ({"meta_diaria_questoes": 7}, {"sons": "sim"}, {"movimento": "turbo"}, {"meta_diaria_questoes": True}):
            with self.subTest(corpo=corpo):
                self.assertEqual(400, self.client.patch("/api/learning/preferences", json=corpo).status_code)

    def test_limite_de_4kb(self):
        self.novo_aluno("pref")
        grande = {"sons": False, "x": "a" * 5000}
        resposta = self.client.patch("/api/learning/preferences", data=json.dumps(grande), content_type="application/json")
        self.assertEqual(413, resposta.status_code)

    def test_exige_login(self):
        self.assertEqual(401, self.client.get("/api/learning/preferences").status_code)


if __name__ == "__main__":
    unittest.main()
