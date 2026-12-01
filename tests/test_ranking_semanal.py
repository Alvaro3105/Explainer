import unittest
from datetime import timedelta

from tests.apoio_evolucao import BaseEvolucao


class TestRankingSemanal(BaseEvolucao):
    def test_sem_parametro_e_o_ranking_de_sempre(self):
        self.novo_aluno("sem")
        dados = self.client.get("/api/learning/ranking").get_json()
        self.assertEqual(5, dados["limite"])
        self.assertNotIn("inicio_semana", dados)

    def test_semana_soma_so_os_pontos_desta_semana(self):
        aluno = self.novo_aluno("sem")
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        from models.model_evolucao import RegistroPontos
        from services.aprendizado.regras import hoje
        with self.contexto():
            self.db().session.add(RegistroPontos(id_aluno=aluno["id_aluno"], dia=hoje() - timedelta(days=8),
                                                 tipo="acerto", pontos=500))
            self.db().session.commit()
        dados = self.client.get("/api/learning/ranking?periodo=semana&limite=100").get_json()
        self.assertEqual("semana", dados["periodo"])
        proprio = next(i for i in dados["itens"] if i["id_aluno"] == aluno["id_aluno"])
        self.assertEqual(15, proprio["pontos"])
        self.assertIn("dias_para_reiniciar", dados)
        self.assertGreaterEqual(dados["dias_para_reiniciar"], 1)
        self.assertLessEqual(dados["dias_para_reiniciar"], 7)

    def test_quem_nao_pontuou_na_semana_fica_de_fora(self):
        aluno = self.novo_aluno("sem-parado")
        itens = self.client.get("/api/learning/ranking?periodo=semana&limite=100").get_json()["itens"]
        self.assertNotIn(aluno["id_aluno"], [i["id_aluno"] for i in itens])

    def test_limite_continua_5_ou_100(self):
        self.novo_aluno("sem")
        self.assertEqual(5, self.client.get("/api/learning/ranking?periodo=semana&limite=37").get_json()["limite"])

    def test_nicks_repetidos_ganham_discriminador(self):
        for _ in range(2):
            self.client.post("/api/auth/logout")
            self.client.post("/api/auth/register", json={"nome": "Gemeo", "nick": "Gêmeo Igual", "email": f"g{_}-{id(self)}@exemplo.com",
                                                          "senha": "senha-segura-123", "aceite_termos": True})
            desafio = self.criar_desafio()
            self.responder(desafio, 0)
        itens = self.client.get("/api/learning/ranking?periodo=semana&limite=100").get_json()["itens"]
        iguais = [i for i in itens if i["nick"] == "Gêmeo Igual"]
        self.assertEqual(2, len(iguais))
        self.assertTrue(all(i["discriminador"] and len(i["discriminador"]) == 3 for i in iguais))
        texto = str(itens)
        self.assertNotIn("@exemplo.com", texto)


if __name__ == "__main__":
    unittest.main()
