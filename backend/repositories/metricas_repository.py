"""Consultas de leitura usadas pelas conquistas, pelos insights e pelo próximo passo."""
from sqlalchemy import case, func

from models.database import db
from models.model_aluno_desafio import AlunoDesafio
from models.model_aprendizado import RespostaDesafio
from models.model_desafio import PREFIXO_REVISAO, Desafio
from models.model_desafio_questao import DesafioQuestao
from models.model_evolucao import Jornada, RegistroPontos, RevisaoItem
from models.model_tema import Tema

NAO_REVISAO = ~Desafio.nome.startswith(PREFIXO_REVISAO)


class MetricasRepository:

    @staticmethod
    def respostas_normais(id_aluno):
        return (db.session.query(func.count(RespostaDesafio.id_resposta))
                .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                .filter(RespostaDesafio.id_aluno == id_aluno, NAO_REVISAO).scalar() or 0)

    @staticmethod
    def materias_estudadas(id_aluno):
        return (db.session.query(func.count(func.distinct(Tema.materia)))
                .select_from(RespostaDesafio)
                .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                .join(Tema, Tema.id_tema == Desafio.id_tema)
                .filter(RespostaDesafio.id_aluno == id_aluno).scalar() or 0)

    @staticmethod
    def tem_bonus(id_aluno, prefixo):
        return db.session.query(RegistroPontos.id).filter(
            RegistroPontos.id_aluno == id_aluno, RegistroPontos.tipo.like(f"{prefixo}%")).first() is not None

    @staticmethod
    def fases_perfeitas(id_aluno):
        """Fases normais concluídas com todas as questões certas (independe do livro de pontos)."""
        acertos = (db.session.query(RespostaDesafio.id_desafio.label("id"),
                                    func.sum(case((RespostaDesafio.correta.is_(True), 1), else_=0)).label("certas"),
                                    func.count().label("total"))
                   .filter(RespostaDesafio.id_aluno == id_aluno)
                   .group_by(RespostaDesafio.id_desafio).subquery())
        return (db.session.query(func.count())
                .select_from(AlunoDesafio)
                .join(Desafio, Desafio.id_desafio == AlunoDesafio.id_desafio)
                .join(acertos, acertos.c.id == AlunoDesafio.id_desafio)
                .filter(AlunoDesafio.id_aluno == id_aluno, AlunoDesafio.concluido.is_(True), NAO_REVISAO,
                        acertos.c.certas == acertos.c.total).scalar() or 0)

    @staticmethod
    def jornadas_concluidas(id_aluno):
        return Jornada.query.filter(Jornada.id_aluno == id_aluno, Jornada.concluida_em.isnot(None)).count()

    @staticmethod
    def jornada_mestre(id_aluno, minimo=80):
        """Existe jornada de 5 fases concluída com pelo menos `minimo`% de acertos nas fases aprovadas?"""
        jornadas = Jornada.query.filter(Jornada.id_aluno == id_aluno, Jornada.concluida_em.isnot(None),
                                        Jornada.fases_planejadas == 5).all()
        for jornada in jornadas:
            linha = (db.session.query(func.sum(case((RespostaDesafio.correta.is_(True), 1), else_=0)), func.count())
                     .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                     .join(AlunoDesafio, (AlunoDesafio.id_desafio == Desafio.id_desafio)
                           & (AlunoDesafio.id_aluno == RespostaDesafio.id_aluno))
                     .filter(RespostaDesafio.id_aluno == id_aluno, Desafio.id_jornada == jornada.id_jornada,
                             AlunoDesafio.concluido.is_(True), NAO_REVISAO).one())
            certas, total = int(linha[0] or 0), int(linha[1] or 0)
            if total and certas * 100 >= minimo * total:
                return True
        return False

    @staticmethod
    def volta_por_cima(id_aluno):
        reprovadas = (db.session.query(Desafio.id_tema, Desafio.nivel_mapa, func.min(Desafio.id_desafio))
                      .join(AlunoDesafio, AlunoDesafio.id_desafio == Desafio.id_desafio)
                      .filter(AlunoDesafio.id_aluno == id_aluno, AlunoDesafio.concluido.is_(False), NAO_REVISAO)
                      .group_by(Desafio.id_tema, Desafio.nivel_mapa).all())
        for id_tema, nivel, primeira in reprovadas:
            depois = (db.session.query(Desafio.id_desafio)
                      .join(AlunoDesafio, AlunoDesafio.id_desafio == Desafio.id_desafio)
                      .filter(AlunoDesafio.id_aluno == id_aluno, AlunoDesafio.concluido.is_(True), NAO_REVISAO,
                              Desafio.id_tema == id_tema, Desafio.nivel_mapa == nivel,
                              Desafio.id_desafio > primeira).first())
            if depois:
                return True
        return False

    @staticmethod
    def maior_sequencia_de_acertos(id_aluno, inicio=None):
        """Maior número de acertos seguidos em fases normais, contando dentro de cada dia (UTC)."""
        consulta = (db.session.query(RespostaDesafio.correta, RespostaDesafio.data_resposta)
                    .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                    .filter(RespostaDesafio.id_aluno == id_aluno, NAO_REVISAO))
        if inicio is not None:
            consulta = consulta.filter(RespostaDesafio.data_resposta >= inicio)
        maior = atual = 0
        dia_atual = None
        for correta, quando in consulta.order_by(RespostaDesafio.id_resposta.asc()).all():
            dia = quando.date() if quando else None
            if dia != dia_atual:
                atual, dia_atual = 0, dia
            atual = atual + 1 if correta else 0
            maior = max(maior, atual)
        return maior

    @staticmethod
    def revisao_pendente_hoje(id_aluno, dia):
        return RevisaoItem.query.filter(RevisaoItem.id_aluno == id_aluno, RevisaoItem.proxima_em.isnot(None),
                                        RevisaoItem.proxima_em <= dia).count()

    @staticmethod
    def revisadas_no_dia(id_aluno, inicio_utc):
        return RevisaoItem.query.filter(RevisaoItem.id_aluno == id_aluno,
                                        RevisaoItem.atualizado_em >= inicio_utc,
                                        (RevisaoItem.acertos + RevisaoItem.erros) > 0).count()

    # Insights

    @staticmethod
    def por_materia(id_aluno):
        return (db.session.query(Tema.materia, func.count(), func.sum(case((RespostaDesafio.correta.is_(True), 1), else_=0)),
                                 func.sum(RespostaDesafio.segundos_gastos), func.max(RespostaDesafio.data_resposta))
                .select_from(RespostaDesafio)
                .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                .join(Tema, Tema.id_tema == Desafio.id_tema)
                .filter(RespostaDesafio.id_aluno == id_aluno)
                .group_by(Tema.materia).all())

    @staticmethod
    def por_tema(id_aluno, limite=20):
        total = func.count().label("total")
        return (db.session.query(Tema.id_tema, Tema.nome, Tema.materia, total,
                                 func.sum(case((RespostaDesafio.correta.is_(True), 1), else_=0)))
                .select_from(RespostaDesafio)
                .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                .join(Tema, Tema.id_tema == Desafio.id_tema)
                .filter(RespostaDesafio.id_aluno == id_aluno)
                .group_by(Tema.id_tema, Tema.nome, Tema.materia)
                .order_by(total.desc()).limit(limite).all())

    @staticmethod
    def fases_do_tema(id_aluno, ids_temas):
        if not ids_temas:
            return []
        return (db.session.query(Desafio.id_tema, func.count(), func.max(Desafio.nivel_mapa))
                .join(AlunoDesafio, AlunoDesafio.id_desafio == Desafio.id_desafio)
                .filter(AlunoDesafio.id_aluno == id_aluno, AlunoDesafio.concluido.is_(True), NAO_REVISAO,
                        Desafio.id_tema.in_(ids_temas))
                .group_by(Desafio.id_tema).all())

    @staticmethod
    def jornadas_por_tema(id_aluno, ids_temas):
        if not ids_temas:
            return []
        return (db.session.query(Jornada.id_tema, func.count())
                .filter(Jornada.id_aluno == id_aluno, Jornada.concluida_em.isnot(None), Jornada.id_tema.in_(ids_temas))
                .group_by(Jornada.id_tema).all())

    @staticmethod
    def por_dificuldade(id_aluno):
        return (db.session.query(Desafio.dificuldade, func.count(),
                                 func.sum(case((RespostaDesafio.correta.is_(True), 1), else_=0)),
                                 func.sum(RespostaDesafio.segundos_gastos))
                .select_from(RespostaDesafio)
                .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                .filter(RespostaDesafio.id_aluno == id_aluno)
                .group_by(Desafio.dificuldade).all())

    @staticmethod
    def tempo_total(id_aluno):
        linha = (db.session.query(func.count(), func.sum(RespostaDesafio.segundos_gastos))
                 .filter(RespostaDesafio.id_aluno == id_aluno).one())
        return int(linha[0] or 0), int(linha[1] or 0)

    @staticmethod
    def segundos_do_desafio(id_aluno, id_desafio):
        return [int(s or 0) for (s,) in db.session.query(RespostaDesafio.segundos_gastos)
                .filter(RespostaDesafio.id_aluno == id_aluno, RespostaDesafio.id_desafio == id_desafio).all()]

    @staticmethod
    def mediana_de_segundos(id_aluno, limite=500):
        valores = sorted(int(s or 0) for (s,) in db.session.query(RespostaDesafio.segundos_gastos)
                         .filter(RespostaDesafio.id_aluno == id_aluno)
                         .order_by(RespostaDesafio.id_resposta.desc()).limit(limite).all())
        if not valores:
            return 0
        meio = len(valores) // 2
        return valores[meio] if len(valores) % 2 else (valores[meio - 1] + valores[meio]) / 2

    @staticmethod
    def percentuais_recentes_no_tema(id_aluno, id_tema, limite=2):
        """Percentual de acertos das últimas fases normais avaliadas do tema, da mais nova para a mais antiga."""
        desafios = (db.session.query(Desafio.id_desafio)
                    .join(AlunoDesafio, AlunoDesafio.id_desafio == Desafio.id_desafio)
                    .filter(AlunoDesafio.id_aluno == id_aluno, Desafio.id_tema == id_tema, NAO_REVISAO)
                    .order_by(Desafio.id_desafio.desc()).limit(limite).all())
        percentuais = []
        for (id_desafio,) in desafios:
            linha = (db.session.query(func.sum(case((RespostaDesafio.correta.is_(True), 1), else_=0)), func.count())
                     .filter(RespostaDesafio.id_aluno == id_aluno, RespostaDesafio.id_desafio == id_desafio).one())
            certas, total = int(linha[0] or 0), int(linha[1] or 0)
            percentuais.append(round(certas * 100 / total) if total else 0)
        return percentuais

    @staticmethod
    def contar_questoes(id_desafio):
        return DesafioQuestao.query.filter_by(id_desafio=id_desafio).count()

    @staticmethod
    def respostas_no_periodo(id_aluno, inicio, fim):
        """[(correta, matéria)] das respostas entre dois dias de Brasília (inclusive)."""
        from datetime import datetime, timedelta, timezone
        from services.aprendizado.regras import FUSO_BRASILIA
        de = datetime.combine(inicio, datetime.min.time(), tzinfo=FUSO_BRASILIA).astimezone(timezone.utc).replace(tzinfo=None)
        ate = datetime.combine(fim + timedelta(days=1), datetime.min.time(), tzinfo=FUSO_BRASILIA).astimezone(timezone.utc).replace(tzinfo=None)
        return (db.session.query(RespostaDesafio.correta, Tema.materia)
                .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
                .join(Tema, Tema.id_tema == Desafio.id_tema)
                .filter(RespostaDesafio.id_aluno == id_aluno, RespostaDesafio.data_resposta >= de,
                        RespostaDesafio.data_resposta < ate).all())
