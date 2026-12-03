import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from tests.apoio_evolucao import BaseEvolucao, email_novo

SMTP = {"SMTP_HOST": "smtp.exemplo.com", "SMTP_PORT": "587", "SMTP_USUARIO": "u", "SMTP_SENHA": "s",
        "EMAIL_REMETENTE": "naoresponda@exemplo.com", "URL_PUBLICA": "https://explainer.exemplo.com"}


class TestRecuperacaoDeSenha(BaseEvolucao):
    def setUp(self):
        super().setUp()
        from services.aprendizado import limitador
        limitador.limpar()

    def test_sem_smtp_fica_escondida(self):
        self.assertFalse(self.client.get("/api/config").get_json()["recuperacao_senha"])
        self.assertEqual(404, self.client.post("/api/auth/forgot-password", json={"email": "x@exemplo.com"}).status_code)

    def test_fluxo_completo_com_token_guardado_so_como_hash(self):
        email = email_novo("rec")
        self.registrar(email)
        self.client.post("/api/auth/logout")
        enviados = []
        with mock.patch.dict(os.environ, SMTP), \
                mock.patch("services.aprendizado.recuperacao_service.enviar_email",
                           side_effect=lambda destino, assunto, texto: enviados.append(texto)):
            self.assertTrue(self.client.get("/api/config").get_json()["recuperacao_senha"])
            resposta = self.client.post("/api/auth/forgot-password", json={"email": email})
            inexistente = self.client.post("/api/auth/forgot-password", json={"email": "ninguem@exemplo.com"})
            self.assertEqual(resposta.get_json()["mensagem"], inexistente.get_json()["mensagem"])  # não revela contas
            self.assertEqual(1, len(enviados))
            token = enviados[0].split("redefinir=")[1].split()[0]
            from models.model_evolucao import RecuperacaoSenha
            with self.contexto():
                registro = RecuperacaoSenha.query.order_by(RecuperacaoSenha.id.desc()).first()
                self.assertNotEqual(token, registro.token_hash)
                self.assertEqual(64, len(registro.token_hash))
            curta = self.client.post("/api/auth/reset-password", json={"token": token, "senha_nova": "123"})
            self.assertEqual(400, curta.status_code)
            ok = self.client.post("/api/auth/reset-password", json={"token": token, "senha_nova": "nova-senha-forte"})
            self.assertEqual(200, ok.status_code, ok.get_data(as_text=True))
            de_novo = self.client.post("/api/auth/reset-password", json={"token": token, "senha_nova": "outra-senha-forte"})
            self.assertEqual(400, de_novo.status_code)  # uso único
        self.assertEqual(200, self.client.post("/api/auth/login", json={"email": email, "senha": "nova-senha-forte"}).status_code)

    def test_link_usa_a_url_publica_e_ignora_o_host_do_pedido(self):
        email = email_novo("rec")
        self.registrar(email)
        self.client.post("/api/auth/logout")
        enviados = []
        with mock.patch.dict(os.environ, SMTP),                 mock.patch("services.aprendizado.recuperacao_service.enviar_email",
                           side_effect=lambda destino, assunto, texto: enviados.append(texto)):
            self.client.post("/api/auth/forgot-password", json={"email": email},
                             headers={"Host": "site-falso.exemplo", "X-Forwarded-Host": "site-falso.exemplo"})
        self.assertEqual(1, len(enviados))
        self.assertIn("https://explainer.exemplo.com/?redefinir=", enviados[0])
        self.assertNotIn("site-falso", enviados[0])

    def test_sem_url_publica_valida_a_recuperacao_fica_desligada(self):
        for valor in ("", "explainer.exemplo.com", "javascript:alert(1)", "https://x.exemplo.com/?a=1"):
            with self.subTest(valor=valor), mock.patch.dict(os.environ, {**SMTP, "URL_PUBLICA": valor}):
                self.assertFalse(self.client.get("/api/config").get_json()["recuperacao_senha"])
                self.assertEqual(404, self.client.post("/api/auth/forgot-password",
                                                       json={"email": "x@exemplo.com"}).status_code)

    def test_token_expirado(self):
        email = email_novo("rec")
        self.registrar(email)
        enviados = []
        with mock.patch.dict(os.environ, SMTP), \
                mock.patch("services.aprendizado.recuperacao_service.enviar_email",
                           side_effect=lambda destino, assunto, texto: enviados.append(texto)):
            self.client.post("/api/auth/forgot-password", json={"email": email})
            token = enviados[0].split("redefinir=")[1].split()[0]
            from models.model_evolucao import RecuperacaoSenha
            with self.contexto():
                registro = RecuperacaoSenha.query.order_by(RecuperacaoSenha.id.desc()).first()
                registro.expira_em = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
                self.db().session.commit()
            self.assertEqual(400, self.client.post("/api/auth/reset-password", json={"token": token, "senha_nova": "nova-senha-forte"}).status_code)

    def test_limite_por_email(self):
        with mock.patch.dict(os.environ, SMTP), mock.patch("services.aprendizado.recuperacao_service.enviar_email"):
            codigos = [self.client.post("/api/auth/forgot-password", json={"email": "limite@exemplo.com"}).status_code for _ in range(6)]
        self.assertEqual([200] * 5 + [429], codigos)


if __name__ == "__main__":
    unittest.main()
