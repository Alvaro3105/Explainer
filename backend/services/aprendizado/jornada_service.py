from models.model_aluno_desafio import AlunoDesafio
from repositories.evolucao_repository import JornadaRepository
from repositories.tema_repository import TemaRepository
from models.model_desafio import Desafio
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.regras import dificuldade_da_fase, eh_revisao

STATUS_JORNADA = {"ativas": True, "concluidas": False, "todas": None}
LIMITE_JORNADAS = 30


class JornadaService:

    def listar(self, aluno, status="ativas", limite=LIMITE_JORNADAS):
        if status not in STATUS_JORNADA:
            raise ErroDeNegocio("Use status=ativas, concluidas ou todas.")
        try:
            limite = max(1, min(int(limite or LIMITE_JORNADAS), LIMITE_JORNADAS))
        except (TypeError, ValueError):
            limite = LIMITE_JORNADAS
        jornadas = JornadaRepository.do_aluno(aluno.id_aluno, STATUS_JORNADA[status], limite)
        # Tudo o que as jornadas precisam vem em três consultas, não em uma por fase/tentativa.
        temas = TemaRepository.buscar_varios(j.id_tema for j in jornadas)
        desafios_por_jornada = {}
        if jornadas:
            for desafio in (Desafio.query
                            .filter(Desafio.id_aluno == aluno.id_aluno,
                                    Desafio.id_jornada.in_([j.id_jornada for j in jornadas]))
                            .order_by(Desafio.id_desafio.asc()).all()):
                if not eh_revisao(desafio):
                    desafios_por_jornada.setdefault(desafio.id_jornada, []).append(desafio)
        ids_desafios = [d.id_desafio for lista in desafios_por_jornada.values() for d in lista]
        resultados = {}
        if ids_desafios:
            resultados = {r.id_desafio: r for r in AlunoDesafio.query.filter(
                AlunoDesafio.id_aluno == aluno.id_aluno, AlunoDesafio.id_desafio.in_(ids_desafios)).all()}
        return {"jornadas": [self._descrever(jornada, temas.get(jornada.id_tema),
                                             desafios_por_jornada.get(jornada.id_jornada, []), resultados)
                             for jornada in jornadas]}

    @staticmethod
    def _descrever(jornada, tema, desafios, resultados):
        fases = []
        concluidas = 0
        em_andamento = None
        for numero in range(1, jornada.fases_planejadas + 1):
            tentativas = [d for d in desafios if (d.nivel_mapa or 1) == numero]
            situacao, melhor = "bloqueada", None
            registros = [(d, resultados.get(d.id_desafio)) for d in tentativas]
            pontuacoes = [r.pontuacao_obtida or 0 for _, r in registros if r]
            melhor = max(pontuacoes) if pontuacoes else None
            if any(r and r.concluido for _, r in registros):
                situacao = "concluida"
                concluidas += 1
            elif registros and registros[-1][1] is None:
                situacao = "em_andamento"
                em_andamento = registros[-1][0].id_desafio
            elif registros:
                situacao = "reprovada"
            elif numero == 1 or (fases and fases[-1]["status"] == "concluida"):
                situacao = "disponivel"
            fases.append({"fase": numero, "status": situacao, "melhor_pontuacao": melhor,
                          "dificuldade": dificuldade_da_fase(jornada.dificuldade_base, numero)
                          if jornada.dificuldade_base in ("Fácil", "Normal", "Difícil") else None})
        proxima = next((f["fase"] for f in fases if f["status"] != "concluida"), None)
        return {
            "id_jornada": jornada.id_jornada,
            "id_tema": jornada.id_tema,
            "tema": tema.nome if tema else "—",
            "materia": tema.materia if tema else "—",
            "quantidade_questoes": jornada.quantidade_questoes,
            "dificuldade_base": jornada.dificuldade_base,
            "fases_planejadas": jornada.fases_planejadas,
            "fases_concluidas": concluidas,
            "proxima_fase": proxima,
            "id_desafio_em_andamento": em_andamento,
            "concluida": jornada.concluida_em is not None,
            "inferida": bool(jornada.inferida),
            "criada_em": jornada.criada_em.isoformat() if jornada.criada_em else None,
            "concluida_em": jornada.concluida_em.isoformat() if jornada.concluida_em else None,
            "fases": fases,
        }
