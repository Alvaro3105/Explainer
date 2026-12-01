"""Números do "Meu progresso": domínio por matéria e tema, dificuldade, atividade e evolução do XP.
Tudo sai de dados que o app já grava (respostas, conclusões, atividade por dia e livro de pontos)."""
from datetime import timedelta, timezone

from repositories.evolucao_repository import AtividadeRepository, RegistroPontosRepository, RevisaoRepository
from repositories.metricas_repository import MetricasRepository
from services.aprendizado.manutencao import dia_em_brasilia
from services.aprendizado.regras import ESCADA_DIFICULDADE, hoje, percentual_de_acertos


def _iso(momento):
    return momento.replace(tzinfo=timezone.utc).isoformat() if momento else None


class InsightsService:

    def gerar(self, aluno):
        dia = hoje()
        por_materia = [{
            "materia": materia, "respondidas": int(total), "corretas": int(certas or 0),
            "precisao": percentual_de_acertos(int(certas or 0), int(total)),
            "minutos": round(int(segundos or 0) / 60), "ultimo_estudo": _iso(ultimo),
            "ultimo_dia": dia_em_brasilia(ultimo).isoformat() if ultimo else None,
        } for materia, total, certas, segundos, ultimo in MetricasRepository.por_materia(aluno.id_aluno)]
        por_materia.sort(key=lambda item: (-item["respondidas"], item["materia"]))

        linhas_tema = MetricasRepository.por_tema(aluno.id_aluno, 20)
        ids = [linha[0] for linha in linhas_tema]
        fases = {id_tema: (int(qtd), int(maior or 0)) for id_tema, qtd, maior in MetricasRepository.fases_do_tema(aluno.id_aluno, ids)}
        jornadas = {id_tema: int(qtd) for id_tema, qtd in MetricasRepository.jornadas_por_tema(aluno.id_aluno, ids)}
        por_tema = [{
            "id_tema": id_tema, "tema": nome, "materia": materia, "respondidas": int(total),
            "precisao": percentual_de_acertos(int(certas or 0), int(total)),
            "fases_aprovadas": fases.get(id_tema, (0, 0))[0], "melhor_fase": fases.get(id_tema, (0, 0))[1],
            "jornadas_concluidas": jornadas.get(id_tema, 0),
        } for id_tema, nome, materia, total, certas in linhas_tema]

        dificuldades = {nome: {"dificuldade": nome, "respondidas": 0, "precisao": 0, "segundos_medios": 0}
                        for nome in ESCADA_DIFICULDADE}
        for nome, total, certas, segundos in MetricasRepository.por_dificuldade(aluno.id_aluno):
            total = int(total)
            dificuldades[nome] = {"dificuldade": nome, "respondidas": total,
                                  "precisao": percentual_de_acertos(int(certas or 0), total),
                                  "segundos_medios": round(int(segundos or 0) / total) if total else 0}

        inicio_heatmap = dia - timedelta(days=dia.weekday()) - timedelta(weeks=11)
        registros = {r.dia: r for r in AtividadeRepository.periodo(aluno.id_aluno, inicio_heatmap, dia)}
        atividade = []
        cursor = inicio_heatmap
        while cursor <= dia:
            registro = registros.get(cursor)
            atividade.append({"dia": cursor.isoformat(),
                              "questoes": registro.questoes_respondidas if registro else 0,
                              "minutos": registro.minutos if registro else 0,
                              "ativo": registro is not None})
            cursor += timedelta(days=1)

        inicio_xp = dia - timedelta(days=29)
        somas = RegistroPontosRepository.somas_por_dia(aluno.id_aluno, inicio_xp, dia)
        evolucao = []
        acumulado = 0
        for deslocamento in range(30):
            dia_xp = inicio_xp + timedelta(days=deslocamento)
            acumulado += somas.get(dia_xp, 0)
            evolucao.append({"dia": dia_xp.isoformat(), "pontos": somas.get(dia_xp, 0), "acumulado": acumulado})

        respondidas, segundos_totais = MetricasRepository.tempo_total(aluno.id_aluno)
        caixas = RevisaoRepository.por_caixa(aluno.id_aluno)
        return {
            "por_materia": por_materia,
            "por_tema": por_tema,
            "por_dificuldade": [dificuldades[n] for n in ESCADA_DIFICULDADE]
                               + [v for k, v in dificuldades.items() if k not in ESCADA_DIFICULDADE],
            "atividade_12_semanas": atividade,
            "evolucao_xp_30_dias": evolucao,
            "tempo_medio_por_questao": round(segundos_totais / respondidas) if respondidas else 0,
            "revisao": {"itens_ativos": sum(caixas.values()),
                        "por_caixa": {str(c): caixas.get(c, 0) for c in range(1, 6)}},
        }
