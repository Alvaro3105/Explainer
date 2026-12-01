import unittest

from tests.apoio_evolucao import BaseEvolucao


class TestHistoricoComFiltros(BaseEvolucao):
    def preparar(self):
        self.novo_aluno("hist")
        aprovado = self.criar_desafio()
        self.concluir(aprovado)
        reprovado = self.criar_desafio(fase_jornada=2, dificuldade_base="normal")
        self.concluir(reprovado, acertos=1)
        revisao = self.client.post("/api/learning/challenges", json={"refazer": True, "refazer_de": aprovado["desafio"]["id_desafio"]}).get_json()
        self.concluir(revisao)
        return aprovado, reprovado, revisao

    def test_sem_parametros_e_identico_ao_antigo(self):
        self.preparar()
        dados = self.client.get("/api/learning/history").get_json()
        self.assertEqual({"historico"}, set(dados))
        self.assertEqual(3, len(dados["historico"]))
        self.assertNotIn("id_jornada", dados["historico"][0])

    def test_filtro_por_resultado(self):
        self.preparar()
        for resultado, esperado in (("aprovado", 1), ("reprovado", 1), ("revisao", 1)):
            with self.subTest(resultado=resultado):
                dados = self.client.get(f"/api/learning/history?resultado={resultado}").get_json()
                self.assertEqual(esperado, dados["total"])
                self.assertIn("tem_mais", dados)
        self.assertEqual(400, self.client.get("/api/learning/history?resultado=xyz").status_code)

    def test_paginacao_e_busca(self):
        self.preparar()
        primeira = self.client.get("/api/learning/history?limite=2&pagina=1").get_json()
        self.assertEqual(2, len(primeira["historico"]))
        self.assertTrue(primeira["tem_mais"])
        segunda = self.client.get("/api/learning/history?limite=2&pagina=2").get_json()
        self.assertEqual(1, len(segunda["historico"]))
        self.assertEqual(3, self.client.get("/api/learning/history?q=sistema").get_json()["total"])
        self.assertEqual(0, self.client.get("/api/learning/history?q=zzzz").get_json()["total"])
        self.assertEqual(3, self.client.get("/api/learning/history?materia=Física").get_json()["total"])
        self.assertEqual(50, self.client.get("/api/learning/history?limite=999").get_json()["limite"])

    def test_correcao_so_depois_de_avaliar(self):
        self.novo_aluno("hist")
        desafio = self.criar_desafio()
        id_desafio = desafio["desafio"]["id_desafio"]
        self.responder(desafio, 0)
        em_andamento = self.client.get(f"/api/learning/challenges/{id_desafio}").get_json()
        self.assertNotIn("correcao", em_andamento)
        self.assertNotIn("alternativa_correta", str(em_andamento["questoes"]))
        self.concluir_restante(desafio)
        concluido = self.client.get(f"/api/learning/challenges/{id_desafio}").get_json()
        self.assertEqual(5, len(concluido["correcao"]))
        primeira = concluido["correcao"][0]
        self.assertIn(primeira["alternativa_correta"], "ABCD")
        self.assertEqual(7, primeira["segundos_gastos"])
        self.assertTrue(primeira["explicacao"])

    def concluir_restante(self, desafio):
        for indice in range(1, len(desafio["questoes"])):
            self.responder(desafio, indice)
        self.client.post(f"/api/learning/challenges/{desafio['desafio']['id_desafio']}/complete", json={})

    def test_conclusao_traz_detalhes_novos(self):
        self.novo_aluno("hist")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        for indice in range(1, 5):
            self.responder(desafio, indice)
        conclusao = self.client.post(f"/api/learning/challenges/{desafio['desafio']['id_desafio']}/complete", json={}).get_json()
        self.assertEqual({"acertos": 60, "erros": 0, "bonus_fase": 10, "bonus_perfeito": 0, "bonus_jornada": 0},
                         conclusao["detalhe_pontos"])  # errou a 1ª com 0 pontos: não perdeu nada
        self.assertEqual(35, conclusao["tempo_total_segundos"])
        self.assertEqual(7, conclusao["tempo_medio_segundos"])
        self.assertEqual(1, len(conclusao["questoes_erradas"]))
        self.assertIn("conquistas_novas", conclusao)
        self.assertIn("sugestao", conclusao)


if __name__ == "__main__":
    unittest.main()
