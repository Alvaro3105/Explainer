"""Catálogo ampliado: ordem das matérias, matérias técnicas e pedido à IA para o público técnico."""
from unittest import mock
from urllib.parse import quote

from tests.test_api import app_module
from tests.test_catalogo import BaseCatalogo


class TestOrdemDoCatalogo(BaseCatalogo):

    def lista(self, busca="", limite=50):
        url = f"/api/learning/catalog?limite={limite}" + (f"&q={quote(busca)}" if busca else "")
        resposta = self.client.get(url)
        self.assertEqual(200, resposta.status_code)
        return resposta.get_json()["materias"]

    def test_mais_comuns_primeiro(self):
        nomes = [m["nome"] for m in self.lista()]
        self.assertEqual(["Matemática", "Língua Portuguesa"], nomes[:2])
        self.assertEqual(39, len(nomes))

    def test_tecnicas_depois_da_base_comum(self):
        materias = self.lista()
        posicao = {m["nome"]: i for i, m in enumerate(materias)}
        base = [m for m in materias if m["grupo"] == "Base comum"]
        tecnicas = [m for m in materias if m["grupo"] == "Técnico em Informática"]
        self.assertGreaterEqual(len(tecnicas), 20)
        self.assertLess(max(posicao[m["nome"]] for m in base), min(posicao[m["nome"]] for m in tecnicas))
        self.assertEqual(sorted(m["ordem"] for m in materias), [m["ordem"] for m in materias])

    def test_busca_por_tecnologia(self):
        for busca, esperado in (("pyt", "Python"), ("python", "Python"), ("c#", "C#"), ("csharp", "C#"),
                                ("sql", "Banco de Dados e SQL"), ("git", "Git e Versionamento")):
            nomes = [m["nome"] for m in self.lista(busca, limite=8)]
            self.assertIn(esperado, nomes, busca)
            self.assertEqual(esperado, nomes[0], busca)

    def test_toda_materia_tem_temas_e_tecnicas_tem_subtemas(self):
        from services.aprendizado.catalogo_service import ler_catalogo
        for materia in ler_catalogo():
            self.assertGreaterEqual(len(materia["temas"]), 8, materia["nome"])
            self.assertTrue(materia["grupo"], materia["nome"])
            if materia["grupo"] != "Técnico em Informática":
                continue
            for tema in materia["temas"]:
                self.assertGreaterEqual(len(tema["subtemas"]), 2, f'{materia["nome"]} / {tema["nome"]}')

    def test_importar_de_novo_mantem_ordem_e_grupo(self):
        from services.aprendizado.catalogo_service import CatalogoService
        antes = [(m["nome"], m["ordem"], m["grupo"]) for m in self.lista()]
        with app_module.app.app_context():
            resumo = CatalogoService().importar()
        self.assertFalse(resumo.get("erros"))
        self.assertEqual(antes, [(m["nome"], m["ordem"], m["grupo"]) for m in self.lista()])


class TestPedidoParaPublicoTecnico(BaseCatalogo):

    QUESTOES = [{"enunciado": f"Questão {n}", "alternativas": {"A": "1", "B": "2", "C": "3", "D": "4"},
                 "alternativa_correta": "A", "explicacao": "Explicação."} for n in range(5)]

    def test_prompt_tecnico(self):
        from services.aprendizado.gerador_questoes import _montar_prompt
        texto = _montar_prompt("Python", "Listas", "Normal", 5, publico="tecnico")
        self.assertIn("curso técnico em Informática", texto)
        self.assertIn("```", texto)

    def test_prompt_comum_nao_muda(self):
        from services.aprendizado.gerador_questoes import _montar_prompt
        self.assertEqual(_montar_prompt("Matemática", "Frações", "Normal", 5),
                         _montar_prompt("Matemática", "Frações", "Normal", 5, publico=None))
        self.assertNotIn("curso técnico", _montar_prompt("Matemática", "Frações", "Normal", 5))

    def gerar_para(self, materia, email):
        self.registrar(email)
        tema = self.temas(materia)["temas"][0]
        with mock.patch("services.aprendizado.desafio_service.gerar_questoes", return_value=(self.QUESTOES, "ia")) as gerar:
            resposta = self.client.post("/api/learning/challenges", json={"id_tema": tema["id_tema"], "quantidade_questoes": 5})
        self.assertEqual(201, resposta.status_code, resposta.get_data(as_text=True))
        return gerar.call_args[1]

    def test_materia_tecnica_pede_publico_tecnico(self):
        self.assertEqual("tecnico", self.gerar_para("Python", "py@exemplo.com").get("publico"))

    def test_materia_comum_nao_manda_publico(self):
        self.assertNotIn("publico", self.gerar_para("Biologia", "bio@exemplo.com"))
