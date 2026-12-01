"""A fase tem exatamente a quantidade escolhida (5, 10, 15 ou 20), com IA, banco local ou revisão."""
import unittest
from unittest import mock

from tests.apoio_evolucao import BaseEvolucao, app_module


def lote(n, prefixo="Q"):
    return [{"enunciado": f"{prefixo} {i} sobre o Sistema Solar?", "alternativas": {"A": "a", "B": "b", "C": "c", "D": "d"},
             "alternativa_correta": "A", "explicacao": "Porque sim."} for i in range(n)]


class TestQuantidadeExata(BaseEvolucao):
    def contar_vinculos(self, id_desafio):
        from models.model_desafio_questao import DesafioQuestao
        with self.contexto():
            return DesafioQuestao.query.filter_by(id_desafio=id_desafio).count()

    def test_gerador_com_sobra_grava_exatamente_n(self):
        self.novo_aluno("qtd")
        for n in (5, 10, 15, 20):
            with self.subTest(n=n), mock.patch("services.aprendizado.desafio_service.gerar_questoes",
                                               return_value=(lote(n + 3, f"Sobra{n}"), "ia")):
                dados = self.criar_desafio(quantidade_questoes=n)
                self.assertEqual(n, len(dados["questoes"]))
                self.assertEqual(n, self.contar_vinculos(dados["desafio"]["id_desafio"]))

    def test_gerador_com_falta_recusa_e_nao_grava(self):
        self.novo_aluno("qtd")
        from models.model_desafio import Desafio
        for n in (5, 10, 15, 20):
            with self.subTest(n=n), mock.patch("services.aprendizado.desafio_service.gerar_questoes",
                                               return_value=(lote(n - 1, f"Falta{n}"), "ia")):
                with self.contexto():
                    antes = Desafio.query.count()
                corpo = {"id_tema": self.tema(), "quantidade_questoes": n, "dificuldade": "normal"}
                resposta = self.client.post("/api/learning/challenges", json=corpo)
                self.assertEqual(502, resposta.status_code)
                with self.contexto():
                    self.assertEqual(antes, Desafio.query.count())

    def test_gerador_exato(self):
        self.novo_aluno("qtd")
        for n in (5, 10, 15, 20):
            with self.subTest(n=n), mock.patch("services.aprendizado.desafio_service.gerar_questoes",
                                               return_value=(lote(n, f"Exato{n}"), "ia")):
                self.assertEqual(n, len(self.criar_desafio(quantidade_questoes=n)["questoes"]))

    def test_banco_local_gera_exatamente_n(self):
        self.novo_aluno("qtd")
        for n in (5, 10, 15, 20):
            with self.subTest(n=n):
                self.assertEqual(n, len(self.criar_desafio(quantidade_questoes=n)["questoes"]))

    def test_revisao_tem_o_mesmo_n(self):
        self.novo_aluno("qtd")
        desafio = self.criar_desafio(quantidade_questoes=10)
        self.concluir(desafio)
        revisao = self.client.post("/api/learning/challenges", json={"refazer": True, "refazer_de": desafio["desafio"]["id_desafio"]}).get_json()
        self.assertEqual(10, len(revisao["questoes"]))

    def tema(self):
        from tests.test_api import tema_com_banco_local
        return tema_com_banco_local(self.client)


if __name__ == "__main__":
    unittest.main()
