"""Limite simples de uso por chave (aluno, e-mail ou IP), na memória do processo.

Vale para um servidor só e zera quando ele reinicia, como o limite de login. Usado nas rotas
novas que não gastam cota de IA de forma pesada (preferências, recuperação de senha, explicação extra)."""
import threading
import time

from services.aprendizado.erros import ErroDeNegocio

_registros = {}
_trava = threading.Lock()


def conferir(grupo, chave, limite, janela, mensagem):
    """Conta um uso de `chave` no `grupo`. Passou do limite na janela: ErroDeNegocio 429 com Retry-After."""
    if not limite:
        return
    agora = time.monotonic()
    with _trava:
        usos = [t for t in _registros.get((grupo, chave), []) if agora - t < janela]
        if len(usos) >= limite:
            _registros[(grupo, chave)] = usos
            espera = int(janela - (agora - usos[0])) + 1
            raise ErroDeNegocio(mensagem, 429, extra={"aguarde_segundos": espera},
                                cabecalhos={"Retry-After": str(espera)})
        usos.append(agora)
        _registros[(grupo, chave)] = usos


def limpar(grupo=None):
    with _trava:
        if grupo is None:
            _registros.clear()
        else:
            for chave in [c for c in _registros if c[0] == grupo]:
                del _registros[chave]
