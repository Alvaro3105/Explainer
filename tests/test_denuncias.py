import os
import unittest

from tests.apoio_evolucao import BaseEvolucao


class TestDenuncias(BaseEvolucao):
    def test_aluno_denuncia_questao_que_respondeu(self):
        self.novo_aluno("den")
        desafio = self.criar_desafio()
        id_questao = desafio["questoes"][0]["id_questao"]
        self.assertEqual(404, self.client.post(f"/api/learning/questions/{id_questao}/report",
                                               json={"motivo": "gabarito_errado"}).status_code)  # ainda não respondeu
        self.responder(desafio, 0)
        resposta = self.client.post(f"/api/learning/questions/{id_questao}/report",
                                    json={"motivo": "gabarito_errado", "detalhe": "A letra C também serve."})
        self.assertEqual(201, resposta.status_code)
        de_novo = self.client.post(f"/api/learning/questions/{id_questao}/report", json={"motivo": "outro"}).get_json()
        self.assertTrue(de_novo["ja_denunciada"])

    def test_validacao(self):
        self.novo_aluno("den")
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        id_questao = desafio["questoes"][0]["id_questao"]
        self.assertEqual(400, self.client.post(f"/api/learning/questions/{id_questao}/report", json={"motivo": "xyz"}).status_code)
        self.assertEqual(400, self.client.post(f"/api/learning/questions/{id_questao}/report",
                                               json={"motivo": "outro", "detalhe": "a" * 301}).status_code)

    def test_outro_aluno_nao_denuncia(self):
        self.novo_aluno("den-dono")
        desafio = self.criar_desafio()
        self.responder(desafio, 0)
        self.client.post("/api/auth/logout")
        self.novo_aluno("den-intruso")
        id_questao = desafio["questoes"][0]["id_questao"]
        self.assertEqual(404, self.client.post(f"/api/learning/questions/{id_questao}/report", json={"motivo": "outro"}).status_code)

    def test_painel_lista_e_corrige_sem_mexer_nos_pontos(self):
        aluno = self.novo_aluno("den-admin")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        id_questao = desafio["questoes"][0]["id_questao"]
        self.client.post(f"/api/learning/questions/{id_questao}/report", json={"motivo": "gabarito_errado"})
        pontos = self.pontos()
        self.assertEqual(403, self.client.get("/api/admin/denuncias").status_code)
        os.environ["ADMIN_EMAILS"] = aluno["email"]
        try:
            lista = self.client.get("/api/admin/denuncias").get_json()["denuncias"]
            denuncia = next(d for d in lista if d["id_questao"] == id_questao)
            self.assertEqual("Gabarito errado", denuncia["motivo_texto"])
            resposta = self.client.post(f"/api/admin/denuncias/{denuncia['id']}", json={
                "acao": "corrigir", "alternativa_correta": "B", "explicacao": "Explicação revisada."})
            self.assertEqual(200, resposta.status_code, resposta.get_data(as_text=True))
            self.assertEqual(0, resposta.get_json()["alunos_compensados"])
            self.assertEqual(pontos, self.pontos())
            self.assertEqual(200, self.client.get("/denuncias.html").status_code)
        finally:
            os.environ.pop("ADMIN_EMAILS", None)
        self.assertEqual(404, self.client.get("/denuncias.html").status_code)

    def test_questao_denunciada_sai_da_revisao(self):
        self.novo_aluno("den-rev")
        desafio = self.criar_desafio()
        self.responder(desafio, 0, certa=False)
        id_questao = desafio["questoes"][0]["id_questao"]
        from models.model_evolucao import RevisaoItem
        from services.aprendizado.regras import hoje
        with self.contexto():
            item = RevisaoItem.query.filter_by(id_questao=id_questao).first()
            item.proxima_em = hoje()
            self.db().session.commit()
        self.assertIn(id_questao, [q["id_questao"] for q in self.client.get("/api/learning/review/today").get_json()["questoes"]])
        self.client.post(f"/api/learning/questions/{id_questao}/report", json={"motivo": "enunciado_confuso"})
        self.assertNotIn(id_questao, [q["id_questao"] for q in self.client.get("/api/learning/review/today").get_json()["questoes"]])


if __name__ == "__main__":
    unittest.main()
