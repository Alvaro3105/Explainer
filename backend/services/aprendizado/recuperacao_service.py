"""'Esqueci minha senha': só funciona com o SMTP configurado no .env. Sem ele, o link fica escondido
e o script backend/scripts/redefinir_senha.py continua sendo o caminho."""
import hashlib
import os
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import urlsplit

from werkzeug.security import generate_password_hash

from models.model_evolucao import RecuperacaoSenha
from repositories.aluno_repositories import AlunoRepository
from repositories.evolucao_repository import RecuperacaoRepository
from repositories.transacao import Transacao
from services.aprendizado.conta_service import limpar_falhas_do_email
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.limitador import conferir

VALIDADE_MINUTOS = 30
MENSAGEM_PADRAO = ("Se existir uma conta com este e-mail, enviamos um link para criar uma nova senha. "
                   "Confira sua caixa de entrada e o spam. O link vale por 30 minutos.")
VARIAVEIS_SMTP = ("SMTP_HOST", "SMTP_PORT", "SMTP_USUARIO", "SMTP_SENHA", "EMAIL_REMETENTE")


def _agora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def url_publica():
    """Endereço oficial do site (URL_PUBLICA no .env), usado no link do e-mail.

    O link nunca é montado com o endereço que veio no pedido: o cabeçalho Host pode ser
    trocado por quem pede a recuperação, e o e-mail verdadeiro levaria o aluno (e o token)
    para outro site. Sem URL_PUBLICA válida, a recuperação por e-mail fica desligada.
    """
    valor = os.getenv("URL_PUBLICA", "").strip().rstrip("/")
    partes = urlsplit(valor)
    if partes.scheme not in ("https", "http") or not partes.netloc or partes.query or partes.fragment:
        return ""
    return valor


def smtp_configurado():
    return all(os.getenv(nome, "").strip() for nome in VARIAVEIS_SMTP) and bool(url_publica())


def hash_do_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def enviar_email(destino, assunto, texto):
    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = os.getenv("EMAIL_REMETENTE", "").strip()
    mensagem["To"] = destino
    mensagem.set_content(texto)
    with smtplib.SMTP(os.getenv("SMTP_HOST", "").strip(), int(os.getenv("SMTP_PORT", "587").strip()), timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(os.getenv("SMTP_USUARIO", "").strip(), os.getenv("SMTP_SENHA", "").strip())
        smtp.send_message(mensagem)


class RecuperacaoService:

    def pedir(self, email, ip):
        if not smtp_configurado():
            raise ErroDeNegocio("A recuperação de senha por e-mail não está disponível.", 404)
        email = str(email or "").strip().lower()[:120]
        conferir("recuperacao_ip", ip or "desconhecido", 20, 3600, "Muitos pedidos desta rede. Tente mais tarde.")
        conferir("recuperacao_email", email, 5, 3600, "Muitos pedidos para este e-mail. Tente mais tarde.")
        aluno = AlunoRepository.buscar_por_email(email) if email else None
        if aluno:
            token = secrets.token_urlsafe(32)
            RecuperacaoRepository.adicionar(RecuperacaoSenha(
                id_aluno=aluno.id_aluno, token_hash=hash_do_token(token),
                expira_em=_agora() + timedelta(minutes=VALIDADE_MINUTOS)))
            Transacao.confirmar()
            link = f"{url_publica()}/?redefinir={token}"
            try:
                enviar_email(aluno.email, "ExplAIner: crie uma nova senha", (
                    f"Olá, {aluno.nick or aluno.nome.split()[0]}!\n\n"
                    "Recebemos um pedido para criar uma nova senha na sua conta do ExplAIner.\n"
                    f"Use este link nos próximos {VALIDADE_MINUTOS} minutos:\n\n{link}\n\n"
                    "Se não foi você, ignore este e-mail: sua senha atual continua valendo.\n\nEquipe ExplAIner"))
            except (OSError, smtplib.SMTPException, ValueError):
                # O motivo exato fica fora do log e da resposta, que é sempre a mesma.
                print("AVISO: não foi possível enviar o e-mail de recuperação de senha.")
        return {"ok": True, "mensagem": MENSAGEM_PADRAO}

    def redefinir(self, token, senha_nova, ip=None):
        if not smtp_configurado():
            raise ErroDeNegocio("A recuperação de senha por e-mail não está disponível.", 404)
        token = str(token or "").strip()
        senha_nova = str(senha_nova or "")
        if len(senha_nova) < 8:
            raise ErroDeNegocio("A nova senha deve ter pelo menos 8 caracteres.")
        if len(senha_nova) > 200:
            raise ErroDeNegocio("A nova senha é longa demais.")
        conferir("redefinir_ip", ip or "desconhecido", 30, 3600, "Muitas tentativas. Tente mais tarde.")
        registro = RecuperacaoRepository.por_hash(hash_do_token(token)) if token else None
        agora = _agora()
        if not registro or registro.usado_em is not None or registro.expira_em < agora:
            raise ErroDeNegocio("Este link é inválido ou expirou. Peça um novo.", 400)
        aluno = AlunoRepository.buscar_por_id(registro.id_aluno)
        if not aluno:
            raise ErroDeNegocio("Este link é inválido ou expirou. Peça um novo.", 400)
        aluno.senha = generate_password_hash(senha_nova)
        RecuperacaoRepository.invalidar_do_aluno(aluno.id_aluno, agora)
        Transacao.confirmar()
        limpar_falhas_do_email(aluno.email)
        return {"ok": True, "mensagem": "Senha alterada. Entre com a nova senha."}
