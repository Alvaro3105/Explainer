"""Registros do dia a dia do aluno: atividade por dia, livro de pontos e sequência que vale para exibir.
Quem chama confirma a transação; aqui só se acrescentam linhas à sessão."""
from datetime import timedelta

from models.model_evolucao import AtividadeDiaria, RegistroPontos
from repositories.evolucao_repository import AtividadeRepository, RegistroPontosRepository
from services.aprendizado.regras import hoje, inicio_da_semana, sequencia_efetiva

TIPOS_DE_PONTOS = ("acerto", "erro", "bonus_fase", "bonus_perfeito", "bonus_jornada", "ajuste_admin", "revisao")


def registrar_atividade(id_aluno, questoes=0, minutos=0, dia=None):
    dia = dia or hoje()
    registro = AtividadeRepository.buscar(id_aluno, dia)
    if registro is None:
        registro = AtividadeDiaria(id_aluno=id_aluno, dia=dia, questoes_respondidas=0, minutos=0)
        AtividadeRepository.adicionar(registro)
    registro.questoes_respondidas = (registro.questoes_respondidas or 0) + max(0, int(questoes))
    registro.minutos = (registro.minutos or 0) + max(0, int(minutos))
    return registro


def registrar_pontos(id_aluno, tipo, pontos, id_desafio=None, id_questao=None):
    RegistroPontosRepository.adicionar(RegistroPontos(
        id_aluno=id_aluno, dia=hoje(), tipo=tipo, pontos=int(pontos or 0),
        id_desafio=id_desafio, id_questao=id_questao))


def dias_ativos_semana(id_aluno, dia=None):
    inicio = inicio_da_semana(dia)
    return [d.isoformat() for d in AtividadeRepository.dias_com_atividade(id_aluno, inicio, inicio + timedelta(days=6))]


def campos_de_sequencia(aluno):
    """Campos novos de /me e do login (os antigos continuam iguais)."""
    return {
        "sequencia_efetiva": sequencia_efetiva(aluno),
        "dias_ativos_semana": dias_ativos_semana(aluno.id_aluno),
        "estudou_hoje": aluno.ultimo_dia_ativo == hoje().isoformat(),
    }
