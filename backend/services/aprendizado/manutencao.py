"""Preenchimentos únicos das tabelas novas a partir dos dados antigos.

Cada um só INSERE em tabela nova (ou preenche coluna nova vazia) e pula o que já existe,
então rodar duas vezes dá o mesmo resultado. Rodam na subida do app, uma vez por banco
(marcados em marco_manutencao)."""
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError

from models.database import db
from models.model_aluno import Aluno
from models.model_aluno_desafio import AlunoDesafio
from models.model_aprendizado import RespostaDesafio
from models.model_desafio import PREFIXO_REVISAO, Desafio
from models.model_evolucao import AtividadeDiaria, Jornada, RegistroPontos, RevisaoItem
from repositories.evolucao_repository import MarcoRepository, RegistroPontosRepository
from services.aprendizado.regras import (
    BONUS_CONCLUSAO_FASE, BONUS_CONCLUSAO_JORNADA, BONUS_PERFEITO, ESCADA_DIFICULDADE, FUSO_BRASILIA,
    fases_da_jornada, hoje,
)

LIMITE_REVISAO_POR_ALUNO = 200


def dia_em_brasilia(momento):
    if momento is None:
        return None
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(FUSO_BRASILIA).date()


def _respostas_normais():
    return (db.session.query(RespostaDesafio, Desafio)
            .join(Desafio, Desafio.id_desafio == RespostaDesafio.id_desafio)
            .order_by(RespostaDesafio.id_resposta.asc()).all())


def preencher_atividade_diaria():
    contagem = defaultdict(int)
    for resposta in RespostaDesafio.query.all():
        dia = dia_em_brasilia(resposta.data_resposta)
        if dia:
            contagem[(resposta.id_aluno, dia)] += 1
    for registro in AlunoDesafio.query.all():
        if registro.data_realizacao:
            contagem.setdefault((registro.id_aluno, registro.data_realizacao), 0)
    existentes = {(a, d) for a, d in db.session.query(AtividadeDiaria.id_aluno, AtividadeDiaria.dia).all()}
    novos = 0
    for (id_aluno, dia), total in contagem.items():
        if (id_aluno, dia) in existentes:
            continue
        db.session.add(AtividadeDiaria(id_aluno=id_aluno, dia=dia, questoes_respondidas=total, minutos=0))
        novos += 1
    return novos


def preencher_registro_pontos():
    novos = 0
    ja_registradas = {(a, d, q) for a, d, q in db.session.query(
        RegistroPontos.id_aluno, RegistroPontos.id_desafio, RegistroPontos.id_questao)
        .filter(RegistroPontos.tipo.in_(("acerto", "erro"))).all()}
    soma_base = defaultdict(int)
    acertos = defaultdict(int)
    total_respostas = defaultdict(int)
    for resposta, desafio in _respostas_normais():
        chave = (resposta.id_aluno, resposta.id_desafio)
        soma_base[chave] += resposta.pontos_ganhos or 0
        total_respostas[chave] += 1
        acertos[chave] += 1 if resposta.correta else 0
        if (desafio.nome or "").startswith(PREFIXO_REVISAO):
            continue
        if (resposta.id_aluno, resposta.id_desafio, resposta.id_questao) in ja_registradas:
            continue
        db.session.add(RegistroPontos(
            id_aluno=resposta.id_aluno, quando=resposta.data_resposta, dia=dia_em_brasilia(resposta.data_resposta),
            tipo="acerto" if resposta.correta else "erro", pontos=resposta.pontos_ganhos or 0,
            id_desafio=resposta.id_desafio, id_questao=resposta.id_questao))
        novos += 1
    com_bonus = {(a, d) for a, d in db.session.query(RegistroPontos.id_aluno, RegistroPontos.id_desafio)
                 .filter(RegistroPontos.tipo.like("bonus%")).all()}
    concluidos = (db.session.query(AlunoDesafio, Desafio)
                  .join(Desafio, Desafio.id_desafio == AlunoDesafio.id_desafio)
                  .filter(AlunoDesafio.concluido.is_(True)).all())
    for registro, desafio in concluidos:
        if (desafio.nome or "").startswith(PREFIXO_REVISAO):
            continue
        chave = (registro.id_aluno, registro.id_desafio)
        if chave in com_bonus:
            continue
        bonus = (registro.pontuacao_obtida or 0) - soma_base[chave]
        if bonus <= 0:
            continue
        partes = [("bonus_fase", BONUS_CONCLUSAO_FASE)]
        if total_respostas[chave] and acertos[chave] == total_respostas[chave]:
            partes.append(("bonus_perfeito", BONUS_PERFEITO))
        if (desafio.nivel_mapa or 1) == fases_da_jornada(desafio.quantidade_questoes):
            partes.append(("bonus_jornada", BONUS_CONCLUSAO_JORNADA))
        if sum(valor for _, valor in partes) != bonus:
            partes = [("bonus_fase", bonus)]
        dia = registro.data_realizacao or hoje()
        for tipo, valor in partes:
            db.session.add(RegistroPontos(id_aluno=registro.id_aluno, dia=dia, tipo=f"{tipo}_estimado",
                                          pontos=valor, id_desafio=registro.id_desafio))
            novos += 1
    return novos


def _dificuldade_base(dificuldade, fase):
    try:
        indice = ESCADA_DIFICULDADE.index(dificuldade)
    except ValueError:
        return "Normal"
    return ESCADA_DIFICULDADE[max(0, indice - (max(1, fase) - 1))]


def preencher_jornadas():
    """Agrupa as fases antigas (sem jornada) em jornadas, por aluno, tema e quantidade, em ordem."""
    desafios = (Desafio.query.filter(Desafio.id_aluno.isnot(None), Desafio.id_tema.isnot(None),
                                     Desafio.id_jornada.is_(None), ~Desafio.nome.startswith(PREFIXO_REVISAO))
                .order_by(Desafio.id_desafio.asc()).all())
    concluidos = {(a, d) for a, d in db.session.query(AlunoDesafio.id_aluno, AlunoDesafio.id_desafio)
                  .filter(AlunoDesafio.concluido.is_(True)).all()}
    abertas = {}
    novas = 0
    for desafio in desafios:
        chave = (desafio.id_aluno, desafio.id_tema, desafio.quantidade_questoes or 5)
        fase = desafio.nivel_mapa or 1
        atual = abertas.get(chave)
        if atual is None or fase == 1 or fase > atual["ultima_fase"] + 1:
            jornada = Jornada(
                id_aluno=desafio.id_aluno, id_tema=desafio.id_tema, quantidade_questoes=chave[2],
                dificuldade_base=_dificuldade_base(desafio.dificuldade, fase),
                fases_planejadas=fases_da_jornada(chave[2]), inferida=True)
            if desafio.data_criacao:
                jornada.criada_em = datetime.combine(desafio.data_criacao, datetime.min.time())
            db.session.add(jornada)
            db.session.flush()
            atual = {"jornada": jornada, "ultima_fase": 0}
            abertas[chave] = atual
            novas += 1
        desafio.id_jornada = atual["jornada"].id_jornada
        atual["ultima_fase"] = max(atual["ultima_fase"], fase)
        jornada = atual["jornada"]
        if (fase == jornada.fases_planejadas and (desafio.id_aluno, desafio.id_desafio) in concluidos
                and jornada.concluida_em is None):
            jornada.concluida_em = datetime.combine(desafio.data_criacao or hoje(), datetime.min.time())
    return novas


def preencher_revisao():
    novos = 0
    existentes = {(a, q) for a, q in db.session.query(RevisaoItem.id_aluno, RevisaoItem.id_questao).all()}
    por_aluno = defaultdict(list)
    for resposta, desafio in _respostas_normais():
        if resposta.correta or (desafio.nome or "").startswith(PREFIXO_REVISAO):
            continue
        por_aluno[resposta.id_aluno].append(resposta)
    for id_aluno, erradas in por_aluno.items():
        vistas = set()
        for resposta in reversed(erradas):
            if len(vistas) >= LIMITE_REVISAO_POR_ALUNO:
                break
            if resposta.id_questao in vistas:
                continue
            vistas.add(resposta.id_questao)
            if (id_aluno, resposta.id_questao) in existentes:
                continue
            db.session.add(RevisaoItem(id_aluno=id_aluno, id_questao=resposta.id_questao, caixa=1,
                                       proxima_em=hoje(), erros=1))
            novos += 1
    return novos


PREENCHIMENTOS = (
    ("atividade_diaria_v1", preencher_atividade_diaria),
    ("registro_pontos_v1", preencher_registro_pontos),
    ("jornadas_v1", preencher_jornadas),
    ("revisao_inteligente_v1", preencher_revisao),
)


def aplicar_preenchimentos(forcar=False):
    """Roda os preenchimentos que ainda não rodaram neste banco. Devolve {nome: linhas novas}."""
    resultado = {}
    for nome, funcao in PREENCHIMENTOS:
        if not forcar and MarcoRepository.aplicado(nome):
            continue
        try:
            resultado[nome] = funcao()
            MarcoRepository.marcar(nome)
            db.session.commit()
        except SQLAlchemyError as erro:
            db.session.rollback()
            print(f"AVISO: o preenchimento {nome} não pôde ser aplicado: {erro}")
    return resultado


def conferir_registro_pontos():
    """Alunos cujo total do livro de pontos difere de Aluno.pontos. Só informa: nunca corrige."""
    diferencas = []
    for aluno in Aluno.query.all():
        soma = RegistroPontosRepository.soma_do_aluno(aluno.id_aluno)
        if soma != (aluno.pontos or 0):
            diferencas.append({"id_aluno": aluno.id_aluno, "pontos": aluno.pontos or 0, "registro": soma,
                               "diferenca": (aluno.pontos or 0) - soma})
    return diferencas
