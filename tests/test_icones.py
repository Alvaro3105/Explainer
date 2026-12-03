"""O Font Awesome enxuto (backend/scripts/gerar_icones.py) precisa ter todo ícone que o código usa."""
import importlib.util
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("gerar_icones", RAIZ / "backend" / "scripts" / "gerar_icones.py")
gerar_icones = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gerar_icones)


def icones_definidos(css):
    nomes = {}
    for regra in gerar_icones.regras(css):
        definicao = gerar_icones.DEFINICAO.match(regra)
        if definicao:
            for seletor in definicao.group(1).split(","):
                nomes[seletor.strip().lstrip(".")] = definicao.group(2)
    return nomes


class TestIcones(unittest.TestCase):
    def test_pagina_usa_o_pacote_enxuto(self):
        html = (RAIZ / "frontend" / "estudar.html").read_text(encoding="utf-8")
        self.assertIn("vendor/fontawesome/css/icones.min.css", html)
        self.assertNotIn("all.min.css", html)

    def test_todo_icone_usado_esta_no_pacote_enxuto(self):
        completo = icones_definidos(gerar_icones.CSS_COMPLETO.read_text(encoding="utf-8"))
        enxuto = icones_definidos(gerar_icones.CSS_ENXUTO.read_text(encoding="utf-8"))
        faltando = sorted(n for n in gerar_icones.nomes_usados() if n in completo and n not in enxuto)
        self.assertEqual([], faltando, "Rode: python backend/scripts/gerar_icones.py")

    def test_fontes_enxutas_tem_os_desenhos(self):
        # O fontTools precisa do brotli para ler .woff2.
        if not (importlib.util.find_spec("fontTools") and importlib.util.find_spec("brotli")):
            self.skipTest("fonttools/brotli não instalados (pip install -r requirements-dev.txt)")
        from fontTools.ttLib import TTFont
        enxuto = icones_definidos(gerar_icones.CSS_ENXUTO.read_text(encoding="utf-8"))
        pontos = {int(c[1:], 16) for c in enxuto.values() if c.startswith("\\")}
        solida = TTFont(str(gerar_icones.PASTA_FA / "webfonts" / "icones-solid-900.woff2"))
        self.assertEqual(set(), pontos - set(solida.getBestCmap()))
        regular = TTFont(str(gerar_icones.PASTA_FA / "webfonts" / "icones-regular-400.woff2"))
        self.assertIn(int(enxuto["fa-flag"][1:], 16), regular.getBestCmap())


if __name__ == "__main__":
    unittest.main()
