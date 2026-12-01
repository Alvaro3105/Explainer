import time
import unittest
from datetime import datetime, timedelta, timezone

from tests.apoio_evolucao import BaseEvolucao


class TestInsights(BaseEvolucao):
    def test_estrutura_e_valores(self):
        self.novo_aluno("ins")
        desafio = self.criar_desafio()
        self.concluir(desafio, acertos=3)
        dados = self.client.get("/api/learning/insights").get_json()
        fisica = next(m for m in dados["por_materia"] if m["materia"] == "Física")
        self.assertEqual(5, fisica["respondidas"])
        self.assertEqual(60, fisica["precisao"])
        self.assertLessEqual(len(dados["atividade_12_semanas"]), 84)
        self.assertGreaterEqual(len(dados["atividade_12_semanas"]), 78)
        self.assertEqual(30, len(dados["evolucao_xp_30_dias"]))
        self.assertEqual(["Fácil", "Normal", "Difícil"], [d["dificuldade"] for d in dados["por_dificuldade"]][:3])
        self.assertEqual(0, dados["tempo_medio_por_questao"])  # concluir() não informa o tempo
        tema = dados["por_tema"][0]
        self.assertEqual("Sistema Solar", tema["tema"])
        self.assertEqual(1, tema["fases_aprovadas"])

    def test_aluno_novo_tem_listas_vazias(self):
        self.novo_aluno("ins-vazio")
        dados = self.client.get("/api/learning/insights").get_json()
        self.assertEqual([], dados["por_materia"])
        self.assertEqual(0, dados["tempo_medio_por_questao"])

    def test_exige_login(self):
        self.assertEqual(401, self.client.get("/api/learning/insights").status_code)

    def test_rapido_com_5000_respostas(self):
        """Semeia 5.000 respostas direto no banco e confere tempo e número de consultas."""
        aluno = self.novo_aluno("ins-volume")
        desafio = self.criar_desafio()
        from sqlalchemy import event
        from models.model_aprendizado import RespostaDesafio
        from models.model_desafio import Desafio
        from models.model_desafio_questao import DesafioQuestao
        from models.model_questao import Questao
        with self.contexto():
            db = self.db()
            base = db.session.get(Desafio, desafio["desafio"]["id_desafio"])
            agora = datetime.now(timezone.utc).replace(tzinfo=None)
            for lote in range(100):
                novo = Desafio(nome=f"Carga {lote}", dificuldade="Normal", pontuacao=0, quantidade_questoes=50,
                               id_tema=base.id_tema, id_aluno=aluno["id_aluno"], nivel_mapa=1)
                db.session.add(novo)
                db.session.flush()
                for i in range(50):
                    questao = Questao(enunciado=f"Q {lote}-{i}", alternativa_correta="A", id_tema=base.id_tema,
                                      alternativas_json='{"A":"1","B":"2","C":"3","D":"4"}', explicacao="x")
                    db.session.add(questao)
                    db.session.flush()
                    db.session.add(DesafioQuestao(id_desafio=novo.id_desafio, id_questao=questao.id_questao))
                    db.session.add(RespostaDesafio(id_aluno=aluno["id_aluno"], id_desafio=novo.id_desafio,
                                                   id_questao=questao.id_questao, alternativa_escolhida="A",
                                                   correta=i % 3 != 0, pontos_ganhos=0, segundos_gastos=10,
                                                   data_resposta=agora - timedelta(days=i)))
            db.session.commit()
            consultas = []
            ouvinte = lambda *args, **kwargs: consultas.append(1)  # noqa: E731
            event.listen(db.engine, "before_cursor_execute", ouvinte)
            try:
                inicio = time.perf_counter()
                resposta = self.client.get("/api/learning/insights")
                duracao = time.perf_counter() - inicio
            finally:
                event.remove(db.engine, "before_cursor_execute", ouvinte)
        self.assertEqual(200, resposta.status_code)
        self.assertLess(duracao, 0.6)  # alvo de 150 ms nas consultas; folga para o teste em CI
        self.assertLess(len(consultas), 20)


if __name__ == "__main__":
    unittest.main()
