from functools import wraps

from flask import Blueprint, jsonify, request, session

from services.aprendizado.catalogo_service import CatalogoService
from services.aprendizado.conclusao_service import ConclusaoService
from services.aprendizado.conta_service import ContaService
from repositories.transacao import Transacao
from services.aprendizado.desafio_service import DesafioService
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.progresso_service import ProgressoService
from services.aprendizado.resposta_service import RespostaService
from services.aprendizado.conquistas import avaliar_conquistas, listar_conquistas
from services.aprendizado.denuncia_service import DenunciaService
from services.aprendizado.explicacao_service import ExplicacaoService, ia_disponivel
from services.aprendizado.jornada_service import JornadaService
from services.aprendizado.limitador import conferir
from services.aprendizado.painel_service import PainelService, extras_da_conta, meta_de_hoje
from services.aprendizado.preferencias_service import PreferenciasService
from services.aprendizado.recuperacao_service import RecuperacaoService, smtp_configurado
from services.aprendizado.revisao_service import RevisaoService
import os

aprendizado_controller = Blueprint("aprendizado_controller", __name__)


def aluno_logado():
    return ContaService().aluno_da_sessao(session.get("aluno_id"))


def _dados():
    dados = request.get_json(silent=True)
    return dados if isinstance(dados, dict) else {}


def _iniciar_sessao(aluno):
    session.clear()
    session["aluno_id"] = aluno.id_aluno


def rota(exige_login=True):
    """Transforma ErroDeNegocio em resposta HTTP e entrega o aluno logado para a rota (ou 401)."""
    def decorador(funcao):
        @wraps(funcao)
        def envolvida(*args, **kwargs):
            aluno = aluno_logado()
            if exige_login and not aluno:
                return jsonify({"erro": "Entre na sua conta para continuar."}), 401
            try:
                return funcao(aluno, *args, **kwargs)
            except ErroDeNegocio as erro:
                resposta = jsonify({"erro": erro.mensagem, **erro.extra})
                for nome, valor in erro.cabecalhos.items():
                    resposta.headers[nome] = valor
                return resposta, erro.status
            except OverflowError:
                # Número grande demais para o banco (ou "Infinity" no JSON): é erro de quem enviou.
                Transacao.desfazer()
                return jsonify({"erro": "Número fora do limite permitido."}), 400
        return envolvida
    return decorador


# Rotas da conta

@aprendizado_controller.post("/api/auth/register")
@rota(exige_login=False)
def registrar_conta(_aluno):
    aluno = ContaService().registrar(_dados(), request.remote_addr)
    _iniciar_sessao(aluno)
    return jsonify({"aluno": aluno.to_dict()}), 201


@aprendizado_controller.post("/api/auth/login")
@rota(exige_login=False)
def entrar_conta(_aluno):
    dados = _dados()
    aluno = ContaService().entrar(dados.get("email"), dados.get("senha"), request.remote_addr)
    _iniciar_sessao(aluno)
    return jsonify({"aluno": aluno.to_dict(), "progresso": ProgressoService().progresso(aluno),
                    **extras_da_conta(aluno),
                    "conquistas_novas": avaliar_conquistas(aluno, eventos={"sequencia"})})


@aprendizado_controller.post("/api/auth/logout")
def sair_conta():
    session.clear()
    return jsonify({"ok": True})


@aprendizado_controller.delete("/api/auth/delete-account")
@rota()
def excluir_propria_conta(aluno):
    ContaService().excluir(aluno, _dados().get("senha"))
    session.clear()
    return jsonify({"ok": True})


@aprendizado_controller.post("/api/auth/change-password")
@rota()
def trocar_senha(aluno):
    dados = _dados()
    ContaService().trocar_senha(aluno, dados.get("senha_atual"), dados.get("senha_nova"), request.remote_addr)
    return jsonify({"ok": True})


@aprendizado_controller.post("/api/auth/accept-terms")
@rota()
def aceitar_termos(aluno):
    aluno = ContaService().aceitar_termos(aluno)
    return jsonify({"aluno": aluno.to_dict()})


@aprendizado_controller.get("/api/learning/me")
@rota()
def minha_conta(aluno):
    return jsonify({"aluno": aluno.to_dict(), "progresso": ProgressoService().progresso(aluno),
                    **extras_da_conta(aluno), "meta_diaria": meta_de_hoje(aluno)})


@aprendizado_controller.patch("/api/learning/profile")
@rota()
def atualizar_perfil(aluno):
    aluno = ContaService().atualizar_nick(aluno, _dados().get("nick"))
    return jsonify({"aluno": aluno.to_dict()})


# Rotas dos desafios

def _filtros():
    return request.args.get("q", ""), request.args.get("limite"), request.args.get("pagina", 1)


@aprendizado_controller.get("/api/learning/catalog")
@rota(exige_login=False)
def catalogo_estudo(_aluno):
    """Lista ou pesquisa as matérias (?q=mat). Os temas vêm pelas rotas abaixo, aos poucos."""
    texto, limite, pagina = _filtros()
    return jsonify(CatalogoService().materias(texto, limite, pagina))


@aprendizado_controller.get("/api/learning/catalog/<int:id_materia>/themes")
@rota(exige_login=False)
def temas_da_materia(_aluno, id_materia):
    """Pesquisa temas e subtemas de UMA matéria (?q=fin&limite=8)."""
    texto, limite, pagina = _filtros()
    return jsonify(CatalogoService().temas(id_materia, texto, limite, pagina))


@aprendizado_controller.get("/api/learning/catalog/themes/<int:id_tema>/subtopics")
@rota(exige_login=False)
def subtemas_do_tema(_aluno, id_tema):
    texto, limite, pagina = _filtros()
    return jsonify(CatalogoService().subtemas(id_tema, texto, limite, pagina))


@aprendizado_controller.get("/api/learning/active-challenge")
@rota()
def desafio_em_andamento(aluno):
    return jsonify(DesafioService().desafio_ativo(aluno))


@aprendizado_controller.post("/api/learning/challenges")
@rota()
def criar_desafio_jogavel(aluno):
    return jsonify(DesafioService().criar(aluno, _dados())), 201


@aprendizado_controller.get("/api/learning/challenges/<int:id_desafio>")
@rota()
def buscar_desafio_jogavel(aluno, id_desafio):
    return jsonify(DesafioService().buscar(aluno, id_desafio))


@aprendizado_controller.post("/api/learning/challenges/<int:id_desafio>/answer")
@rota()
def responder_questao(aluno, id_desafio):
    return jsonify(RespostaService().responder(aluno, id_desafio, _dados()))


@aprendizado_controller.post("/api/learning/challenges/<int:id_desafio>/complete")
@rota()
def concluir_desafio(aluno, id_desafio):
    return jsonify(ConclusaoService().concluir(aluno, id_desafio))


# Rotas de acompanhamento

@aprendizado_controller.post("/api/learning/activity")
@rota()
def registrar_tempo_ativo(aluno):
    return jsonify(ProgressoService().registrar_tempo_ativo(aluno, _dados().get("segundos", 0)))


@aprendizado_controller.get("/api/learning/ranking")
@rota(exige_login=False)
def ranking_de_estudo(aluno):
    """?limite=5 (início) ou ?limite=100 (lista completa). Outro valor vira 5.
    ?periodo=semana: pontos desta semana (segunda a domingo). Sem o parâmetro, o ranking geral de sempre."""
    periodo = "semana" if request.args.get("periodo") == "semana" else "geral"
    extra = request.args.get("extra") == "1"
    return jsonify(ProgressoService().ranking(aluno, request.args.get("limite"), periodo, extra=extra))


FILTROS_HISTORICO = ("pagina", "limite", "materia", "resultado", "q")


@aprendizado_controller.get("/api/learning/history")
@rota()
def historico_estudo(aluno):
    filtros = {chave: request.args.get(chave) for chave in FILTROS_HISTORICO if request.args.get(chave) not in (None, "")}
    if not filtros:
        return jsonify({"historico": ProgressoService().historico(aluno)})
    return jsonify(ProgressoService().historico(aluno, filtros))


# Rotas da evolução do aluno

@aprendizado_controller.get("/api/config")
@rota(exige_login=False)
def configuracao_publica(_aluno):
    """O que a tela precisa saber para mostrar ou esconder recursos opcionais."""
    return jsonify({"recuperacao_senha": smtp_configurado(), "ia_disponivel": ia_disponivel(),
                    "funcoes_experimentais": funcoes_experimentais()})


def funcoes_experimentais():
    return sorted({f.strip() for f in os.getenv("FUNCOES_EXPERIMENTAIS", "").split(",") if f.strip()})


@aprendizado_controller.get("/api/learning/dashboard")
@rota()
def painel_inicial(aluno):
    return jsonify(PainelService().painel(aluno))


@aprendizado_controller.get("/api/learning/preferences")
@rota()
def ler_preferencias(aluno):
    return jsonify({"preferencias": PreferenciasService().ler(aluno)})


@aprendizado_controller.patch("/api/learning/preferences")
@rota()
def salvar_preferencias(aluno):
    conferir("preferencias", aluno.id_aluno, 60, 3600, "Muitas alterações seguidas. Tente de novo em instantes.")
    dados = request.get_json(silent=True)
    return jsonify(PreferenciasService().atualizar(aluno, dados, len(request.get_data(cache=True) or b"")))


@aprendizado_controller.get("/api/learning/journeys")
@rota()
def minhas_jornadas(aluno):
    return jsonify(JornadaService().listar(aluno, request.args.get("status", "ativas"), request.args.get("limite")))


@aprendizado_controller.get("/api/learning/insights")
@rota()
def meus_insights(aluno):
    return jsonify(PainelService().insights(aluno))


@aprendizado_controller.get("/api/learning/next-step")
@rota()
def proximo_passo(aluno):
    return jsonify(PainelService().proximo_passo(aluno))


@aprendizado_controller.get("/api/learning/weekly-summary")
@rota()
def resumo_semanal(aluno):
    semana = "atual" if request.args.get("semana") == "atual" else "anterior"
    return jsonify(PainelService().resumo_semanal(aluno, semana))


@aprendizado_controller.get("/api/learning/achievements")
@rota()
def minhas_conquistas(aluno):
    return jsonify(listar_conquistas(aluno))


@aprendizado_controller.get("/api/learning/review/today")
@rota()
def revisao_de_hoje(aluno):
    return jsonify(RevisaoService().de_hoje(aluno))


@aprendizado_controller.post("/api/learning/review/answer")
@rota()
def responder_revisao(aluno):
    return jsonify(RevisaoService().responder(aluno, _dados()))


@aprendizado_controller.post("/api/learning/questions/<int:id_questao>/report")
@rota()
def denunciar_questao(aluno, id_questao):
    return jsonify(DenunciaService().denunciar(aluno, id_questao, _dados())), 201


@aprendizado_controller.post("/api/learning/questions/<int:id_questao>/explain-again")
@rota()
def explicar_de_novo(aluno, id_questao):
    return jsonify(ExplicacaoService().explicar_de_novo(aluno, id_questao))


@aprendizado_controller.post("/api/auth/forgot-password")
@rota(exige_login=False)
def esqueci_a_senha(_aluno):
    return jsonify(RecuperacaoService().pedir(_dados().get("email"), request.remote_addr, request.host_url))


@aprendizado_controller.post("/api/auth/reset-password")
@rota(exige_login=False)
def redefinir_senha(_aluno):
    dados = _dados()
    return jsonify(RecuperacaoService().redefinir(dados.get("token"), dados.get("senha_nova"), request.remote_addr))
