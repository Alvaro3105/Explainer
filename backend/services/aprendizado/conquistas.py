"""Conquistas: definidas aqui, no código. O banco guarda só quando cada uma foi desbloqueada."""
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

from models.model_evolucao import ConquistaAluno
from repositories.aluno_desafio_repository import AlunoDesafioRepository
from repositories.evolucao_repository import ConquistaRepository
from repositories.metricas_repository import MetricasRepository
from repositories.transacao import Transacao
from services.aprendizado.regras import FUSO_BRASILIA, hoje


def _inicio_do_dia_utc():
    inicio = datetime.combine(hoje(), datetime.min.time(), tzinfo=FUSO_BRASILIA)
    return inicio.astimezone(timezone.utc).replace(tzinfo=None)


# Cada métrica é calculada no máximo uma vez por avaliação.
METRICAS = {
    "fases_aprovadas": lambda a: AlunoDesafioRepository.contar_concluidos(a.id_aluno),
    "fases_perfeitas": lambda a: MetricasRepository.fases_perfeitas(a.id_aluno),
    "jornadas": lambda a: MetricasRepository.jornadas_concluidas(a.id_aluno),
    "materias": lambda a: MetricasRepository.materias_estudadas(a.id_aluno),
    "melhor_sequencia": lambda a: max(a.melhor_sequencia or 0, a.sequencia_atual or 0),
    "respostas": lambda a: MetricasRepository.respostas_normais(a.id_aluno),
    "volta_por_cima": lambda a: int(MetricasRepository.volta_por_cima(a.id_aluno)),
    # No uso normal só o dia de hoje conta (consulta curta); na liberação retroativa, todo o histórico.
    "acertos_seguidos": lambda a: MetricasRepository.maior_sequencia_de_acertos(a.id_aluno, _inicio_do_dia_utc()),
    "acertos_seguidos_historico": lambda a: MetricasRepository.maior_sequencia_de_acertos(a.id_aluno),
    "revisao_completa": lambda a: int(
        MetricasRepository.revisadas_no_dia(a.id_aluno, _inicio_do_dia_utc()) > 0
        and MetricasRepository.revisao_pendente_hoje(a.id_aluno, hoje()) == 0),
    "mestre_do_tema": lambda a: int(MetricasRepository.jornada_mestre(a.id_aluno)),
}

# (id, nome, descrição, ícone Font Awesome, nível, métrica, meta, eventos que a reavaliam)
CATALOGO = (
    ("primeira_decolagem", "Primeira decolagem", "Seja aprovado na sua primeira fase.", "fa-rocket", "bronze",
     "fases_aprovadas", 1, {"conclusao"}),
    ("mira_perfeita", "Mira perfeita", "Conclua uma fase acertando todas as questões.", "fa-bullseye", "prata",
     "fases_perfeitas", 1, {"conclusao"}),
    ("jornada_completa", "Jornada completa", "Termine todas as fases de uma jornada.", "fa-flag-checkered", "ouro",
     "jornadas", 1, {"conclusao"}),
    ("explorador", "Explorador", "Estude 3 matérias diferentes.", "fa-compass", "bronze",
     "materias", 3, {"resposta"}),
    ("navegador_do_conhecimento", "Navegador do conhecimento", "Estude 8 matérias diferentes.", "fa-map", "ouro",
     "materias", 8, {"resposta"}),
    ("foguinho_aceso", "Foguinho aceso", "Estude 3 dias seguidos.", "fa-fire", "bronze",
     "melhor_sequencia", 3, {"sequencia"}),
    ("chama_firme", "Chama firme", "Estude 7 dias seguidos.", "fa-fire-flame-curved", "prata",
     "melhor_sequencia", 7, {"sequencia"}),
    ("estrela_constante", "Estrela constante", "Estude 30 dias seguidos.", "fa-star", "ouro",
     "melhor_sequencia", 30, {"sequencia"}),
    ("centena", "Centena", "Responda 100 questões.", "fa-check-double", "bronze",
     "respostas", 100, {"resposta"}),
    ("milhar", "Milhar", "Responda 1.000 questões.", "fa-medal", "ouro",
     "respostas", 1000, {"resposta"}),
    ("volta_por_cima", "Volta por cima", "Seja aprovado numa fase em que você tinha sido reprovado.",
     "fa-arrow-trend-up", "prata", "volta_por_cima", 1, {"conclusao"}),
    ("mente_afiada", "Mente afiada", "Acerte 10 questões seguidas no mesmo dia.", "fa-brain", "prata",
     "acertos_seguidos", 10, {"resposta"}),
    ("revisor_dedicado", "Revisor dedicado", "Termine uma sessão da revisão inteligente.", "fa-layer-group",
     "bronze", "revisao_completa", 1, {"revisao"}),
    ("mestre_do_tema", "Mestre do tema", "Conclua uma jornada de 5 fases com pelo menos 80% de acertos.",
     "fa-crown", "ouro", "mestre_do_tema", 1, {"conclusao"}),
)
IDS_CONQUISTAS = {item[0] for item in CATALOGO}


def _dados_da_conquista(item, valor=None, registro=None):
    id_conquista, nome, descricao, icone, nivel, _metrica, meta, _eventos = item
    return {
        "id": id_conquista, "nome": nome, "descricao": descricao, "icone": icone, "nivel": nivel,
        "meta": meta, "progresso": min(int(valor or 0), meta) if valor is not None else None,
        "desbloqueada": registro is not None,
        "desbloqueada_em": (registro.desbloqueada_em.replace(tzinfo=timezone.utc).isoformat()
                            if registro is not None else None),
        "retroativa": bool(registro.retroativa) if registro is not None else False,
    }


def avaliar_conquistas(aluno, eventos=None, retroativa=False):
    """Confere as conquistas ligadas aos eventos (todas, se eventos=None) e grava as novas.
    Devolve a lista das desbloqueadas agora (para a tela comemorar). Nunca derruba o pedido."""
    try:
        ja_tem = {registro.id_conquista for registro in ConquistaRepository.do_aluno(aluno.id_aluno)}
        cache = {}
        novas = []
        for item in CATALOGO:
            id_conquista, metrica, meta, gatilhos = item[0], item[5], item[6], item[7]
            if id_conquista in ja_tem or (eventos is not None and not (gatilhos & set(eventos))):
                continue
            if retroativa and metrica == "acertos_seguidos":
                metrica = "acertos_seguidos_historico"
            if metrica not in cache:
                cache[metrica] = METRICAS[metrica](aluno)
            if cache[metrica] >= meta:
                registro = ConquistaAluno(id_aluno=aluno.id_aluno, id_conquista=id_conquista, retroativa=retroativa)
                ConquistaRepository.adicionar(registro)
                novas.append((item, cache[metrica], registro))
        if not novas:
            return []
        Transacao.confirmar()
        return [] if retroativa else [_dados_da_conquista(item, valor, registro) for item, valor, registro in novas]
    except IntegrityError:
        # Outro pedido gravou a mesma conquista ao mesmo tempo.
        Transacao.desfazer()
        return []


def listar_conquistas(aluno):
    # Na primeira consulta, libera em silêncio o que o aluno já tinha alcançado antes.
    avaliar_conquistas(aluno, eventos=None, retroativa=True)
    registros = {r.id_conquista: r for r in ConquistaRepository.do_aluno(aluno.id_aluno)}
    cache = {}
    itens = []
    for item in CATALOGO:
        metrica = item[5]
        if metrica not in cache:
            cache[metrica] = METRICAS[metrica](aluno)
        itens.append(_dados_da_conquista(item, cache[metrica], registros.get(item[0])))
    return {"conquistas": itens, "desbloqueadas": sum(1 for i in itens if i["desbloqueada"]), "total": len(itens)}
