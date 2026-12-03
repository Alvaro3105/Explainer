"""Próximo passo sugerido, resumo da semana anterior, patente e o pacote do painel inicial."""
from datetime import timedelta

from repositories.evolucao_repository import (
    AtividadeRepository, ConquistaRepository, RegistroPontosRepository,
)
from repositories.metricas_repository import MetricasRepository
from services.aprendizado.desafio_service import DesafioService
from services.aprendizado.evolucao import campos_de_sequencia
from services.aprendizado.insights_service import InsightsService
from services.aprendizado.jornada_service import JornadaService
from services.aprendizado.preferencias_service import PreferenciasService
from services.aprendizado.progresso_service import ProgressoService
from services.aprendizado.regras import (
    MINIMO_ACERTOS_FASE, hoje, inicio_da_semana, patente_do_xp, percentual_de_acertos,
)
from services.aprendizado.revisao_service import RevisaoService


def dados_de_patente(aluno):
    return patente_do_xp(RegistroPontosRepository.xp_acumulado(aluno.id_aluno))


def meta_de_hoje(aluno, preferencias=None):
    preferencias = preferencias or PreferenciasService().ler(aluno)
    registro = AtividadeRepository.buscar(aluno.id_aluno, hoje())
    feitas = registro.questoes_respondidas if registro else 0
    meta = preferencias.get("meta_diaria_questoes", 0)
    return {"meta": meta, "feitas": feitas, "alcancada": bool(meta) and feitas >= meta}


def extras_da_conta(aluno):
    """Campos novos que acompanham o aluno em /me e no login."""
    return {**campos_de_sequencia(aluno), **dados_de_patente(aluno)}


class PainelService:

    def proximo_passo(self, aluno, revisao=None, jornadas=None):
        """O painel já calculou a revisão e as jornadas ativas: aproveita em vez de buscar de novo."""
        revisao = revisao if revisao is not None else RevisaoService().resumo(aluno)
        if revisao["vencidas"]:
            n = revisao["vencidas"]
            return {"tipo": "revisao", "titulo": "Revisão de hoje",
                    "motivo": f"Você tem {n} {'questão' if n == 1 else 'questões'} para fixar hoje.",
                    "acao": "Revisar agora", "quantidade": n}
        ativo = DesafioService().desafio_ativo(aluno)
        if ativo.get("ativo"):
            tema = (ativo.get("tema") or {}).get("nome") or ativo["desafio"]["nome"]
            return {"tipo": "continuar_desafio", "titulo": "Continue seu desafio",
                    "motivo": f"Você parou no meio da fase {ativo['desafio'].get('nivel_mapa') or 1} de {tema}.",
                    "acao": "Continuar desafio", "id_desafio": ativo["desafio"]["id_desafio"]}
        if jornadas is None:
            jornadas = JornadaService().listar(aluno, "ativas", 5)["jornadas"]
        for jornada in jornadas[:5]:
            if jornada["proxima_fase"] and jornada["fases_concluidas"]:
                return {"tipo": "proxima_fase", "titulo": "Siga na sua jornada",
                        "motivo": f"Faltam {jornada['fases_planejadas'] - jornada['fases_concluidas']} fases em "
                                  f"{jornada['tema']}.",
                        "acao": f"Ir para a fase {jornada['proxima_fase']}", "jornada": jornada}
        temas = MetricasRepository.por_tema(aluno.id_aluno, 50)
        fracos = [(id_tema, nome, materia, int(total), int(certas or 0)) for id_tema, nome, materia, total, certas in temas
                  if int(total) >= 10 and percentual_de_acertos(int(certas or 0), int(total)) < MINIMO_ACERTOS_FASE]
        if fracos:
            id_tema, nome, materia, total, certas = min(fracos, key=lambda t: t[4] / t[3])
            return {"tipo": "tema_fraco", "titulo": "Reforce um tema",
                    "motivo": f"Você errou {total - certas} de {total} em {nome}.",
                    "acao": "Treinar este tema", "id_tema": id_tema, "tema": nome, "materia": materia}
        materias = MetricasRepository.por_materia(aluno.id_aluno)
        if materias:
            materia = max(materias, key=lambda m: m[1])[0]
            return {"tipo": "novo_tema", "titulo": "Explore um tema novo",
                    "motivo": f"Que tal um tema diferente em {materia}, a matéria que você mais estuda?",
                    "acao": "Escolher tema", "materia": materia}
        return {"tipo": "primeiro_desafio", "titulo": "Comece sua primeira jornada",
                "motivo": "Escolha uma matéria e um tema para gerar seu primeiro desafio.", "acao": "Montar jornada"}

    def resumo_semanal(self, aluno, semana="anterior"):
        inicio = inicio_da_semana() - (timedelta(weeks=1) if semana == "anterior" else timedelta())
        fim = inicio + timedelta(days=6)
        atividade = AtividadeRepository.periodo(aluno.id_aluno, inicio, fim)
        questoes = sum(r.questoes_respondidas or 0 for r in atividade)
        respostas = MetricasRepository.respostas_no_periodo(aluno.id_aluno, inicio, fim)
        certas = sum(1 for correta, _ in respostas if correta)
        por_materia = {}
        for correta, materia in respostas:
            total, acertos = por_materia.get(materia, (0, 0))
            por_materia[materia] = (total + 1, acertos + (1 if correta else 0))
        melhor = None
        candidatas = [(m, t, a) for m, (t, a) in por_materia.items() if t >= 3]
        if candidatas:
            m, t, a = max(candidatas, key=lambda c: (c[2] / c[1], c[1]))
            melhor = {"materia": m, "precisao": percentual_de_acertos(a, t), "respondidas": t}
        conquistas = [c.id_conquista for c in ConquistaRepository.do_aluno(aluno.id_aluno)
                      if c.desbloqueada_em and not c.retroativa
                      and inicio <= c.desbloqueada_em.date() <= fim + timedelta(days=1)]
        return {
            "semana": semana, "inicio": inicio.isoformat(), "fim": fim.isoformat(),
            "questoes": questoes, "dias_ativos": len(atividade),
            "precisao": percentual_de_acertos(certas, len(respostas)),
            "xp": RegistroPontosRepository.soma_no_periodo(aluno.id_aluno, inicio, fim),
            "melhor_materia": melhor, "conquistas": conquistas,
            "sequencia": campos_de_sequencia(aluno)["sequencia_efetiva"],
            "tem_dados": bool(atividade or respostas),
        }

    def painel(self, aluno):
        preferencias = PreferenciasService().ler(aluno)
        revisao = RevisaoService().resumo(aluno)
        jornadas = JornadaService().listar(aluno, "ativas", 6)["jornadas"]
        return {
            "aluno": aluno.to_dict(),
            "progresso": ProgressoService().progresso(aluno),
            **extras_da_conta(aluno),
            "proximo_passo": self.proximo_passo(aluno, revisao, jornadas),
            "revisao": revisao,
            "jornadas_ativas": jornadas,
            "preferencias": preferencias,
            "meta_diaria": meta_de_hoje(aluno, preferencias),
        }

    def insights(self, aluno):
        return InsightsService().gerar(aluno)
