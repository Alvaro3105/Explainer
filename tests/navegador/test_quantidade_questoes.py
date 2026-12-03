"""Escolheu N questões: a fase tem N, termina logo depois da N-ésima e nunca mostra a N+1."""
import time

import pytest

pytest.importorskip("playwright.sync_api", reason="Playwright não instalado: pip install playwright")

from tests.navegador.test_fluxo_do_aluno import (  # noqa: E402,F401 - fixtures reaproveitadas
    SENHA, esperar_questao_aberta, gabarito, navegador, servidor,
)


def cadastrar_e_gerar(pg, base, nick, email, quantidade):
    pg.goto(base + "/")
    pg.wait_for_selector("#tela-acesso:not([hidden])", timeout=15000)
    pg.click("#aba-acesso-cadastro")
    cadastro = "#formulario-cadastro"
    pg.fill(cadastro + " input[name=nome]", f"Aluno {nick}")
    pg.fill(cadastro + " input[name=nick]", nick)
    pg.fill(cadastro + " input[name=email]", email)
    pg.fill(cadastro + " input[name=senha]", SENHA)
    pg.check(cadastro + " input[name=aceite_termos]")
    pg.click(cadastro + " button[type=submit]")
    pg.wait_for_selector("#estrutura-app:not([hidden])", timeout=15000)
    pg.click("#entrada-materia")
    pg.type("#entrada-materia", "fis", delay=10)
    pg.wait_for_selector("#busca-materia [role=option]", timeout=8000)
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#entrada-tema:not([disabled])", timeout=8000)
    pg.click("#entrada-tema")
    pg.type("#entrada-tema", "sistema solar", delay=20)
    pg.wait_for_selector("#busca-tema [role=option]:has-text('Sistema Solar')", timeout=8000)
    pg.keyboard.press("Enter")
    pg.wait_for_function("() => document.querySelector('#entrada-tema').value === 'Sistema Solar'", timeout=8000)
    pg.click(f"label.cartao-escolha:has(input[name=quantidade][value='{quantidade}'])")
    pg.click("#botao-criar-desafio")
    pg.wait_for_selector("#tela-mapa-desafio:not([hidden])", timeout=20000)
    pg.wait_for_selector("#camada-gerando", state="hidden", timeout=10000)


@pytest.mark.parametrize("quantidade", [5, 10])
def test_fase_termina_exatamente_na_ultima_questao(servidor, navegador, quantidade):
    base, banco = servidor
    contexto = navegador.new_context(viewport={"width": 1366, "height": 800}, locale="pt-BR")
    pg = contexto.new_page()
    vistos = set()
    cadastrar_e_gerar(pg, base, f"Conta{quantidade}", f"conta{quantidade}@exemplo.com", quantidade)
    for numero in range(1, quantidade + 1):
        esperar_questao_aberta(pg, numero, quantidade)
        vistos.add(pg.inner_text("#contador-quiz").strip())
        certa = gabarito(banco, pg.inner_text("#titulo-questao-quiz").strip())
        pg.click(f'.opcao-resposta[data-resposta="{certa}"]')
        pg.click("#proxima-questao")
        pg.wait_for_selector("#retorno-resposta:not([hidden])", timeout=5000)
        if pg.is_visible("#continuar-acerto"):
            pg.click("#continuar-acerto")
    pg.wait_for_selector("#resultado-quiz:not([hidden])", timeout=15000)
    assert pg.inner_text("#resultado-corretas").strip() == f"{quantidade}/{quantidade}"
    assert f"Questão {quantidade + 1} de {quantidade}" not in vistos
    assert vistos == {f"Questão {n} de {quantidade}" for n in range(1, quantidade + 1)}
    time.sleep(0.5)
    assert pg.evaluate("() => document.querySelectorAll('.bolinha-mapa').length") == quantidade
    contexto.close()
