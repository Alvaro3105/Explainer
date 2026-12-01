import threading
import unittest

from tests.apoio_evolucao import BaseEvolucao, app_module, tema_com_banco_local


class TestJornadas(BaseEvolucao):
    def test_fase_1_cria_jornada_e_proximas_fases_ficam_ligadas(self):
        self.novo_aluno("jorn")
        fase1 = self.criar_desafio(dificuldade_base="facil")
        id_jornada = fase1["id_jornada"]
        self.assertIsNotNone(id_jornada)
        self.assertEqual(id_jornada, fase1["desafio"]["id_jornada"])
        self.concluir(fase1)
        fase2 = self.criar_desafio(fase_jornada=2, dificuldade_base="facil", id_jornada=id_jornada)
        self.assertEqual(id_jornada, fase2["id_jornada"])
        self.assertEqual("Normal", fase2["desafio"]["dificuldade"])
        jornadas = self.client.get("/api/learning/journeys?status=ativas").get_json()["jornadas"]
        jornada = next(j for j in jornadas if j["id_jornada"] == id_jornada)
        self.assertEqual("Fácil", jornada["dificuldade_base"])
        self.assertEqual(5, jornada["fases_planejadas"])
        self.assertEqual(["concluida", "em_andamento", "bloqueada", "bloqueada", "bloqueada"],
                         [f["status"] for f in jornada["fases"]])

    def test_navegador_antigo_sem_id_jornada_segue_a_jornada_aberta(self):
        self.novo_aluno("jorn")
        fase1 = self.criar_desafio()
        self.concluir(fase1)
        fase2 = self.criar_desafio(fase_jornada=2, dificuldade_base="normal")
        self.assertEqual(fase1["id_jornada"], fase2["id_jornada"])

    def test_continuar_em_outro_navegador(self):
        aluno = self.novo_aluno("jorn")
        fase1 = self.criar_desafio(dificuldade_base="facil")
        self.concluir(fase1)
        outro = app_module.app.test_client()
        outro.post("/api/auth/login", json={"email": aluno["email"], "senha": "senha-segura-123"})
        jornada = outro.get("/api/learning/journeys").get_json()["jornadas"][0]
        self.assertEqual(2, jornada["proxima_fase"])
        self.assertEqual("Normal", jornada["fases"][1]["dificuldade"])

    def test_servidor_continua_recusando_pular_fase(self):
        self.novo_aluno("jorn")
        fase1 = self.criar_desafio()
        pulo = self.criar_desafio(fase_jornada=3, dificuldade_base="normal", id_jornada=fase1["id_jornada"])
        self.assertEqual(1, pulo["desafio"]["nivel_mapa"])

    def test_jornada_de_outro_aluno_e_recusada(self):
        self.novo_aluno("dono")
        id_jornada = self.criar_desafio()["id_jornada"]
        self.client.post("/api/auth/logout")
        self.novo_aluno("intruso")
        resposta = self.client.post("/api/learning/challenges", json={
            "id_tema": tema_com_banco_local(self.client), "quantidade_questoes": 5, "dificuldade": "normal",
            "id_jornada": id_jornada})
        self.assertEqual(404, resposta.status_code)

    def test_jornada_com_tema_ou_quantidade_diferente_e_recusada(self):
        self.novo_aluno("jorn")
        id_jornada = self.criar_desafio()["id_jornada"]
        resposta = self.client.post("/api/learning/challenges", json={
            "id_tema": tema_com_banco_local(self.client), "quantidade_questoes": 10, "dificuldade": "normal",
            "id_jornada": id_jornada})
        self.assertEqual(400, resposta.status_code)

    def test_concluir_a_ultima_fase_marca_a_jornada_uma_vez(self):
        self.novo_aluno("jorn")
        fase = self.criar_desafio(quantidade_questoes=20, dificuldade_base="normal")
        id_jornada = fase["id_jornada"]
        self.concluir(fase)
        fase2 = self.criar_desafio(quantidade_questoes=20, fase_jornada=2, dificuldade_base="normal", id_jornada=id_jornada)
        self.responder_todas(fase2)
        id_desafio = fase2["desafio"]["id_desafio"]
        resultados = []

        def concluir():
            cliente = self.client
            resultados.append(cliente.post(f"/api/learning/challenges/{id_desafio}/complete", json={}).get_json())

        concluir()
        concluir()
        self.assertTrue(resultados[0]["jornada_concluida"])
        self.assertTrue(resultados[1]["ja_concluido"])
        from models.model_evolucao import Jornada
        with self.contexto():
            jornada = self.db().session.get(Jornada, id_jornada)
            self.assertIsNotNone(jornada.concluida_em)
            primeira = jornada.concluida_em
        self.client.post(f"/api/learning/challenges/{id_desafio}/complete", json={})
        with self.contexto():
            self.assertEqual(primeira, self.db().session.get(Jornada, id_jornada).concluida_em)
        concluidas = self.client.get("/api/learning/journeys?status=concluidas").get_json()["jornadas"]
        self.assertIn(id_jornada, [j["id_jornada"] for j in concluidas])

    def test_status_invalido(self):
        self.novo_aluno("jorn")
        self.assertEqual(400, self.client.get("/api/learning/journeys?status=xyz").status_code)

    def test_fase_gerada_e_abandonada_nao_deixa_jornada_vazia(self):
        self.novo_aluno("jorn")
        self.criar_desafio()
        self.criar_desafio()  # troca a fase 1 sem respostas por outra
        jornadas = self.client.get("/api/learning/journeys?status=todas").get_json()["jornadas"]
        self.assertEqual(1, len(jornadas))


class TestPreenchimentoDasJornadas(BaseEvolucao):
    def test_preenchimento_agrupa_e_e_idempotente(self):
        self.novo_aluno("jorn-antigo")
        fase1 = self.criar_desafio()
        self.concluir(fase1)
        from models.model_desafio import Desafio
        from models.model_evolucao import Jornada
        from services.aprendizado.manutencao import preencher_jornadas
        with self.contexto():
            desafio = self.db().session.get(Desafio, fase1["desafio"]["id_desafio"])
            jornada_antiga = desafio.id_jornada
            desafio.id_jornada = None  # simula um banco de antes das jornadas
            self.db().session.flush()
            self.db().session.delete(self.db().session.get(Jornada, jornada_antiga))
            self.db().session.commit()
            preencher_jornadas()
            self.db().session.commit()
            nova = self.db().session.get(Desafio, fase1["desafio"]["id_desafio"]).id_jornada
            self.assertIsNotNone(nova)
            self.assertTrue(self.db().session.get(Jornada, nova).inferida)
            total = Jornada.query.count()
            self.assertEqual(0, preencher_jornadas())
            self.db().session.commit()
            self.assertEqual(total, Jornada.query.count())


if __name__ == "__main__":
    unittest.main()
