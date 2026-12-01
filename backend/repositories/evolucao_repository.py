from datetime import timedelta

from sqlalchemy import func

from models.database import db
from models.model_evolucao import (
    AtividadeDiaria, ConquistaAluno, DenunciaQuestao, ExplicacaoExtra, Jornada, MarcoManutencao,
    PreferenciaAluno, RecuperacaoSenha, RegistroPontos, RevisaoItem,
)


class AtividadeRepository:

    @staticmethod
    def buscar(id_aluno, dia):
        return db.session.get(AtividadeDiaria, (id_aluno, dia))

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def dias_com_atividade(id_aluno, inicio, fim):
        linhas = (db.session.query(AtividadeDiaria.dia)
                  .filter(AtividadeDiaria.id_aluno == id_aluno, AtividadeDiaria.dia >= inicio,
                          AtividadeDiaria.dia <= fim)
                  .order_by(AtividadeDiaria.dia.asc()).all())
        return [linha[0] for linha in linhas]

    @staticmethod
    def periodo(id_aluno, inicio, fim):
        return (AtividadeDiaria.query
                .filter(AtividadeDiaria.id_aluno == id_aluno, AtividadeDiaria.dia >= inicio,
                        AtividadeDiaria.dia <= fim)
                .order_by(AtividadeDiaria.dia.asc()).all())

    @staticmethod
    def remover_do_aluno(id_aluno):
        AtividadeDiaria.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)


class RegistroPontosRepository:

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def soma_do_aluno(id_aluno):
        return db.session.query(func.coalesce(func.sum(RegistroPontos.pontos), 0)).filter(
            RegistroPontos.id_aluno == id_aluno).scalar() or 0

    @staticmethod
    def xp_acumulado(id_aluno):
        return db.session.query(func.coalesce(func.sum(RegistroPontos.pontos), 0)).filter(
            RegistroPontos.id_aluno == id_aluno, RegistroPontos.pontos > 0).scalar() or 0

    @staticmethod
    def somas_por_dia(id_aluno, inicio, fim):
        linhas = (db.session.query(RegistroPontos.dia, func.sum(RegistroPontos.pontos))
                  .filter(RegistroPontos.id_aluno == id_aluno, RegistroPontos.dia >= inicio,
                          RegistroPontos.dia <= fim)
                  .group_by(RegistroPontos.dia).all())
        return {dia: int(total or 0) for dia, total in linhas}

    @staticmethod
    def soma_no_periodo(id_aluno, inicio, fim):
        return db.session.query(func.coalesce(func.sum(RegistroPontos.pontos), 0)).filter(
            RegistroPontos.id_aluno == id_aluno, RegistroPontos.dia >= inicio,
            RegistroPontos.dia <= fim).scalar() or 0

    @staticmethod
    def ranking_do_periodo(inicio, fim):
        """[(id_aluno, pontos)] de quem tem ao menos um registro no período."""
        return (db.session.query(RegistroPontos.id_aluno, func.sum(RegistroPontos.pontos))
                .filter(RegistroPontos.dia >= inicio, RegistroPontos.dia <= fim)
                .group_by(RegistroPontos.id_aluno).all())

    @staticmethod
    def existe_resposta(id_aluno, id_desafio, id_questao):
        return db.session.query(RegistroPontos.id).filter(
            RegistroPontos.id_aluno == id_aluno, RegistroPontos.id_desafio == id_desafio,
            RegistroPontos.id_questao == id_questao,
            RegistroPontos.tipo.in_(("acerto", "erro"))).first() is not None

    @staticmethod
    def existe_bonus(id_aluno, id_desafio):
        return db.session.query(RegistroPontos.id).filter(
            RegistroPontos.id_aluno == id_aluno, RegistroPontos.id_desafio == id_desafio,
            RegistroPontos.tipo.like("bonus%")).first() is not None

    @staticmethod
    def remover_do_aluno(id_aluno):
        RegistroPontos.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)


class PreferenciaRepository:

    @staticmethod
    def buscar(id_aluno):
        return db.session.get(PreferenciaAluno, id_aluno)

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def remover_do_aluno(id_aluno):
        PreferenciaAluno.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)


class JornadaRepository:

    @staticmethod
    def buscar(id_jornada):
        return db.session.get(Jornada, id_jornada) if id_jornada else None

    @staticmethod
    def adicionar(jornada):
        db.session.add(jornada)
        db.session.flush()

    @staticmethod
    def do_aluno(id_aluno, ativas=None, limite=50):
        consulta = Jornada.query.filter_by(id_aluno=id_aluno)
        if ativas is True:
            consulta = consulta.filter(Jornada.concluida_em.is_(None))
        elif ativas is False:
            consulta = consulta.filter(Jornada.concluida_em.isnot(None))
        return consulta.order_by(Jornada.id_jornada.desc()).limit(limite).all()

    @staticmethod
    def remover_se_vazia(id_jornada):
        from models.model_desafio import Desafio
        jornada = JornadaRepository.buscar(id_jornada)
        if jornada and jornada.concluida_em is None and not Desafio.query.filter_by(id_jornada=id_jornada).first():
            db.session.delete(jornada)

    @staticmethod
    def remover_do_aluno(id_aluno):
        Jornada.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)


class RevisaoRepository:

    @staticmethod
    def buscar(id_aluno, id_questao):
        return db.session.get(RevisaoItem, (id_aluno, id_questao))

    @staticmethod
    def adicionar(item):
        db.session.add(item)

    @staticmethod
    def vencidos(id_aluno, ate, excluir_questoes=(), limite=10):
        consulta = RevisaoItem.query.filter(RevisaoItem.id_aluno == id_aluno,
                                            RevisaoItem.proxima_em.isnot(None), RevisaoItem.proxima_em <= ate)
        if excluir_questoes:
            consulta = consulta.filter(~RevisaoItem.id_questao.in_(list(excluir_questoes)))
        return consulta.order_by(RevisaoItem.proxima_em.asc(), RevisaoItem.criado_em.asc()).limit(limite).all()

    @staticmethod
    def contar_vencidos(id_aluno, ate, excluir_questoes=()):
        consulta = RevisaoItem.query.filter(RevisaoItem.id_aluno == id_aluno,
                                            RevisaoItem.proxima_em.isnot(None), RevisaoItem.proxima_em <= ate)
        if excluir_questoes:
            consulta = consulta.filter(~RevisaoItem.id_questao.in_(list(excluir_questoes)))
        return consulta.count()

    @staticmethod
    def por_caixa(id_aluno):
        linhas = (db.session.query(RevisaoItem.caixa, func.count())
                  .filter(RevisaoItem.id_aluno == id_aluno, RevisaoItem.proxima_em.isnot(None))
                  .group_by(RevisaoItem.caixa).all())
        return {int(caixa): int(total) for caixa, total in linhas}

    @staticmethod
    def remover_do_aluno(id_aluno):
        RevisaoItem.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)

    @staticmethod
    def remover_da_questao(id_questao):
        RevisaoItem.query.filter_by(id_questao=id_questao).delete(synchronize_session=False)


class ConquistaRepository:

    @staticmethod
    def do_aluno(id_aluno):
        return ConquistaAluno.query.filter_by(id_aluno=id_aluno).all()

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def remover_do_aluno(id_aluno):
        ConquistaAluno.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)


class DenunciaRepository:

    @staticmethod
    def buscar(id_denuncia):
        return db.session.get(DenunciaQuestao, id_denuncia) if id_denuncia else None

    @staticmethod
    def do_aluno_na_questao(id_aluno, id_questao):
        return DenunciaQuestao.query.filter_by(id_aluno=id_aluno, id_questao=id_questao).first()

    @staticmethod
    def contar_do_aluno_desde(id_aluno, momento):
        return DenunciaQuestao.query.filter(DenunciaQuestao.id_aluno == id_aluno,
                                            DenunciaQuestao.criada_em >= momento).count()

    @staticmethod
    def questoes_abertas_do_aluno(id_aluno):
        return {linha[0] for linha in db.session.query(DenunciaQuestao.id_questao)
                .filter(DenunciaQuestao.id_aluno == id_aluno, DenunciaQuestao.status == "aberta").all()}

    @staticmethod
    def questoes_abertas():
        return {linha[0] for linha in db.session.query(DenunciaQuestao.id_questao)
                .filter(DenunciaQuestao.status == "aberta").distinct().all()}

    @staticmethod
    def listar(status=None, limite=200):
        consulta = DenunciaQuestao.query
        if status:
            consulta = consulta.filter_by(status=status)
        return consulta.order_by(DenunciaQuestao.criada_em.desc()).limit(limite).all()

    @staticmethod
    def da_questao(id_questao):
        return DenunciaQuestao.query.filter_by(id_questao=id_questao).all()

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def remover_do_aluno(id_aluno):
        DenunciaQuestao.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)

    @staticmethod
    def remover_da_questao(id_questao):
        DenunciaQuestao.query.filter_by(id_questao=id_questao).delete(synchronize_session=False)


class RecuperacaoRepository:

    @staticmethod
    def por_hash(token_hash):
        return RecuperacaoSenha.query.filter_by(token_hash=token_hash).first()

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def invalidar_do_aluno(id_aluno, agora):
        (RecuperacaoSenha.query.filter(RecuperacaoSenha.id_aluno == id_aluno, RecuperacaoSenha.usado_em.is_(None))
         .update({RecuperacaoSenha.usado_em: agora}, synchronize_session=False))

    @staticmethod
    def remover_do_aluno(id_aluno):
        RecuperacaoSenha.query.filter_by(id_aluno=id_aluno).delete(synchronize_session=False)


class ExplicacaoExtraRepository:

    @staticmethod
    def buscar(id_questao):
        return db.session.get(ExplicacaoExtra, id_questao)

    @staticmethod
    def adicionar(registro):
        db.session.add(registro)

    @staticmethod
    def remover_da_questao(id_questao):
        ExplicacaoExtra.query.filter_by(id_questao=id_questao).delete(synchronize_session=False)


class MarcoRepository:

    @staticmethod
    def aplicado(nome):
        return db.session.get(MarcoManutencao, nome) is not None

    @staticmethod
    def marcar(nome):
        if not MarcoRepository.aplicado(nome):
            db.session.add(MarcoManutencao(nome=nome))


def semana_de(dia):
    inicio = dia - timedelta(days=dia.weekday())
    return inicio, inicio + timedelta(days=6)
