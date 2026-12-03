"""Cache dos arquivos do site: .js e .css versionados pela impressão digital, imagens e fontes por tempo limitado."""
import os
import re
import tempfile
import time
import unittest
from pathlib import Path

from tests.test_api import app_module

VERSAO = re.compile(r'src="estudar\.js\?v=([0-9a-f]{12})"')


class TestCacheDosArquivos(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_pagina_principal_leva_versao_em_cada_script_e_estilo(self):
        resposta = self.client.get("/")
        self.assertEqual(200, resposta.status_code)
        html = resposta.get_data(as_text=True)
        self.assertRegex(html, VERSAO)
        self.assertRegex(html, r'href="estudar\.css\?v=[0-9a-f]{12}"')
        self.assertRegex(html, r'src="minijogo/jogo\.js\?v=[0-9a-f]{12}"')
        self.assertNotRegex(html, r'src="[^"?]+\.js"')  # nenhum script local ficou sem versão
        self.assertEqual("no-cache", resposta.headers["Cache-Control"])
        self.assertIn("default-src 'self'", resposta.headers["Content-Security-Policy"])

    def test_pagina_sem_mudanca_responde_304(self):
        etag = self.client.get("/").headers["ETag"]
        self.assertEqual(304, self.client.get("/", headers={"If-None-Match": etag}).status_code)

    def test_arquivo_versionado_fica_guardado_por_um_ano(self):
        versao = VERSAO.search(self.client.get("/").get_data(as_text=True)).group(1)
        resposta = self.client.get(f"/estudar.js?v={versao}")
        self.assertEqual(200, resposta.status_code)
        self.assertEqual("public, max-age=31536000, immutable", resposta.headers["Cache-Control"])
        resposta.close()

    def test_arquivo_sem_versao_continua_sem_cache(self):
        resposta = self.client.get("/estudar.js")
        self.assertNotIn("max-age", resposta.headers.get("Cache-Control", ""))
        resposta.close()

    def test_imagens_e_fontes_tem_cache_limitado(self):
        for caminho, esperado in (("/assets/favicon.png", "public, max-age=86400"),
                                  ("/vendor/fonts/montserrat-latin-700-normal.woff2", "public, max-age=2592000")):
            with self.subTest(caminho=caminho):
                resposta = self.client.get(caminho)
                self.assertEqual(200, resposta.status_code)
                self.assertEqual(esperado, resposta.headers["Cache-Control"])
                resposta.close()

    def test_versao_muda_quando_o_arquivo_muda(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "p.html").write_text('<script src="a.js"></script><script src="https://x.com/b.js"></script>',
                                             encoding="utf-8")
            Path(pasta, "a.js").write_text("console.log(1)", encoding="utf-8")
            primeira = app_module.pagina_com_versoes(pasta, "p.html")
            self.assertIn('src="https://x.com/b.js"', primeira)  # endereço externo não muda
            time.sleep(0.05)
            Path(pasta, "a.js").write_text("console.log(2)", encoding="utf-8")
            os.utime(Path(pasta, "a.js"), ns=(time.time_ns(), time.time_ns() + 10**9))
            segunda = app_module.pagina_com_versoes(pasta, "p.html")
            self.assertNotEqual(primeira, segunda)
            app_module._paginas_versionadas.pop("p.html", None)

    def test_referencia_fora_da_pasta_nao_e_versionada(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "q.html").write_text('<script src="../fora.js"></script>', encoding="utf-8")
            self.assertEqual('<script src="../fora.js"></script>', app_module.pagina_com_versoes(pasta, "q.html"))
            app_module._paginas_versionadas.pop("q.html", None)


if __name__ == "__main__":
    unittest.main()
