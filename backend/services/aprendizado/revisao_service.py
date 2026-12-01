"""Revisão inteligente: as questões erradas voltam em caixas de Leitner (1, 3, 7, 14 e 30 dias)."""
import json
from datetime import datetime, timedelta, timezone

from models.model_evolucao import RevisaoItem
from repositories.evolucao_repository import DenunciaRepository, RevisaoRepository
from repositories.questao_repository import QuestaoRepository
from repositories.tema_repository import TemaRepository
from repositories.transacao import Transacao
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.evolucao import registrar_atividade, registrar_pontos
from services.aprendizado.regras import (
    INTERVALOS_REVISAO, PONTOS_REVISAO_INTELIGENTE, atualizar_sequencia_diaria, hoje,
)

ITENS_POR_SESSAO = 10
EXPLICACAO_PADRAO = "Revise o enunciado e compare as alternativas."


def _agora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def registrar_erro(id_aluno, id_questao, dia=None):
    """Erro em fase normal: a questão entra (ou volta) na caixa 1, para amanhã."""
    dia = dia or hoje()
    item = RevisaoRepository.buscar(id_aluno, id_questao)
    if item is None:
        item = RevisaoItem(id_aluno=id_aluno, id_questao=id_questao, caixa=1, acertos=0, erros=0)
        RevisaoRepository.adicionar(item)
    item.caixa = 1
    item.proxima_em = dia + timedelta(days=INTERVALOS_REVISAO[1])
    item.erros = (item.erros or 0) + 1
    item.atualizado_em = _agora()
    return item


def proxima_caixa(caixa, correta, dia):
    """(nova caixa, próxima data). Acerto sobe uma caixa; acerto na 5 aposenta (data None); erro volta à 1."""
    if not correta:
        return 1, dia + timedelta(days=INTERVALOS_REVISAO[1])
    if caixa >= 5:
        return 5, None
    nova = caixa + 1
    return nova, dia + timedelta(days=INTERVALOS_REVISAO[nova])


def _alternativas(questao):
    try:
        return json.loads(questao.alternativas_json) if questao.alternativas_json else {}
    except json.JSONDecodeError:
        return {}


class RevisaoService:

    def resumo(self, aluno):
        excluir = DenunciaRepository.questoes_abertas_do_aluno(aluno.id_aluno)
        return {
            "vencidas": RevisaoRepository.contar_vencidos(aluno.id_aluno, hoje(), excluir),
            "por_caixa": {str(c): RevisaoRepository.por_caixa(aluno.id_aluno).get(c, 0) for c in range(1, 6)},
        }

    def de_hoje(self, aluno):
        excluir = DenunciaRepository.questoes_abertas_do_aluno(aluno.id_aluno)
        itens = RevisaoRepository.vencidos(aluno.id_aluno, hoje(), excluir, ITENS_POR_SESSAO)
        questoes = []
        for item in itens:
            questao = QuestaoRepository.buscar_por_id(item.id_questao)
            if not questao:
                continue
            tema = TemaRepository.buscar_por_id(questao.id_tema)
            # O gabarito só sai depois da resposta.
            questoes.append({
                "id_questao": questao.id_questao, "enunciado": questao.enunciado,
                "alternativas": _alternativas(questao), "caixa": item.caixa,
                "tema": tema.nome if tema else "", "materia": tema.materia if tema else "",
            })
        return {"questoes": questoes, **self.resumo(aluno)}

    def responder(self, aluno, dados):
        try:
            id_questao = int(dados.get("id_questao", 0))
            segundos = max(0, min(int(dados.get("segundos", dados.get("segundos_gastos", 0)) or 0), 3600))
        except (TypeError, ValueError):
            raise ErroDeNegocio("Resposta ou tempo inválido.")
        alternativa = str(dados.get("alternativa", "")).strip().upper()
        if alternativa not in {"A", "B", "C", "D"}:
            raise ErroDeNegocio("Selecione uma alternativa válida.")
        item = RevisaoRepository.buscar(aluno.id_aluno, id_questao)
        questao = QuestaoRepository.buscar_por_id(id_questao)
        if not item or not questao:
            raise ErroDeNegocio("Esta questão não está na sua revisão.", 404)
        dia = hoje()
        if item.proxima_em is None or item.proxima_em > dia:
            raise ErroDeNegocio("Esta questão ainda não está marcada para revisar hoje.", 409)
        correta = alternativa == str(questao.alternativa_correta or "").upper()
        caixa_anterior = item.caixa or 1
        item.caixa, item.proxima_em = proxima_caixa(caixa_anterior, correta, dia)
        if correta:
            item.acertos = (item.acertos or 0) + 1
        else:
            item.erros = (item.erros or 0) + 1
        item.atualizado_em = _agora()
        if PONTOS_REVISAO_INTELIGENTE and correta:
            aluno.pontos = (aluno.pontos or 0) + PONTOS_REVISAO_INTELIGENTE
            registrar_pontos(aluno.id_aluno, "revisao", PONTOS_REVISAO_INTELIGENTE, id_questao=id_questao)
        atualizar_sequencia_diaria(aluno)
        registrar_atividade(aluno.id_aluno, questoes=1)
        Transacao.confirmar()
        from services.aprendizado.conquistas import avaliar_conquistas
        novas = avaliar_conquistas(aluno, eventos={"revisao", "sequencia", "resposta"})
        return {
            "correta": correta,
            "alternativa_correta": questao.alternativa_correta,
            "explicacao": questao.explicacao or EXPLICACAO_PADRAO,
            "caixa_anterior": caixa_anterior,
            "caixa": item.caixa,
            "subiu": item.caixa > caixa_anterior or (correta and item.proxima_em is None),
            "aposentada": item.proxima_em is None,
            "proxima_em": item.proxima_em.isoformat() if item.proxima_em else None,
            "segundos_gastos": segundos,
            "pontos_totais": aluno.pontos or 0,
            "restantes": RevisaoRepository.contar_vencidos(
                aluno.id_aluno, dia, DenunciaRepository.questoes_abertas_do_aluno(aluno.id_aluno)),
            "conquistas_novas": novas,
        }
