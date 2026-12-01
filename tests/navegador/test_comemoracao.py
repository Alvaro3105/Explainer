"""Comemoração da missão: carimbo PERFEITO com os pontos certos, pular, movimento reduzido e sons desligados."""
import time

import pytest

pytest.importorskip("playwright.sync_api", reason="Playwright não instalado: pip install playwright")

from tests.navegador.test_fluxo_do_aluno import (  # noqa: E402,F401 - fixtures reaproveitadas
    esperar_questao_aberta, gabarito, navegador, servidor,
)
from tests.navegador.test_quantidade_questoes import cadastrar_e_gerar  # noqa: E402

# Conta quantos AudioContext a página cria (para provar que "sons desligados" não cria nenhum).
ESPIAO_DE_AUDIO = """
(() => {
  window.__audiosCriados = 0;
  const Original = window.AudioContext || window.webkitAudioContext;
  if (!Original) return;
  class Espiao extends Original { constructor(...a) { super(...a); window.__audiosCriados += 1; } }
  window.AudioContext = Espiao;
  window.webkitAudioContext = Espiao;
})();
"""


def esperar(condicao, limite=3.0):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.05)
    return False


def nova_pagina(navegador, **extras):
    contexto = navegador.new_context(viewport={"width": 1366, "height": 800}, locale="pt-BR", **extras)
    contexto.add_init_script(ESPIAO_DE_AUDIO)
    return contexto, contexto.new_page()


def preferir(pg, valores):
    """Salva as preferências na conta e aplica na página aberta."""
    pg.evaluate("""async (v) => {
        await fetch('/api/learning/preferences', {method: 'PATCH', credentials: 'same-origin',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify(v)});
        window.ExplAIner.preferencias.aplicar(v);
    }""", valores)


def responder_fase(pg, banco, quantidade=5, acertar=True):
    with pg.expect_response(lambda r: r.url.endswith("/complete")) as conclusao:
        for numero in range(1, quantidade + 1):
            esperar_questao_aberta(pg, numero, quantidade)
            certa = gabarito(banco, pg.inner_text("#titulo-questao-quiz").strip())
            letra = certa if acertar else next(x for x in "ABCD" if x != certa)
            pg.click(f'.opcao-resposta[data-resposta="{letra}"]')
            pg.click("#proxima-questao")
            pg.wait_for_selector("#retorno-resposta:not([hidden])", timeout=5000)
            if pg.is_visible("#continuar-acerto"):
                pg.click("#continuar-acerto")
            elif pg.is_visible("#continuar-explicacao"):
                pg.click("#continuar-explicacao")
    pg.wait_for_selector("#resultado-quiz:not([hidden])", timeout=15000)
    return conclusao.value.json()


def test_fase_perfeita_carimba_e_mostra_os_pontos_do_servidor(servidor, navegador):
    base, banco = servidor
    contexto, pg = nova_pagina(navegador)
    cadastrar_e_gerar(pg, base, "Festa1", "festa1@exemplo.com", 5)
    preferir(pg, {"sons": True, "volume": "baixo", "movimento": "completo"})
    resultado = responder_fase(pg, banco)
    assert resultado["desempenho"] == "perfeito"
    pg.wait_for_selector("#resultado-quiz .carimbo-perfeito", timeout=3000)
    assert pg.inner_text("#resultado-quiz .carimbo-perfeito").strip() == "PERFEITO!"
    assert pg.inner_text("#pontos-resultado").strip() == f"+{resultado['pontos_ganhos']}"
    assert esperar(lambda: pg.evaluate("() => document.querySelectorAll('.peca-confete').length") > 0)
    assert pg.evaluate("() => window.__audiosCriados") >= 1
    assert esperar(lambda: "Perfeito" in pg.evaluate("() => document.getElementById('anuncio-comemoracao')?.textContent || ''"))
    contexto.close()


def test_pular_libera_os_botoes_na_hora(servidor, navegador):
    base, banco = servidor
    contexto, pg = nova_pagina(navegador)
    cadastrar_e_gerar(pg, base, "Festa2", "festa2@exemplo.com", 5)
    preferir(pg, {"movimento": "completo"})
    responder_fase(pg, banco)
    pg.keyboard.press("Escape")
    time.sleep(0.1)
    assert not pg.evaluate("() => document.getElementById('resultado-quiz').classList.contains('comemorando')")
    assert pg.is_enabled("#proximo-desafio")
    assert pg.is_enabled("#finalizar-quiz")
    assert pg.is_visible("#resultado-quiz"), "o Esc deve só pular a festa, sem fechar o resultado"
    contexto.close()


def test_botoes_travados_no_maximo_600ms(servidor, navegador):
    base, banco = servidor
    contexto, pg = nova_pagina(navegador)
    cadastrar_e_gerar(pg, base, "Festa3", "festa3@exemplo.com", 5)
    preferir(pg, {"movimento": "completo"})
    responder_fase(pg, banco)
    time.sleep(0.75)
    assert pg.is_enabled("#proximo-desafio")
    contexto.close()


def test_movimento_reduzido_e_sons_desligados(servidor, navegador):
    base, banco = servidor
    contexto, pg = nova_pagina(navegador, reduced_motion="reduce")
    cadastrar_e_gerar(pg, base, "Festa4", "festa4@exemplo.com", 5)
    preferir(pg, {"sons": False, "voz_comemoracao": False, "movimento": "reduzido"})
    responder_fase(pg, banco)
    time.sleep(1.5)
    assert pg.evaluate("() => document.querySelectorAll('.peca-confete').length") == 0
    assert pg.evaluate("() => window.__audiosCriados") == 0
    # O carimbo continua (sem animação), e os botões já estão livres.
    assert pg.is_visible("#resultado-quiz .carimbo-perfeito")
    assert pg.is_enabled("#proximo-desafio")
    contexto.close()
