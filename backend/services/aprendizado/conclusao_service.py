from sqlalchemy.exc import IntegrityError

from models.model_aluno_desafio import AlunoDesafio
from repositories.aluno_desafio_repository import AlunoDesafioRepository
from repositories.desafio_questao_repository import DesafioQuestaoRepository
from repositories.desafio_repository import DesafioRepository
from repositories.resposta_repository import RespostaRepository
from repositories.transacao import Transacao
from datetime import datetime, timezone

from repositories.evolucao_repository import JornadaRepository
from repositories.metricas_repository import MetricasRepository
from services.aprendizado.conquistas import avaliar_conquistas
from services.aprendizado.desafio_service import desafio_do_aluno
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.evolucao import registrar_atividade, registrar_pontos
from services.aprendizado.progresso_service import ProgressoService
from services.aprendizado.regras import (
    BONUS_CONCLUSAO_FASE, BONUS_CONCLUSAO_JORNADA, BONUS_PERFEITO, MINIMO_ACERTOS_FASE,
    atualizar_sequencia_diaria, eh_revisao, fase_aprovada, fases_da_jornada, hoje,
    nivel_de_desempenho, percentual_de_acertos,
)


class ConclusaoService:

    def concluir(self, aluno, id_desafio):
        try:
            return self._concluir(aluno, id_desafio)
        except IntegrityError:
            # Dois pedidos de conclusão chegaram juntos e o outro gravou primeiro. Este é
            # desfeito (sem pagar bônus de novo) e responde com o resultado já gravado.
            Transacao.desfazer()
            return self._concluir(aluno, id_desafio)

    def _concluir(self, aluno, id_desafio):
        desafio = desafio_do_aluno(aluno, id_desafio)
        total_questoes = DesafioQuestaoRepository.contar(id_desafio)
        respostas = RespostaRepository.listar(aluno.id_aluno, id_desafio)
        if len(respostas) < total_questoes:
            raise ErroDeNegocio("Responda todas as questões antes de concluir.")
        corretas = sum(1 for resposta in respostas if resposta.correta)
        pontos_base = sum(resposta.pontos_ganhos for resposta in respostas)
        revisao = eh_revisao(desafio)
        # A revisão não vale pontos nem libera fase, então não tem nota mínima.
        aprovada = revisao or fase_aprovada(corretas, total_questoes)
        resultado = {
            "questoes_corretas": corretas,
            "quantidade_questoes": total_questoes,
            "percentual_acertos": percentual_de_acertos(corretas, total_questoes),
            "minimo_para_avancar": MINIMO_ACERTOS_FASE,
            "desempenho": "revisao" if revisao else nivel_de_desempenho(corretas, total_questoes),
            "aprovado": aprovada,
            "bonus_perfeito": 0,
            "bonus_conclusao": 0,
            "bonus_jornada": 0,
            "jornada_concluida": False,
            "aproveitamento": None,
        }
        registro = AlunoDesafioRepository.buscar(aluno.id_aluno, id_desafio)
        if registro and registro.concluido:
            # Fase já concluída: repetir o pedido não paga os bônus de novo.
            return self._responder(aluno, resultado, concluido=True, ja_concluido=True, pontos_ganhos=pontos_base,
                                   _desafio=desafio)
        if not registro:
            registro = AlunoDesafio(id_aluno=aluno.id_aluno, id_desafio=id_desafio)
            AlunoDesafioRepository.adicionar(registro)
        registro.data_realizacao = hoje()

        if not aprovada:
            # Abaixo da nota mínima: a tentativa fica no histórico, sem bônus,
            # e a próxima fase continua bloqueada.
            registro.pontuacao_obtida = pontos_base
            registro.concluido = False
            Transacao.confirmar()
            return self._responder(aluno, resultado, concluido=False, reprovado=True, pontos_ganhos=pontos_base,
                                   _desafio=desafio, _novo=True)

        bonus = 0
        jornada_terminou_agora = False
        if not revisao:
            resultado["bonus_conclusao"] = BONUS_CONCLUSAO_FASE
            if corretas == total_questoes:
                resultado["bonus_perfeito"] = BONUS_PERFEITO
            if (desafio.nivel_mapa or 1) == fases_da_jornada(desafio.quantidade_questoes):
                cadeia = self._cadeia_da_jornada(aluno, desafio)
                if len(cadeia) == (desafio.nivel_mapa or 1):
                    # Última fase, com todas as anteriores aprovadas: a jornada terminou.
                    todas = [r for d in cadeia for r in RespostaRepository.listar(aluno.id_aluno, d.id_desafio)]
                    resultado["jornada_concluida"] = True
                    resultado["aproveitamento"] = percentual_de_acertos(sum(1 for r in todas if r.correta), len(todas))
                    resultado["bonus_jornada"] = BONUS_CONCLUSAO_JORNADA
            bonus = resultado["bonus_conclusao"] + resultado["bonus_perfeito"] + resultado["bonus_jornada"]
            for tipo, chave in (("bonus_fase", "bonus_conclusao"), ("bonus_perfeito", "bonus_perfeito"),
                                ("bonus_jornada", "bonus_jornada")):
                if resultado[chave]:
                    registrar_pontos(aluno.id_aluno, tipo, resultado[chave], id_desafio=id_desafio)
            if resultado["jornada_concluida"] and desafio.id_jornada:
                jornada = JornadaRepository.buscar(desafio.id_jornada)
                if jornada and jornada.concluida_em is None:
                    jornada.concluida_em = datetime.now(timezone.utc).replace(tzinfo=None)
                    jornada_terminou_agora = True
        aluno.pontos = (aluno.pontos or 0) + bonus
        registro.pontuacao_obtida = pontos_base + bonus
        registro.concluido = True
        atualizar_sequencia_diaria(aluno)
        registrar_atividade(aluno.id_aluno)
        Transacao.confirmar()
        return self._responder(aluno, resultado, concluido=True, pontos_ganhos=pontos_base + bonus,
                               jornada_registrada=jornada_terminou_agora, _desafio=desafio, _novo=True)

    @staticmethod
    def _responder(aluno, resultado, _desafio=None, _novo=False, **campos):
        dados = {**resultado, **campos, "pontos_totais": aluno.pontos or 0,
                 "progresso": ProgressoService().progresso(aluno)}
        if _desafio is not None:
            dados.update(detalhes_da_conclusao(aluno, _desafio, resultado))
            if _novo and not eh_revisao(_desafio):
                dados["sugestao"] = sugestao_de_dificuldade(aluno, _desafio, resultado)
                dados["conquistas_novas"] = avaliar_conquistas(aluno, eventos={"conclusao", "sequencia"})
        dados.setdefault("sugestao", None)
        dados.setdefault("conquistas_novas", [])
        return dados

    @staticmethod
    def _cadeia_da_jornada(aluno, desafio):
        """Fases da jornada que termina em `desafio`, da fase 1 até a atual."""
        cadeia = [desafio]
        esperado = (desafio.nivel_mapa or 1) - 1
        for anterior in DesafioRepository.anteriores_no_tema(aluno.id_aluno, desafio.id_tema, desafio.id_desafio):
            if esperado < 1:
                break
            if eh_revisao(anterior) or (anterior.nivel_mapa or 1) != esperado:
                continue
            if AlunoDesafioRepository.concluido(aluno.id_aluno, anterior.id_desafio):
                cadeia.append(anterior)
                esperado -= 1
        return list(reversed(cadeia))


def detalhes_da_conclusao(aluno, desafio, resultado):
    """Campos novos da tela de conclusão: pontos por origem e tempo gasto."""
    respostas = RespostaRepository.listar(aluno.id_aluno, desafio.id_desafio)
    segundos = [r.segundos_gastos or 0 for r in respostas]
    return {
        "detalhe_pontos": {
            "acertos": sum(r.pontos_ganhos for r in respostas if r.pontos_ganhos > 0),
            "erros": sum(r.pontos_ganhos for r in respostas if r.pontos_ganhos < 0),
            "bonus_fase": resultado["bonus_conclusao"],
            "bonus_perfeito": resultado["bonus_perfeito"],
            "bonus_jornada": resultado["bonus_jornada"],
        },
        "tempo_total_segundos": sum(segundos),
        "tempo_medio_segundos": round(sum(segundos) / len(segundos)) if segundos else 0,
        "questoes_erradas": [r.id_questao for r in respostas if not r.correta],
    }


def sugestao_de_dificuldade(aluno, desafio, resultado):
    """Sugestão para a PRÓXIMA jornada. Nunca muda a escada da jornada atual."""
    percentual = resultado["percentual_acertos"]
    segundos = MetricasRepository.segundos_do_desafio(aluno.id_aluno, desafio.id_desafio)
    mediana = MetricasRepository.mediana_de_segundos(aluno.id_aluno)
    media = sum(segundos) / len(segundos) if segundos else 0
    if (percentual >= 90 and desafio.dificuldade != "Difícil" and mediana
            and len(segundos) >= 3 and media < 0.6 * mediana):
        return {"tipo": "subir", "dificuldade": "dificil",
                "texto": "Que tal subir para Difícil na próxima jornada?"}
    recentes = MetricasRepository.percentuais_recentes_no_tema(aluno.id_aluno, desafio.id_tema, 2)
    if len(recentes) == 2 and all(p < MINIMO_ACERTOS_FASE for p in recentes):
        return {"tipo": "descer", "dificuldade": "facil",
                "texto": "Tente o modo Fácil ou foque em um subtema."}
    return None
