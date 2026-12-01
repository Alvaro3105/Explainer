import unittest

from tests.apoio_evolucao import BaseEvolucao


class TestExclusaoCompleta(BaseEvolucao):
    def test_excluir_conta_apaga_as_tabelas_novas(self):
        aluno = self.novo_aluno("exc")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        id_questao = desafio["questoes"][0]["id_questao"]
        for indice in range(1, 5):
            self.responder(desafio, indice)
        self.client.post(f"/api/learning/challenges/{desafio['desafio']['id_desafio']}/complete", json={})
        self.client.patch("/api/learning/preferences", json={"sons": False})
        self.client.post(f"/api/learning/questions/{id_questao}/report", json={"motivo": "outro"})
        self.client.get("/api/learning/achievements")
        from models.model_evolucao import (AtividadeDiaria, ConquistaAluno, DenunciaQuestao, Jornada,
                                           PreferenciaAluno, RecuperacaoSenha, RegistroPontos, RevisaoItem)
        tabelas = (AtividadeDiaria, ConquistaAluno, DenunciaQuestao, Jornada, PreferenciaAluno, RegistroPontos, RevisaoItem)
        with self.contexto():
            for tabela in tabelas:
                self.assertGreater(tabela.query.filter_by(id_aluno=aluno["id_aluno"]).count(), 0, tabela.__tablename__)
        resposta = self.client.delete("/api/auth/delete-account", json={"senha": "senha-segura-123"})
        self.assertEqual(200, resposta.status_code, resposta.get_data(as_text=True))
        with self.contexto():
            for tabela in tabelas + (RecuperacaoSenha,):
                self.assertEqual(0, tabela.query.filter_by(id_aluno=aluno["id_aluno"]).count(), tabela.__tablename__)


class TestExplicacaoExtra(BaseEvolucao):
    def test_sem_ia_responde_503_e_com_ia_guarda_para_todos(self):
        import os
        from unittest import mock
        self.novo_aluno("expl")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        id_questao = desafio["questoes"][0]["id_questao"]
        self.assertEqual(503, self.client.post(f"/api/learning/questions/{id_questao}/explain-again").status_code)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "chave-falsa"}), \
                mock.patch("services.aprendizado.explicacao_service._pedir", return_value="Pense assim: passo 1, passo 2.") as pedir:
            primeira = self.client.post(f"/api/learning/questions/{id_questao}/explain-again").get_json()
            segunda = self.client.post(f"/api/learning/questions/{id_questao}/explain-again").get_json()
        self.assertEqual("Pense assim: passo 1, passo 2.", primeira["explicacao"])
        self.assertTrue(segunda["guardada"])
        self.assertEqual(1, pedir.call_count)

    def test_explicacao_que_contradiz_o_gabarito_e_recusada(self):
        import os
        from unittest import mock
        self.novo_aluno("expl")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        id_questao = desafio["questoes"][0]["id_questao"]
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "chave-falsa"}), \
                mock.patch("services.aprendizado.explicacao_service._pedir", return_value="Reavaliando, nenhuma das alternativas serve."):
            self.assertEqual(502, self.client.post(f"/api/learning/questions/{id_questao}/explain-again").status_code)

    def test_so_quem_respondeu(self):
        self.novo_aluno("expl")
        desafio = self.criar_desafio()
        id_questao = desafio["questoes"][0]["id_questao"]
        self.assertEqual(404, self.client.post(f"/api/learning/questions/{id_questao}/explain-again").status_code)


class TestPainelEProximoPasso(BaseEvolucao):
    def test_ordem_do_proximo_passo(self):
        aluno = self.novo_aluno("passo")
        self.assertEqual("primeiro_desafio", self.client.get("/api/learning/next-step").get_json()["tipo"])
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        self.assertEqual("continuar_desafio", self.client.get("/api/learning/next-step").get_json()["tipo"])
        for indice in range(1, 5):
            self.responder(desafio, indice, certa=indice != 1)
        self.client.post(f"/api/learning/challenges/{desafio['desafio']['id_desafio']}/complete", json={})
        self.assertEqual("proxima_fase", self.client.get("/api/learning/next-step").get_json()["tipo"])
        from models.model_evolucao import RevisaoItem
        from services.aprendizado.regras import hoje
        with self.contexto():
            for item in RevisaoItem.query.filter_by(id_aluno=aluno["id_aluno"]).all():
                item.proxima_em = hoje()
            self.db().session.commit()
        self.assertEqual("revisao", self.client.get("/api/learning/next-step").get_json()["tipo"])

    def test_painel_e_resumo_semanal(self):
        self.novo_aluno("passo")
        painel = self.client.get("/api/learning/dashboard").get_json()
        for chave in ("aluno", "progresso", "proximo_passo", "revisao", "jornadas_ativas", "preferencias",
                      "meta_diaria", "sequencia_efetiva", "patente"):
            self.assertIn(chave, painel)
        resumo = self.client.get("/api/learning/weekly-summary?semana=anterior").get_json()
        self.assertFalse(resumo["tem_dados"])
        atual = self.client.get("/api/learning/weekly-summary?semana=atual").get_json()
        self.assertEqual("atual", atual["semana"])

    def test_meta_diaria_conta_questoes(self):
        self.novo_aluno("meta")
        self.client.patch("/api/learning/preferences", json={"meta_diaria_questoes": 10})
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        meta = self.client.get("/api/learning/me").get_json()["meta_diaria"]
        self.assertEqual({"meta": 10, "feitas": 1, "alcancada": False}, meta)

    def test_sugestao_de_descer_depois_de_duas_reprovacoes(self):
        self.novo_aluno("sug")
        self.concluir(self.criar_desafio(), acertos=1)
        segunda = self.concluir(self.criar_desafio(), acertos=1)
        self.assertEqual("descer", segunda["sugestao"]["tipo"])


if __name__ == "__main__":
    unittest.main()
