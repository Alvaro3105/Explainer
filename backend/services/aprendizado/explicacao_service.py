"""'Explique de outro jeito': uma segunda explicação da MESMA questão, pedida à IA uma vez e guardada
para todos que virem a questão. A IA precisa concordar com o gabarito gravado."""
import json
import os
import time
import urllib.request

from sqlalchemy.exc import IntegrityError

from models.model_evolucao import ExplicacaoExtra
from repositories.evolucao_repository import ExplicacaoExtraRepository
from repositories.questao_repository import QuestaoRepository
from repositories.tema_repository import TemaRepository
from repositories.transacao import Transacao
from services.aprendizado import gerador_questoes as gerador
from services.aprendizado.denuncia_service import aluno_viu_a_questao
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.limitador import conferir

EXPLICACOES_POR_DIA = 20
PRAZO_EXPLICACAO = 40
TAMANHO_MAXIMO = 1500
MENSAGEM_FALHA = "Não conseguimos uma nova explicação agora. Tente de novo em instantes."


def ia_disponivel():
    return bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip())


def _prompt(questao, tema):
    try:
        alternativas = json.loads(questao.alternativas_json or "{}")
    except json.JSONDecodeError:
        alternativas = {}
    linhas = "\n".join(f"{letra}) {alternativas.get(letra, '')}" for letra in "ABCD")
    return f"""Explique de outro jeito, para um estudante do Ensino Médio, por que a alternativa correta é {questao.alternativa_correta}.
Matéria: {tema.materia if tema else ''}. Tema: {tema.nome if tema else ''}.
Questão: {questao.enunciado}
{linhas}
Gabarito oficial: {questao.alternativa_correta}. Explicação já mostrada: {questao.explicacao or ''}
Regras: concorde SEMPRE com o gabarito oficial; nunca diga que outra alternativa está certa; não reavalie nem corrija o enunciado.
Use linguagem simples, passo a passo (no máximo 5 passos curtos) e termine com uma analogia do dia a dia. Até 900 caracteres.
Retorne exclusivamente JSON: {{"explicacao":"..."}}"""


def _pedir(prompt):
    """Gemini e depois OpenAI, com o mesmo controle de pausa por cota do gerador de questões."""
    prazo = time.monotonic() + PRAZO_EXPLICACAO
    chave_gemini = os.getenv("GEMINI_API_KEY", "").strip()
    chave_openai = os.getenv("OPENAI_API_KEY", "").strip()
    tentativas = []
    if chave_gemini:
        modelo = os.getenv("GEMINI_MODEL", "").strip() or gerador.MODELOS_GEMINI[0]
        tentativas.append(("gemini", urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
            data=json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                             "generationConfig": {"responseMimeType": "application/json", "temperature": 0.5}}).encode(),
            headers={"x-goog-api-key": chave_gemini, "Content-Type": "application/json"}, method="POST"),
            lambda r: r["candidates"][0]["content"]["parts"][0]["text"]))
    if chave_openai:
        tentativas.append(("openai", urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps({"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                             "messages": [{"role": "user", "content": prompt}],
                             "response_format": {"type": "json_object"}, "temperature": 0.5}).encode(),
            headers={"Authorization": f"Bearer {chave_openai}", "Content-Type": "application/json"}, method="POST"),
            lambda r: r["choices"][0]["message"]["content"]))
    for provedor, requisicao, extrair in tentativas:
        with gerador._trava_pausas:
            if gerador._pausas.get(provedor, 0) > time.monotonic():
                continue
        restante = prazo - time.monotonic()
        if restante < 5:
            break
        try:
            with urllib.request.urlopen(requisicao, timeout=min(gerador.TEMPO_LIMITE_IA, restante)) as resposta:
                retorno = json.loads(resposta.read().decode("utf-8"))
            texto = str(json.loads(extrair(retorno)).get("explicacao") or "").strip()
            if texto:
                return texto
        except (OSError, KeyError, IndexError, TypeError, AttributeError, ValueError) as erro:
            motivo, espera, detalhe = gerador._classificar(erro)
            gerador.registro.warning("IA %s: explicação extra falhou (%s, %s)", provedor, motivo, detalhe)
            if motivo == "cota":
                with gerador._trava_pausas:
                    gerador._pausas[provedor] = time.monotonic() + (espera or gerador.PAUSA_APOS_COTA)
    return None


def explicacao_aceitavel(texto, questao):
    if not texto or len(texto) > TAMANHO_MAXIMO or gerador._explicacao_contraditoria(texto):
        return False
    try:
        alternativas = json.loads(questao.alternativas_json or "{}")
    except json.JSONDecodeError:
        alternativas = {}
    return not gerador._gabarito_desmentido_pelos_numeros(alternativas, questao.alternativa_correta, texto)


class ExplicacaoService:

    def explicar_de_novo(self, aluno, id_questao):
        questao = QuestaoRepository.buscar_por_id(id_questao)
        if not questao or not aluno_viu_a_questao(aluno.id_aluno, id_questao):
            raise ErroDeNegocio("Questão não encontrada entre as que você respondeu.", 404)
        guardada = ExplicacaoExtraRepository.buscar(id_questao)
        if guardada:
            return {"explicacao": guardada.texto, "guardada": True}
        if not ia_disponivel():
            raise ErroDeNegocio("A explicação extra precisa da IA, que não está configurada.", 503)
        conferir("explicacao_extra", aluno.id_aluno, EXPLICACOES_POR_DIA, 24 * 3600,
                 "Você já pediu muitas explicações extras hoje. Tente amanhã.")
        tema = TemaRepository.buscar_por_id(questao.id_tema)
        prompt = _prompt(questao, tema)
        Transacao.soltar()  # a IA pode demorar: não prende o banco durante a espera
        texto = _pedir(prompt)
        questao = QuestaoRepository.buscar_por_id(id_questao)
        if not explicacao_aceitavel(texto, questao):
            raise ErroDeNegocio(MENSAGEM_FALHA, 502)
        try:
            ExplicacaoExtraRepository.adicionar(ExplicacaoExtra(id_questao=id_questao, texto=texto))
            Transacao.confirmar()
        except IntegrityError:
            Transacao.desfazer()
            texto = ExplicacaoExtraRepository.buscar(id_questao).texto
        return {"explicacao": texto, "guardada": False}
