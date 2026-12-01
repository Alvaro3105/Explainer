import json
from datetime import datetime, timezone

from models.model_evolucao import PreferenciaAluno
from repositories.evolucao_repository import PreferenciaRepository
from repositories.transacao import Transacao
from services.aprendizado.erros import ErroDeNegocio

TAMANHO_MAXIMO = 4 * 1024

# Chave: (padrão, valores aceitos). Os padrões reproduzem o comportamento de antes.
PREFERENCIAS = {
    "tema": ("escuro", {"escuro", "claro"}),
    "sons": (True, {True, False}),
    "voz_comemoracao": (True, {True, False}),
    "movimento": ("sistema", {"sistema", "reduzido", "completo"}),
    "avanco_automatico": (True, {True, False}),
    "tempo_explicacao": ("padrao", {"padrao", "longo", "manual"}),
    "tamanho_texto": ("normal", {"normal", "grande"}),
    "vibracao": (False, {True, False}),
    "meta_diaria_questoes": (0, {0, 10, 20, 30, 50}),
}

# Preferências novas: aceitas e guardadas como as outras, mas só aparecem na leitura depois de salvas
# (assim a resposta de quem nunca mexeu continua igual). O padrão de cada uma fica no navegador.
PREFERENCIAS_OPCIONAIS = {
    "volume": ("medio", {"baixo", "medio", "alto"}),
}
TODAS_AS_PREFERENCIAS = {**PREFERENCIAS, **PREFERENCIAS_OPCIONAIS}


def padroes():
    return {chave: padrao for chave, (padrao, _) in PREFERENCIAS.items()}


def _valido(chave, valor):
    padrao, aceitos = TODAS_AS_PREFERENCIAS[chave]
    # bool é subclasse de int: True não pode valer como meta 1, nem 1 como "ligado".
    if isinstance(padrao, bool) != isinstance(valor, bool):
        return False
    return valor in aceitos


class PreferenciasService:

    def ler(self, aluno):
        registro = PreferenciaRepository.buscar(aluno.id_aluno)
        salvas = {}
        if registro:
            try:
                salvas = json.loads(registro.dados or "{}")
            except json.JSONDecodeError:
                salvas = {}
        valores = padroes()
        for chave, valor in (salvas or {}).items():
            if chave in TODAS_AS_PREFERENCIAS and _valido(chave, valor):
                valores[chave] = valor
        return valores

    def atualizar(self, aluno, dados, tamanho_bruto=0):
        if tamanho_bruto > TAMANHO_MAXIMO:
            raise ErroDeNegocio("As preferências enviadas são grandes demais.", 413)
        if not isinstance(dados, dict):
            raise ErroDeNegocio("Envie as preferências em um objeto JSON.")
        valores = self.ler(aluno)
        ignoradas = []
        for chave, valor in dados.items():
            if chave not in TODAS_AS_PREFERENCIAS:
                ignoradas.append(str(chave)[:40])
                continue
            if not _valido(chave, valor):
                raise ErroDeNegocio(f"Valor inválido para a preferência '{chave}'.")
            valores[chave] = valor
        registro = PreferenciaRepository.buscar(aluno.id_aluno)
        if registro is None:
            registro = PreferenciaAluno(id_aluno=aluno.id_aluno)
            PreferenciaRepository.adicionar(registro)
        registro.dados = json.dumps(valores, ensure_ascii=False)
        registro.atualizado_em = datetime.now(timezone.utc).replace(tzinfo=None)
        Transacao.confirmar()
        return {"preferencias": valores, "ignoradas": ignoradas[:20]}
