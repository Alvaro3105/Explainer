"""Recursos novos num navegador de verdade: atalhos de teclado, tempos padrão do retorno (1,3 s e 7,6 s),
pausa da explicação, modo manual, preferências salvas na conta, ranking da semana, revisão inteligente
e comemoração de conquista. Opcional como o test_fluxo_do_aluno (pulado sem Playwright ou navegador)."""
import sqlite3
import time

import pytest

pytest.importorskip("playwright.sync_api", reason="Playwright não instalado: pip install playwright")

from tests.navegador.test_fluxo_do_aluno import (  # noqa: E402,F401 - fixtures reaproveitadas
    SENHA, cadastrar_e_gerar_desafio, esperar_questao_aberta, gabarito, navegador, servidor,
)

TECLA = {"A": "1", "B": "2", "C": "3", "D": "4"}


def abrir_pagina(navegador, problemas):
    contexto = navegador.new_context(viewport={"width": 1366, "height": 800}, locale="pt-BR")
    pg = contexto.new_page()
    pg.on("pageerror", lambda erro: problemas.append(f"erro de JavaScript: {erro}"))
    pg.on("console", lambda m: problemas.append(f"console: {m.text}") if m.type == "error" and "401" not in m.text else None)
    return contexto, pg


def letra_da_questao(pg, banco):
    return gabarito(banco, pg.inner_text("#titulo-questao-quiz").strip())


def test_teclado_e_tempos_padrao(servidor, navegador):
    base, banco = servidor
    problemas = []
    contexto, pg = abrir_pagina(navegador, problemas)
    cadastrar_e_gerar_desafio(pg, base, "Teclas", "teclas@exemplo.com")
    esperar_questao_aberta(pg, 1, 5)
    # Acerto pelo teclado: 1-4 escolhe, Enter envia. Explicação curta: segue sozinho em ~1,3 s.
    pg.keyboard.press(TECLA[letra_da_questao(pg, banco)])
    inicio = time.monotonic()
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#retorno-resposta:not([hidden])", timeout=5000)
    esperar_questao_aberta(pg, 2, 5)
    duracao_acerto = time.monotonic() - inicio
    assert 1.2 <= duracao_acerto <= 4.0, duracao_acerto
    # Erro: a explicação fica 7,6 s na tela, sem tocar em nada.
    certa = letra_da_questao(pg, banco)
    errada = next(x for x in "ABCD" if x != certa)
    pg.keyboard.press(TECLA[errada])
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#janela-explicacao:not([hidden])", timeout=5000)
    pg.mouse.move(2, 2)  # fora do cartão: passar o mouse em cima pausaria a contagem
    aberta = time.monotonic()
    pg.wait_for_selector("#janela-explicacao", state="hidden", timeout=15000)
    duracao_erro = time.monotonic() - aberta
    assert 7.3 <= duracao_erro <= 9.5, duracao_erro
    assert not problemas, problemas
    contexto.close()


def test_pausa_continuar_agora_e_modo_manual(servidor, navegador):
    base, banco = servidor
    problemas = []
    contexto, pg = abrir_pagina(navegador, problemas)
    cadastrar_e_gerar_desafio(pg, base, "Pausa", "pausa@exemplo.com")
    esperar_questao_aberta(pg, 1, 5)
    certa = letra_da_questao(pg, banco)
    pg.click(f'.opcao-resposta[data-resposta="{next(x for x in "ABCD" if x != certa)}"]')
    pg.click("#proxima-questao")
    pg.wait_for_selector("#janela-explicacao:not([hidden])", timeout=5000)
    pg.click("#pausar-explicacao")
    pg.mouse.move(2, 2)
    antes = pg.inner_text("#segundos-explicacao")
    time.sleep(2.2)
    assert pg.inner_text("#segundos-explicacao") == antes, "a pausa não segurou a contagem"
    assert pg.is_visible("#janela-explicacao")
    pg.click("#continuar-explicacao")
    esperar_questao_aberta(pg, 2, 5)
    # Modo manual: nada avança sozinho.
    pg.evaluate("() => ExplAIner.preferencias.aplicar({ tempo_explicacao: 'manual' })")
    certa = letra_da_questao(pg, banco)
    pg.click(f'.opcao-resposta[data-resposta="{next(x for x in "ABCD" if x != certa)}"]')
    pg.click("#proxima-questao")
    pg.wait_for_selector("#janela-explicacao:not([hidden])", timeout=5000)
    assert not pg.is_visible("#progresso-tempo-explicacao")
    time.sleep(9)
    assert pg.is_visible("#janela-explicacao"), "o modo manual avançou sozinho"
    pg.click("#continuar-explicacao")
    esperar_questao_aberta(pg, 3, 5)
    # Acerto no modo manual: aparece "Continuar" e espera o aluno.
    pg.click(f'.opcao-resposta[data-resposta="{letra_da_questao(pg, banco)}"]')
    pg.click("#proxima-questao")
    pg.wait_for_selector("#continuar-acerto:not([hidden])", timeout=5000)
    time.sleep(2)
    assert pg.inner_text("#contador-quiz").strip() == "Questão 3 de 5"
    pg.keyboard.press("Enter")
    esperar_questao_aberta(pg, 4, 5)
    assert not problemas, problemas
    contexto.close()


def test_preferencias_ranking_revisao_e_conquista(servidor, navegador):
    base, banco = servidor
    problemas = []
    contexto, pg = abrir_pagina(navegador, problemas)
    cadastrar_e_gerar_desafio(pg, base, "Geral", "geral@exemplo.com")
    for numero in range(1, 6):
        esperar_questao_aberta(pg, numero, 5)
        certa = letra_da_questao(pg, banco)
        letra = certa if numero != 2 else next(x for x in "ABCD" if x != certa)
        pg.click(f'.opcao-resposta[data-resposta="{letra}"]')
        pg.click("#proxima-questao")
        if numero == 2:
            pg.wait_for_selector("#janela-explicacao:not([hidden])", timeout=5000)
            pg.click("#continuar-explicacao")
    pg.wait_for_selector("#resultado-quiz:not([hidden])", timeout=15000)
    pg.wait_for_selector("#detalhe-xp-resultado:not([hidden])", timeout=5000)
    # A conquista "Primeira decolagem" aparece depois do elogio da fase.
    pg.wait_for_selector("#janela-conquista:not([hidden])", timeout=15000)
    assert "Primeira decolagem" in pg.inner_text("#titulo-conquista") or "Mira" in pg.inner_text("#titulo-conquista")
    while pg.is_visible("#janela-conquista"):
        pg.click("#fechar-conquista")
        time.sleep(0.5)
    pg.click("#finalizar-quiz")
    pg.click("#fechar-mapa-rodape")

    # Preferências: salvas na conta e lidas de outro navegador.
    pg.click("#abrir-config")
    pg.click('[data-preferencia="meta_diaria_questoes"] [data-valor="20"]')
    time.sleep(1)
    outro = navegador.new_context()
    pg2 = outro.new_page()
    pg2.goto(base + "/")
    pg2.wait_for_selector("#tela-acesso:not([hidden])")
    pg2.fill("#formulario-login input[name=email]", "geral@exemplo.com")
    pg2.fill("#formulario-login input[name=senha]", SENHA)
    pg2.click("#formulario-login button[type=submit]")
    pg2.wait_for_selector("#estrutura-app:not([hidden])")
    pg2.click("#abrir-config")
    pg2.wait_for_selector('[data-preferencia="meta_diaria_questoes"] [data-valor="20"].ativo', timeout=5000)
    outro.close()
    pg.click("#fechar-config")

    # Ranking: Geral | Esta semana.
    pg.click('.item-nav[data-visao="ranking"]')
    pg.click('#visao-ranking [data-periodo="semana"]')
    pg.wait_for_selector("#visao-ranking .reinicio-ranking:not([hidden])", timeout=5000)
    assert "Geral" in pg.inner_text("#visao-ranking .segmentado-ranking")

    # Revisão inteligente: a questão errada fica para amanhã; aqui o banco é adiantado.
    conexao = sqlite3.connect(str(banco))
    conexao.execute("UPDATE revisao_item SET proxima_em = date('now', '-3 hours')")
    conexao.commit()
    conexao.close()
    pg.click('.item-nav[data-visao="estudo"]')
    pg.reload()
    pg.wait_for_selector("#abrir-revisao-hoje:not([hidden])", timeout=10000)
    pg.click("#abrir-revisao-hoje")
    pg.wait_for_selector("#janela-revisao:not([hidden])")
    letra = gabarito(banco, pg.inner_text("#enunciado-revisao").strip())
    pg.keyboard.press(TECLA[letra])
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#retorno-revisao:not([hidden])", timeout=5000)
    assert "caixa 2" in pg.inner_text("#caixa-retorno-revisao")
    pg.click("#enviar-revisao")
    pg.wait_for_selector("#resultado-revisao:not([hidden])")
    assert "subiu" in pg.inner_text("#texto-resultado-revisao")
    while pg.is_visible("#janela-conquista"):
        pg.click("#fechar-conquista")
        time.sleep(0.5)
    pg.click("#concluir-revisao")
    assert not problemas, problemas
    contexto.close()
