import unittest
from datetime import date, timedelta

from tests.apoio_evolucao import BaseEvolucao


class TestCaixas(unittest.TestCase):
    def test_intervalos_e_virada_de_mes(self):
        from services.aprendizado.revisao_service import proxima_caixa
        dia = date(2026, 1, 30)
        self.assertEqual((2, date(2026, 2, 2)), proxima_caixa(1, True, dia))
        self.assertEqual((3, date(2026, 2, 6)), proxima_caixa(2, True, dia))
        self.assertEqual((4, date(2026, 2, 13)), proxima_caixa(3, True, dia))
        self.assertEqual((5, date(2026, 3, 1)), proxima_caixa(4, True, dia))
        self.assertEqual((5, None), proxima_caixa(5, True, dia))
        self.assertEqual((1, date(2026, 1, 31)), proxima_caixa(4, False, dia))


class TestRevisaoInteligente(BaseEvolucao):
    def vencer_tudo(self, id_aluno):
        from models.model_evolucao import RevisaoItem
        from services.aprendizado.regras import hoje
        with self.contexto():
            for item in RevisaoItem.query.filter_by(id_aluno=id_aluno).all():
                item.proxima_em = hoje()
            self.db().session.commit()

    def test_erro_entra_na_caixa_1_para_amanha(self):
        aluno = self.novo_aluno("rev")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        self.assertEqual([], self.client.get("/api/learning/review/today").get_json()["questoes"])
        self.vencer_tudo(aluno["id_aluno"])
        dados = self.client.get("/api/learning/review/today").get_json()
        self.assertEqual(1, len(dados["questoes"]))
        self.assertNotIn("alternativa_correta", dados["questoes"][0])
        self.assertNotIn("explicacao", dados["questoes"][0])
        self.assertEqual(1, dados["vencidas"])

    def test_acerto_sobe_de_caixa_sem_mexer_nos_pontos_e_conta_para_a_sequencia(self):
        aluno = self.novo_aluno("rev")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        self.vencer_tudo(aluno["id_aluno"])
        pontos = self.pontos()
        id_questao = desafio["questoes"][0]["id_questao"]
        certa = self.gabarito(id_questao)
        resultado = self.client.post("/api/learning/review/answer", json={"id_questao": id_questao, "alternativa": certa, "segundos": 5}).get_json()
        self.assertTrue(resultado["correta"])
        self.assertEqual(2, resultado["caixa"])
        self.assertTrue(resultado["subiu"])
        self.assertEqual(pontos, self.pontos())
        self.assertEqual(0, resultado["restantes"])
        de_novo = self.client.post("/api/learning/review/answer", json={"id_questao": id_questao, "alternativa": certa})
        self.assertEqual(409, de_novo.status_code)  # só volta daqui a 3 dias

    def test_erro_na_revisao_volta_para_a_caixa_1(self):
        aluno = self.novo_aluno("rev")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        id_questao = desafio["questoes"][0]["id_questao"]
        from models.model_evolucao import RevisaoItem
        from services.aprendizado.regras import hoje
        with self.contexto():
            item = RevisaoItem.query.filter_by(id_aluno=aluno["id_aluno"], id_questao=id_questao).first()
            item.caixa, item.proxima_em = 4, hoje()
            self.db().session.commit()
        errada = next(x for x in "ABCD" if x != self.gabarito(id_questao))
        resultado = self.client.post("/api/learning/review/answer", json={"id_questao": id_questao, "alternativa": errada}).get_json()
        self.assertEqual(1, resultado["caixa"])
        self.assertEqual((hoje() + timedelta(days=1)).isoformat(), resultado["proxima_em"])

    def test_questao_que_nao_e_do_aluno(self):
        self.novo_aluno("rev")
        self.assertEqual(404, self.client.post("/api/learning/review/answer", json={"id_questao": 999999, "alternativa": "A"}).status_code)

    def test_preenchimento_da_revisao_e_idempotente(self):
        aluno = self.novo_aluno("rev-antigo")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        from models.model_evolucao import RevisaoItem
        from services.aprendizado.manutencao import preencher_revisao
        with self.contexto():
            RevisaoItem.query.filter_by(id_aluno=aluno["id_aluno"]).delete()
            self.db().session.commit()
            preencher_revisao()
            self.db().session.commit()
            self.assertEqual(1, RevisaoItem.query.filter_by(id_aluno=aluno["id_aluno"]).count())
            self.assertEqual(0, preencher_revisao())


if __name__ == "__main__":
    unittest.main()
