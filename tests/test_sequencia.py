import unittest
from datetime import date, timedelta
from types import SimpleNamespace

from tests.apoio_evolucao import BaseEvolucao, app_module


class TestSequenciaEfetiva(unittest.TestCase):
    def setUp(self):
        from services.aprendizado import regras
        self.regras = regras

    def aluno(self, ultimo, sequencia=4):
        return SimpleNamespace(ultimo_dia_ativo=ultimo, sequencia_atual=sequencia, foguinho=sequencia)

    def test_hoje_e_ontem_mantem_a_sequencia(self):
        dia = date(2026, 3, 10)
        self.assertEqual(4, self.regras.sequencia_efetiva(self.aluno("2026-03-10"), dia))
        self.assertEqual(4, self.regras.sequencia_efetiva(self.aluno("2026-03-09"), dia))

    def test_dois_dias_sem_estudar_zera_so_na_exibicao(self):
        aluno = self.aluno("2026-03-07")
        self.assertEqual(0, self.regras.sequencia_efetiva(aluno, date(2026, 3, 10)))
        self.assertEqual(4, aluno.sequencia_atual)  # a leitura não grava nada

    def test_sem_registro_ou_data_invalida(self):
        self.assertEqual(0, self.regras.sequencia_efetiva(self.aluno(None), date(2026, 3, 10)))
        self.assertEqual(0, self.regras.sequencia_efetiva(self.aluno("lixo"), date(2026, 3, 10)))

    def test_virada_do_dia_no_fuso_de_brasilia(self):
        from datetime import datetime, timezone
        # 02:30 UTC do dia 11 ainda é dia 10 em Brasília.
        momento = datetime(2026, 3, 11, 2, 30, tzinfo=timezone.utc)
        dia_brasilia = momento.astimezone(self.regras.FUSO_BRASILIA).date()
        self.assertEqual(date(2026, 3, 10), dia_brasilia)
        self.assertEqual(4, self.regras.sequencia_efetiva(self.aluno("2026-03-09"), dia_brasilia))
        self.assertEqual(0, self.regras.sequencia_efetiva(self.aluno("2026-03-09"), dia_brasilia + timedelta(days=1)))


class TestSequenciaNaApi(BaseEvolucao):
    def test_campos_novos_no_me_e_no_login(self):
        aluno = self.novo_aluno("seq")
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        me = self.client.get("/api/learning/me").get_json()
        self.assertEqual(1, me["sequencia_efetiva"])
        self.assertTrue(me["estudou_hoje"])
        from services.aprendizado.regras import hoje
        self.assertIn(hoje().isoformat(), me["dias_ativos_semana"])
        self.assertIn("sequencia_atual", me["aluno"])  # campo antigo continua
        self.client.post("/api/auth/logout")
        login = self.client.post("/api/auth/login", json={"email": aluno["email"], "senha": "senha-segura-123"}).get_json()
        self.assertIn("sequencia_efetiva", login)
        self.assertIn("dias_ativos_semana", login)

    def test_aluno_parado_ha_tres_dias_mostra_zero_e_mantem_o_recorde(self):
        aluno = self.novo_aluno("parado")
        from services.aprendizado.regras import hoje
        with self.contexto():
            registro = self.aluno_do_banco(aluno["id_aluno"])
            registro.ultimo_dia_ativo = (hoje() - timedelta(days=3)).isoformat()
            registro.sequencia_atual = 5
            registro.melhor_sequencia = 5
            self.db().session.commit()
        me = self.client.get("/api/learning/me").get_json()
        self.assertEqual(0, me["sequencia_efetiva"])
        self.assertEqual(5, me["aluno"]["melhor_sequencia"])
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        me = self.client.get("/api/learning/me").get_json()
        self.assertEqual(1, me["sequencia_efetiva"])
        self.assertEqual(5, me["aluno"]["melhor_sequencia"])

    def test_ranking_com_extra_traz_sequencia_efetiva(self):
        self.novo_aluno("rank-seq")
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        itens = self.client.get("/api/learning/ranking?limite=100&extra=1").get_json()["itens"]
        self.assertTrue(all("sequencia_efetiva" in item for item in itens))
        padrao = self.client.get("/api/learning/ranking?limite=100").get_json()["itens"]
        self.assertTrue(all("sequencia_efetiva" not in item for item in padrao))


class TestPreenchimentoDaAtividade(BaseEvolucao):
    def test_preenchimento_e_idempotente(self):
        self.novo_aluno("backfill")
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        from models.model_evolucao import AtividadeDiaria
        from services.aprendizado.manutencao import preencher_atividade_diaria
        with self.contexto():
            preencher_atividade_diaria()
            self.db().session.commit()
            primeira = sorted((a.id_aluno, a.dia, a.questoes_respondidas) for a in AtividadeDiaria.query.all())
            self.assertEqual(0, preencher_atividade_diaria())
            self.db().session.commit()
            segunda = sorted((a.id_aluno, a.dia, a.questoes_respondidas) for a in AtividadeDiaria.query.all())
        self.assertEqual(primeira, segunda)


if __name__ == "__main__":
    unittest.main()
