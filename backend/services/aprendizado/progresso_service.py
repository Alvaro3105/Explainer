import hashlib
import time
from collections import Counter
from datetime import timedelta
from types import SimpleNamespace

from repositories.aluno_desafio_repository import AlunoDesafioRepository
from repositories.aluno_repositories import AlunoRepository
from repositories.desafio_repository import DesafioRepository
from repositories.resposta_repository import RespostaRepository
from repositories.tema_repository import TemaRepository
from repositories.transacao import Transacao
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.evolucao import registrar_atividade
from repositories.evolucao_repository import RegistroPontosRepository
from services.aprendizado.regras import (
    atualizar_sequencia_diaria, eh_revisao, hoje, inicio_da_semana, nome_publico, sequencia_efetiva,
)

# O ranking abre com os 5 primeiros e pode ser expandido até os 100 primeiros.
# Só esses dois tamanhos existem, para ninguém pedir milhares de alunos de uma vez.
LIMITES_RANKING = (5, 100)
LIMITE_INICIAL_RANKING = 5


def limite_do_ranking(valor):
    try:
        limite = int(str(valor).strip())
    except (TypeError, ValueError, OverflowError):
        return LIMITE_INICIAL_RANKING
    return limite if limite in LIMITES_RANKING else LIMITE_INICIAL_RANKING


class ProgressoService:

    def progresso(self, aluno):
        total_respondidas = RespostaRepository.contar_do_aluno(aluno.id_aluno)
        total_corretas = RespostaRepository.contar_do_aluno(aluno.id_aluno, apenas_corretas=True)
        return {
            "desafios_concluidos": AlunoDesafioRepository.contar_concluidos(aluno.id_aluno),
            "questoes_respondidas": total_respondidas,
            "questoes_corretas": total_corretas,
            "precisao": round((total_corretas / total_respondidas) * 100) if total_respondidas else 0,
            "minutos_ativos": aluno.minutos_ativos or 0,
        }

    def registrar_tempo_ativo(self, aluno, segundos_informados):
        try:
            segundos = max(0, min(int(segundos_informados or 0), 120))
        except (TypeError, ValueError):
            raise ErroDeNegocio("Tempo inválido.")
        # Só conta o tempo que passou de verdade desde a última chamada, para chamadas
        # seguidas não aumentarem o tempo ativo. O controle fica no banco, não na sessão.
        agora = time.time()
        if aluno.ultimo_heartbeat:
            segundos = min(segundos, max(0, int(agora - aluno.ultimo_heartbeat)))
        else:
            segundos = min(segundos, 60)
        aluno.ultimo_heartbeat = agora
        # Soma minutos inteiros; os segundos que sobram ficam para a próxima chamada.
        pendentes = (aluno.segundos_pendentes or 0) + segundos
        aluno.minutos_ativos = (aluno.minutos_ativos or 0) + pendentes // 60
        aluno.segundos_pendentes = pendentes % 60
        atualizar_sequencia_diaria(aluno)
        registrar_atividade(aluno.id_aluno, minutos=pendentes // 60)
        Transacao.confirmar()
        return {"minutos_ativos": aluno.minutos_ativos, "sequencia_atual": aluno.sequencia_atual}

    def ranking(self, aluno_atual, limite=LIMITE_INICIAL_RANKING, periodo="geral", extra=False):
        """Os primeiros colocados (5 ou 100) e a posição real de quem está logado.

        A ordem vem toda do banco (AlunoRepository.ranking_topo): mais pontos primeiro;
        no empate, ordem alfabética do nome e depois a ordem de cadastro. Por isso o 2º
        lugar do top 5 é o mesmo 2º lugar do top 100. Só participa quem já respondeu
        pelo menos uma questão.
        """
        limite = limite_do_ranking(limite)
        if periodo == "semana":
            return self._ranking_semanal(aluno_atual, limite)
        resultado = [{
            "posicao": posicao,
            "id_aluno": linha["id_aluno"],
            "nick": nome_publico(linha["nick"], linha["nome"]),
            "pontos": linha["pontos"] or 0,
            "sequencia_atual": linha["sequencia_atual"] or linha["foguinho"] or 0,
            "minutos_ativos": linha["minutos_ativos"] or 0,
            **({"sequencia_efetiva": sequencia_efetiva(SimpleNamespace(**linha))} if extra else {}),
        } for posicao, linha in enumerate(AlunoRepository.ranking_topo(limite), start=1)]
        # Os campos novos só vêm quando a tela pede (?extra=1): sem isso, cada item fica igual ao de antes.
        if extra:
            _marcar_nicks_repetidos(resultado)
        total = AlunoRepository.total_participantes()
        posicao_atual = None
        usuario_atual = None
        if aluno_atual:
            posicao_atual = next((item["posicao"] for item in resultado if item["id_aluno"] == aluno_atual.id_aluno), None)
            if posicao_atual is None and AlunoRepository.participa_do_ranking(aluno_atual.id_aluno):
                # Fora da lista: conta quantos alunos estão na frente, com a mesma regra de desempate.
                posicao_atual = AlunoRepository.quantos_a_frente(
                    aluno_atual.pontos or 0, aluno_atual.nome, aluno_atual.id_aluno) + 1
            usuario_atual = {"posicao": posicao_atual, "pontos": aluno_atual.pontos or 0,
                             "nick": nome_publico(aluno_atual.nick, aluno_atual.nome),
                             "na_lista": any(item["id_aluno"] == aluno_atual.id_aluno for item in resultado)}
        return {"itens": resultado, "limite": limite, "retornados": len(resultado),
                "total_participantes": total, "tem_mais": total > len(resultado),
                "posicao_usuario": posicao_atual, "usuario_atual": usuario_atual,
                "total_alunos": total, "periodo": "geral"}

    def _ranking_semanal(self, aluno_atual, limite):
        """Soma do livro de pontos na semana atual (segunda a domingo, horário de Brasília).
        Mesmo desempate do geral: pontos, nome e ordem de cadastro."""
        inicio = inicio_da_semana()
        fim = inicio + timedelta(days=6)
        somas = {id_aluno: int(pontos or 0) for id_aluno, pontos in RegistroPontosRepository.ranking_do_periodo(inicio, fim)}
        alunos = AlunoRepository.buscar_varios(somas.keys())
        ordem = sorted(alunos, key=lambda a: (-somas[a.id_aluno], a.nome or "", a.id_aluno))
        itens = [{
            "posicao": posicao, "id_aluno": aluno.id_aluno, "nick": nome_publico(aluno.nick, aluno.nome),
            "pontos": somas[aluno.id_aluno], "sequencia_atual": aluno.sequencia_atual or aluno.foguinho or 0,
            "sequencia_efetiva": sequencia_efetiva(aluno), "minutos_ativos": aluno.minutos_ativos or 0,
        } for posicao, aluno in enumerate(ordem, start=1)]
        visiveis = itens[:limite]
        _marcar_nicks_repetidos(visiveis)
        posicao_atual = usuario_atual = None
        if aluno_atual:
            proprio = next((item for item in itens if item["id_aluno"] == aluno_atual.id_aluno), None)
            posicao_atual = proprio["posicao"] if proprio else None
            usuario_atual = {"posicao": posicao_atual, "pontos": proprio["pontos"] if proprio else 0,
                             "nick": nome_publico(aluno_atual.nick, aluno_atual.nome),
                             "na_lista": any(i["id_aluno"] == aluno_atual.id_aluno for i in visiveis)}
        return {"itens": visiveis, "limite": limite, "retornados": len(visiveis),
                "total_participantes": len(itens), "tem_mais": len(itens) > len(visiveis),
                "posicao_usuario": posicao_atual, "usuario_atual": usuario_atual, "total_alunos": len(itens),
                "periodo": "semana", "inicio_semana": inicio.isoformat(), "fim_semana": fim.isoformat(),
                "dias_para_reiniciar": (fim - hoje()).days + 1}

    def historico(self, aluno, filtros=None):
        """Sem filtros, devolve o mesmo de sempre (as 30 últimas tentativas)."""
        if not filtros:
            return self._historico_antigo(aluno)
        return self._historico_filtrado(aluno, filtros)

    def _historico_filtrado(self, aluno, filtros):
        try:
            pagina = max(1, min(int(filtros.get("pagina") or 1), 10000))
        except (TypeError, ValueError):
            pagina = 1
        try:
            limite = max(1, min(int(filtros.get("limite") or 30), 50))
        except (TypeError, ValueError):
            limite = 30
        resultado = str(filtros.get("resultado") or "").strip().lower()
        if resultado and resultado not in ("aprovado", "reprovado", "revisao"):
            raise ErroDeNegocio("Use resultado=aprovado, reprovado ou revisao.")
        materia = str(filtros.get("materia") or "").strip()[:80]
        texto = str(filtros.get("q") or "").strip()[:80]
        registros, total = AlunoDesafioRepository.historico_filtrado(
            aluno.id_aluno, pagina, limite, resultado=resultado or None, materia=materia or None, texto=texto or None)
        itens = [self._item_historico(registro) for registro in registros]
        return {"historico": itens, "pagina": pagina, "limite": limite, "total": total,
                "tem_mais": pagina * limite < total}

    @staticmethod
    def _item_historico(registro):
        desafio = DesafioRepository.buscar_por_id(registro.id_desafio)
        tema = TemaRepository.buscar_por_id(desafio.id_tema) if desafio and desafio.id_tema else None
        return {
            "id_desafio": registro.id_desafio,
            "id_tema": desafio.id_tema if desafio else None,
            "quantidade_questoes": desafio.quantidade_questoes if desafio else 5,
            "nivel_mapa": (desafio.nivel_mapa or 1) if desafio else 1,
            "nome": desafio.nome if desafio else "Desafio removido",
            "modo_revisao": bool(desafio and eh_revisao(desafio)),
            "materia": tema.materia if tema else "—",
            "tema": tema.nome if tema else "—",
            "dificuldade": desafio.dificuldade if desafio else "—",
            "pontuacao_obtida": registro.pontuacao_obtida or 0,
            "concluido": bool(registro.concluido),
            "data_realizacao": registro.data_realizacao.isoformat() if registro.data_realizacao else None,
            "id_jornada": desafio.id_jornada if desafio else None,
        }

    def _historico_antigo(self, aluno):
        resultado = []
        for registro in AlunoDesafioRepository.historico(aluno.id_aluno, limite=30):
            desafio = DesafioRepository.buscar_por_id(registro.id_desafio)
            tema = TemaRepository.buscar_por_id(desafio.id_tema) if desafio and desafio.id_tema else None
            resultado.append({
                "id_desafio": registro.id_desafio,
                "id_tema": desafio.id_tema if desafio else None,
                "quantidade_questoes": desafio.quantidade_questoes if desafio else 5,
                "nivel_mapa": (desafio.nivel_mapa or 1) if desafio else 1,
                "nome": desafio.nome if desafio else "Desafio removido",
                "modo_revisao": bool(desafio and eh_revisao(desafio)),
                "materia": tema.materia if tema else "—",
                "tema": tema.nome if tema else "—",
                "dificuldade": desafio.dificuldade if desafio else "—",
                "pontuacao_obtida": registro.pontuacao_obtida or 0,
                "concluido": bool(registro.concluido),
                "data_realizacao": registro.data_realizacao.isoformat() if registro.data_realizacao else None,
            })
        return resultado


def discriminador(id_aluno):
    """Três dígitos estáveis para separar nicks iguais na tela. Não revelam nome nem e-mail."""
    return f"{int(hashlib.sha256(f'explainer-nick-{id_aluno}'.encode()).hexdigest(), 16) % 1000:03d}"


def _marcar_nicks_repetidos(itens):
    repetidos = {nick for nick, vezes in Counter(i["nick"].casefold() for i in itens).items() if vezes > 1}
    for item in itens:
        item["discriminador"] = discriminador(item["id_aluno"]) if item["nick"].casefold() in repetidos else None
