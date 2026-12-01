import unittest

from tests.apoio_evolucao import BaseEvolucao


class TestConquistas(BaseEvolucao):
    def ids(self, lista):
        return {c["id"] for c in lista}

    def test_primeira_fase_aprovada_libera_e_vem_na_conclusao(self):
        self.novo_aluno("conq")
        desafio = self.criar_desafio()
        conclusao = self.concluir(desafio)
        self.assertIn("primeira_decolagem", self.ids(conclusao["conquistas_novas"]))
        self.assertIn("mira_perfeita", self.ids(conclusao["conquistas_novas"]))
        de_novo = self.client.post(f"/api/learning/challenges/{desafio['desafio']['id_desafio']}/complete", json={}).get_json()
        self.assertEqual([], de_novo["conquistas_novas"])

    def test_galeria_lista_todas_com_progresso(self):
        self.novo_aluno("conq")
        dados = self.client.get("/api/learning/achievements").get_json()
        self.assertEqual(14, dados["total"])
        centena = next(c for c in dados["conquistas"] if c["id"] == "centena")
        self.assertFalse(centena["desbloqueada"])
        self.assertEqual(100, centena["meta"])
        self.assertEqual(0, centena["progresso"])

    def test_liberacao_retroativa_e_silenciosa(self):
        aluno = self.novo_aluno("conq-antigo")
        desafio = self.criar_desafio()
        self.concluir(desafio)
        from models.model_evolucao import ConquistaAluno
        with self.contexto():
            ConquistaAluno.query.filter_by(id_aluno=aluno["id_aluno"]).delete()
            self.db().session.commit()
        dados = self.client.get("/api/learning/achievements").get_json()
        primeira = next(c for c in dados["conquistas"] if c["id"] == "primeira_decolagem")
        self.assertTrue(primeira["desbloqueada"])
        self.assertTrue(primeira["retroativa"])

    def test_volta_por_cima(self):
        self.novo_aluno("conq-volta")
        reprovada = self.criar_desafio()
        self.concluir(reprovada, acertos=1)
        aprovada = self.criar_desafio()
        conclusao = self.concluir(aprovada)
        self.assertIn("volta_por_cima", self.ids(conclusao["conquistas_novas"]))

    def test_sequencia_de_tres_dias(self):
        aluno = self.novo_aluno("conq-seq")
        with self.contexto():
            registro = self.aluno_do_banco(aluno["id_aluno"])
            registro.melhor_sequencia = 3
            self.db().session.commit()
        desafio = self.criar_desafio()
        resposta = self.responder(desafio, 0)
        self.assertIn("foguinho_aceso", self.ids(resposta["conquistas_novas"]))


if __name__ == "__main__":
    unittest.main()
