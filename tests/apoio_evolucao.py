"""Apoio dos testes dos recursos novos: usa o mesmo app e o mesmo banco de tests/test_api.py."""
import uuid

from tests.test_api import BaseApi, app_module, tema_com_banco_local  # noqa: F401


def email_novo(prefixo="aluno"):
    return f"{prefixo}-{uuid.uuid4().hex[:10]}@exemplo.com"


class BaseEvolucao(BaseApi):

    def novo_aluno(self, prefixo="aluno"):
        return self.registrar(email_novo(prefixo))

    def contexto(self):
        return app_module.app.app_context()

    def db(self):
        return app_module.d.db

    def aluno_do_banco(self, id_aluno):
        from models.model_aluno import Aluno
        return self.db().session.get(Aluno, id_aluno)

    def responder(self, desafio, indice, certa=True):
        questao = desafio["questoes"][indice]
        gabarito = self.gabarito(questao["id_questao"])
        letra = gabarito if certa else next(x for x in "ABCD" if x != gabarito)
        resposta = self.client.post(f"/api/learning/challenges/{desafio['desafio']['id_desafio']}/answer",
                                    json={"id_questao": questao["id_questao"], "alternativa": letra, "segundos_gastos": 7})
        self.assertEqual(200, resposta.status_code, resposta.get_data(as_text=True))
        return resposta.get_json()
