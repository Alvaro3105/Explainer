import unittest

from tests.apoio_evolucao import BaseEvolucao, app_module


class TestRegistroDePontos(BaseEvolucao):
    def soma(self, id_aluno):
        from repositories.evolucao_repository import RegistroPontosRepository
        with self.contexto():
            return RegistroPontosRepository.soma_do_aluno(id_aluno)

    def tipos(self, id_aluno):
        from models.model_evolucao import RegistroPontos
        with self.contexto():
            return sorted(r.tipo for r in RegistroPontos.query.filter_by(id_aluno=id_aluno).all())

    def test_livro_bate_com_os_pontos_em_acertos_erros_e_bonus(self):
        aluno = self.novo_aluno("livro")
        desafio = self.criar_desafio()
        self.concluir(desafio, acertos=4)
        self.assertEqual(self.pontos(), self.soma(aluno["id_aluno"]))
        perfeito = self.criar_desafio(fase_jornada=2, dificuldade_base="normal")
        self.concluir(perfeito)
        self.assertEqual(self.pontos(), self.soma(aluno["id_aluno"]))
        tipos = self.tipos(aluno["id_aluno"])
        self.assertIn("bonus_fase", tipos)
        self.assertIn("bonus_perfeito", tipos)
        self.assertIn("erro", tipos)

    def test_pontuacao_antiga_nao_muda(self):
        self.novo_aluno("livro")
        desafio = self.criar_desafio()  # Normal: 15 por acerto
        self.responder(desafio, 0, certa=True)
        self.assertEqual(15, self.pontos())
        self.responder(desafio, 1, certa=False)
        self.assertEqual(11, self.pontos())  # perde (15+3)//4 = 4

    def test_revisao_nao_escreve_no_livro(self):
        aluno = self.novo_aluno("livro")
        desafio = self.criar_desafio()
        self.concluir(desafio)
        antes = self.tipos(aluno["id_aluno"])
        revisao = self.client.post("/api/learning/challenges", json={"refazer": True, "refazer_de": desafio["desafio"]["id_desafio"]}).get_json()
        self.concluir(revisao)
        self.assertEqual(antes, self.tipos(aluno["id_aluno"]))

    def test_ajuste_do_painel_entra_como_ajuste_admin(self):
        import os
        aluno = self.novo_aluno("livro")
        os.environ["ADMIN_EMAILS"] = aluno["email"]
        try:
            resposta = self.client.put(f"/alunos/{aluno['id_aluno']}", json={"pontos": 70})
            self.assertEqual(200, resposta.status_code, resposta.get_data(as_text=True))
        finally:
            os.environ.pop("ADMIN_EMAILS", None)
        self.assertIn("ajuste_admin", self.tipos(aluno["id_aluno"]))
        self.assertEqual(70, self.soma(aluno["id_aluno"]))

    def test_conferencia_so_informa(self):
        aluno = self.novo_aluno("livro")
        with self.contexto():
            registro = self.aluno_do_banco(aluno["id_aluno"])
            registro.pontos = 999  # mudança feita por fora (antes do livro existir)
            self.db().session.commit()
            from services.aprendizado.manutencao import conferir_registro_pontos
            diferencas = {d["id_aluno"]: d for d in conferir_registro_pontos()}
            self.assertEqual(999, diferencas[aluno["id_aluno"]]["diferenca"])
            self.assertEqual(999, self.aluno_do_banco(aluno["id_aluno"]).pontos)


class TestPreenchimentoDoLivro(BaseEvolucao):
    def test_preenchimento_recria_o_livro_e_e_idempotente(self):
        aluno = self.novo_aluno("livro-antigo")
        desafio = self.criar_desafio()
        self.concluir(desafio)
        from models.model_evolucao import RegistroPontos
        from services.aprendizado.manutencao import preencher_registro_pontos
        with self.contexto():
            RegistroPontos.query.filter_by(id_aluno=aluno["id_aluno"]).delete()
            self.db().session.commit()
            preencher_registro_pontos()
            self.db().session.commit()
            linhas = sorted((r.tipo, r.pontos) for r in RegistroPontos.query.filter_by(id_aluno=aluno["id_aluno"]).all())
            self.assertIn(("bonus_fase_estimado", 10), linhas)
            self.assertIn(("bonus_perfeito_estimado", 25), linhas)
            self.assertEqual(0, preencher_registro_pontos())
            self.db().session.commit()
            depois = sorted((r.tipo, r.pontos) for r in RegistroPontos.query.filter_by(id_aluno=aluno["id_aluno"]).all())
            self.assertEqual(linhas, depois)
            self.assertEqual(self.aluno_do_banco(aluno["id_aluno"]).pontos, sum(p for _, p in linhas))


if __name__ == "__main__":
    unittest.main()
