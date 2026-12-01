"""Tabelas da evolução do aluno: atividade por dia, preferências, jornadas, registro de pontos,
revisão inteligente, conquistas, denúncias de questão, recuperação de senha e explicações extras.
Todas são novas: nenhuma tabela antiga muda de forma."""
from datetime import datetime, timezone

from .database import db


def _agora_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AtividadeDiaria(db.Model):
    __tablename__ = "atividade_diaria"

    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), primary_key=True)
    dia = db.Column(db.Date, primary_key=True)
    questoes_respondidas = db.Column(db.Integer, nullable=False, default=0)
    minutos = db.Column(db.Integer, nullable=False, default=0)


class PreferenciaAluno(db.Model):
    __tablename__ = "preferencia_aluno"

    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), primary_key=True)
    dados = db.Column(db.Text, nullable=False, default="{}")
    atualizado_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)


class Jornada(db.Model):
    __tablename__ = "jornada"
    __table_args__ = (db.Index("ix_jornada_aluno_tema", "id_aluno", "id_tema"),)

    id_jornada = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), nullable=False)
    id_tema = db.Column(db.Integer, db.ForeignKey("Tema.id_tema"), nullable=False)
    quantidade_questoes = db.Column(db.Integer, nullable=False)
    dificuldade_base = db.Column(db.String(20), nullable=False)
    fases_planejadas = db.Column(db.Integer, nullable=False)
    criada_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)
    concluida_em = db.Column(db.DateTime, nullable=True)
    inferida = db.Column(db.Boolean, nullable=False, default=False)


class RegistroPontos(db.Model):
    """Cada mudança em Aluno.pontos, com o motivo. Aluno.pontos continua sendo o total oficial."""
    __tablename__ = "registro_pontos"
    __table_args__ = (db.Index("ix_registro_pontos_aluno_dia", "id_aluno", "dia"),)

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), nullable=False)
    quando = db.Column(db.DateTime, nullable=False, default=_agora_utc)
    dia = db.Column(db.Date, nullable=False)
    tipo = db.Column(db.String(30), nullable=False)
    pontos = db.Column(db.Integer, nullable=False, default=0)
    # Sem chave estrangeira: o registro continua valendo mesmo se o desafio for apagado no painel.
    id_desafio = db.Column(db.Integer, nullable=True)
    id_questao = db.Column(db.Integer, nullable=True)


class RevisaoItem(db.Model):
    __tablename__ = "revisao_item"
    __table_args__ = (db.Index("ix_revisao_item_aluno_proxima", "id_aluno", "proxima_em"),)

    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), primary_key=True)
    id_questao = db.Column(db.Integer, db.ForeignKey("Questao.id_questao"), primary_key=True)
    caixa = db.Column(db.Integer, nullable=False, default=1)
    proxima_em = db.Column(db.Date, nullable=True)
    acertos = db.Column(db.Integer, nullable=False, default=0)
    erros = db.Column(db.Integer, nullable=False, default=0)
    criado_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)
    atualizado_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)


class ConquistaAluno(db.Model):
    __tablename__ = "conquista_aluno"

    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), primary_key=True)
    id_conquista = db.Column(db.String(40), primary_key=True)
    desbloqueada_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)
    retroativa = db.Column(db.Boolean, nullable=False, default=False)


class DenunciaQuestao(db.Model):
    __tablename__ = "denuncia_questao"
    __table_args__ = (db.UniqueConstraint("id_questao", "id_aluno", name="uq_denuncia_questao_aluno"),)

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_questao = db.Column(db.Integer, db.ForeignKey("Questao.id_questao"), nullable=False, index=True)
    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), nullable=False, index=True)
    motivo = db.Column(db.String(30), nullable=False)
    detalhe = db.Column(db.Text, nullable=True)
    criada_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)
    status = db.Column(db.String(20), nullable=False, default="aberta")


class RecuperacaoSenha(db.Model):
    __tablename__ = "recuperacao_senha"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_aluno = db.Column(db.Integer, db.ForeignKey("Aluno.id_aluno"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    expira_em = db.Column(db.DateTime, nullable=False)
    usado_em = db.Column(db.DateTime, nullable=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)


class ExplicacaoExtra(db.Model):
    __tablename__ = "explicacao_extra"

    id_questao = db.Column(db.Integer, db.ForeignKey("Questao.id_questao"), primary_key=True)
    texto = db.Column(db.Text, nullable=False)
    criada_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)


class MarcoManutencao(db.Model):
    """Backfills já aplicados neste banco (cada um roda uma vez; rodar de novo não muda nada)."""
    __tablename__ = "marco_manutencao"

    nome = db.Column(db.String(60), primary_key=True)
    aplicado_em = db.Column(db.DateTime, nullable=False, default=_agora_utc)
