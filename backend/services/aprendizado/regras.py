from datetime import date, datetime, timedelta, timezone

from models.model_desafio import PREFIXO_REVISAO

QUANTIDADES_PERMITIDAS = {5, 10, 15, 20}
DIFICULDADES = {
    "facil": "Fácil", "fácil": "Fácil", "easy": "Fácil",
    "normal": "Normal", "medio": "Normal", "médio": "Normal",
    "dificil": "Difícil", "difícil": "Difícil", "hard": "Difícil",
}
ESCADA_DIFICULDADE = ["Fácil", "Normal", "Difícil"]
PONTOS_POR_DIFICULDADE = {"Fácil": 10, "Normal": 15, "Difícil": 20}
BONUS_PERFEITO = 25
BONUS_CONCLUSAO_FASE = 10
BONUS_CONCLUSAO_JORNADA = 50
MINIMO_ACERTOS_FASE = 60  # % de acertos para a fase ser aprovada
FUSO_BRASILIA = timezone(timedelta(hours=-3))


def hoje():
    return datetime.now(FUSO_BRASILIA).date()


def normalizar_dificuldade(valor):
    return DIFICULDADES.get(str(valor or "").strip().casefold())


def dificuldade_da_fase(dificuldade_base, fase):
    indice = ESCADA_DIFICULDADE.index(dificuldade_base) + max(1, fase) - 1
    return ESCADA_DIFICULDADE[min(indice, len(ESCADA_DIFICULDADE) - 1)]


def penalidade_por_erro(ganho):
    """Quem acerta ganha `ganho`; quem erra perde 25% disso (se valia 100, perde 25)."""
    return (ganho + 3) // 4


def percentual_de_acertos(corretas, total):
    return round(corretas * 100 / total) if total else 0


def fase_aprovada(corretas, total):
    """A fase só é aprovada com pelo menos 60% de acertos."""
    return total > 0 and corretas * 100 >= MINIMO_ACERTOS_FASE * total


def nivel_de_desempenho(corretas, total):
    """Faixa usada na mensagem da tela: reprovado, aprovado, otimo ou perfeito."""
    if not fase_aprovada(corretas, total):
        return "reprovado"
    if corretas == total:
        return "perfeito"
    return "otimo" if corretas * 100 >= 80 * total else "aprovado"


def fases_da_jornada(quantidade):
    return {5: 5, 10: 4, 15: 3, 20: 2}.get(int(quantidade or 5), 5)


def nome_publico(nick, nome):
    """Nome que os outros alunos veem (ranking). Sem nick, só o primeiro nome:
    o nome completo de um estudante nunca aparece para os colegas."""
    nick = str(nick or "").strip()
    if nick:
        return nick
    partes = str(nome or "").split()
    return partes[0][:40] if partes else "Estudante"


def eh_revisao(desafio):
    return (desafio.nome or "").startswith(PREFIXO_REVISAO)


def atualizar_sequencia_diaria(aluno, dia=None):
    dia = dia or hoje()
    hoje_iso = dia.isoformat()
    anterior = aluno.ultimo_dia_ativo
    if anterior == hoje_iso:
        return
    if anterior:
        try:
            data_anterior = date.fromisoformat(anterior)
            continua = data_anterior == dia - timedelta(days=1)
            aluno.sequencia_atual = (aluno.sequencia_atual or aluno.foguinho or 0) + 1 if continua else 1
        except ValueError:
            aluno.sequencia_atual = 1
    else:
        aluno.sequencia_atual = 1
    aluno.ultimo_dia_ativo = hoje_iso
    aluno.foguinho = aluno.sequencia_atual
    aluno.melhor_sequencia = max(aluno.melhor_sequencia or 0, aluno.sequencia_atual)


def sequencia_efetiva(aluno, dia=None):
    """Sequência que vale para exibir: a gravada, se o aluno estudou hoje ou ontem; senão 0.
    Só lê: quem grava a sequência continua sendo atualizar_sequencia_diaria."""
    dia = dia or hoje()
    try:
        ultimo = date.fromisoformat(aluno.ultimo_dia_ativo) if aluno.ultimo_dia_ativo else None
    except ValueError:
        ultimo = None
    if ultimo is None or (dia - ultimo).days > 1 or ultimo > dia:
        return 0
    return aluno.sequencia_atual or aluno.foguinho or 0


def inicio_da_semana(dia=None):
    dia = dia or hoje()
    return dia - timedelta(days=dia.weekday())


# Revisão inteligente (caixas de Leitner): dias até a próxima revisão em cada caixa.
INTERVALOS_REVISAO = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}
PONTOS_REVISAO_INTELIGENTE = 0

# Patentes pelo XP acumulado (só ganhos; penalidades não rebaixam ninguém).
PATENTES = (
    (0, "Cadete"), (300, "Piloto"), (900, "Navegador"), (2000, "Explorador"),
    (4000, "Capitão"), (7500, "Comandante"), (12000, "Almirante estelar"),
)


def patente_do_xp(xp):
    xp = max(0, int(xp or 0))
    indice = max(i for i, (minimo, _) in enumerate(PATENTES) if xp >= minimo)
    minimo, nome = PATENTES[indice]
    if indice == len(PATENTES) - 1:
        return {"patente": nome, "nivel_patente": indice + 1, "progresso_patente": 1.0,
                "proxima_patente": None, "xp_proxima_patente": None, "xp_acumulado": xp}
    proximo_minimo, proximo_nome = PATENTES[indice + 1]
    return {"patente": nome, "nivel_patente": indice + 1,
            "progresso_patente": round((xp - minimo) / (proximo_minimo - minimo), 4),
            "proxima_patente": proximo_nome, "xp_proxima_patente": proximo_minimo, "xp_acumulado": xp}
