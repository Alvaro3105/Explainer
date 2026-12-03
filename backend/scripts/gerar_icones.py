"""Gera a versão enxuta do Font Awesome usada pela plataforma: só os ícones que o código usa.

O pacote completo (CSS de 73 KB e fontes de 237 KB) tem cerca de 1.900 ícones; a plataforma
usa poucas dezenas. Este script procura os nomes `fa-...` no frontend e no backend e gera:

    frontend/vendor/fontawesome/css/icones.min.css
    frontend/vendor/fontawesome/webfonts/icones-solid-900.woff2
    frontend/vendor/fontawesome/webfonts/icones-regular-400.woff2

Rode de novo sempre que usar um ícone novo (o teste tests/test_icones.py avisa quando falta):

    pip install fonttools brotli
    python backend/scripts/gerar_icones.py
"""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "frontend"
PASTA_FA = FRONTEND / "vendor" / "fontawesome"
CSS_COMPLETO = PASTA_FA / "css" / "all.min.css"
CSS_ENXUTO = PASTA_FA / "css" / "icones.min.css"
FONTES = {  # fonte completa -> fonte enxuta
    "fa-solid-900.woff2": "icones-solid-900.woff2",
    "fa-regular-400.woff2": "icones-regular-400.woff2",
}
NOME_DE_ICONE = re.compile(r"fa-[a-z0-9]+(?:-[a-z0-9]+)*")
DEFINICAO = re.compile(r'^([^{@]+)\{--fa:"(\\[0-9a-f]+|[^"]*)"\}$')
FONTE_GRATIS_7 = '@font-face{font-family:"Font Awesome 7 Free"'


def arquivos_do_projeto():
    for pasta, padroes in ((FRONTEND, ("*.html", "*.js")), (RAIZ / "backend", ("*.py",))):
        for padrao in padroes:
            for arquivo in pasta.rglob(padrao):
                if "vendor" not in arquivo.parts and arquivo.name != Path(__file__).name:
                    yield arquivo


def nomes_usados():
    nomes = set()
    for arquivo in arquivos_do_projeto():
        nomes.update(NOME_DE_ICONE.findall(arquivo.read_text(encoding="utf-8", errors="ignore")))
    return nomes


def regras(css):
    """Divide o CSS em regras de nível superior (inclusive @media, @keyframes e @font-face)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    saida, profundidade, inicio = [], 0, 0
    for posicao, caractere in enumerate(css):
        if caractere == "{":
            profundidade += 1
        elif caractere == "}":
            profundidade -= 1
            if profundidade == 0:
                saida.append(css[inicio:posicao + 1].strip())
                inicio = posicao + 1
    return saida


def montar_css(usados):
    """Mantém as regras gerais, só as definições dos ícones usados e só as fontes Free 7."""
    css, pontos = [], set()
    for regra in regras(CSS_COMPLETO.read_text(encoding="utf-8")):
        definicao = DEFINICAO.match(regra)
        if definicao:
            seletores = [s for s in definicao.group(1).split(",") if s.strip().lstrip(".") in usados]
            if seletores:
                css.append(f'{",".join(seletores)}{{--fa:"{definicao.group(2)}"}}')
                codigo = definicao.group(2)
                if codigo.startswith("\\"):
                    pontos.add(int(codigo[1:], 16))
            continue
        if regra.startswith("@font-face"):
            if not regra.startswith(FONTE_GRATIS_7):
                continue  # Brands, compatibilidade v4/v5: a plataforma não usa
            for completa, enxuta in FONTES.items():
                regra = regra.replace(completa, enxuta)
        css.append(regra)
    cabecalho = ("/* Font Awesome Free 7.0.1 (fontawesome.com, licenças em ../LICENSE.txt): "
                 "subconjunto gerado por backend/scripts/gerar_icones.py */\n")
    return cabecalho + "".join(css) + "\n", pontos


def gerar_fontes(pontos):
    from fontTools import subset

    for completa, enxuta in FONTES.items():
        opcoes = subset.Options()
        opcoes.flavor = "woff2"
        opcoes.layout_features = ["*"]
        opcoes.name_IDs = ["*"]
        opcoes.notdef_outline = True
        fonte = subset.load_font(str(PASTA_FA / "webfonts" / completa), opcoes)
        subconjunto = subset.Subsetter(opcoes)
        subconjunto.populate(unicodes=sorted(pontos))
        subconjunto.subset(fonte)
        subset.save_font(fonte, str(PASTA_FA / "webfonts" / enxuta), opcoes)


def main():
    usados = nomes_usados()
    css, pontos = montar_css(usados)
    CSS_ENXUTO.write_text(css, encoding="utf-8", newline="\n")
    gerar_fontes(pontos)
    print(f"{len(pontos)} ícones, CSS com {len(css) / 1024:.1f} KB")
    for enxuta in FONTES.values():
        print(f"  {enxuta}: {(PASTA_FA / 'webfonts' / enxuta).stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    sys.exit(main())
