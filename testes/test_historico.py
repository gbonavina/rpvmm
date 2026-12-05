"""Casos pequenos que distinguem regras do período histórico."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.modelo_historico_2021_2024 import (  # noqa: E402
    Artigo, selecionar_docentes, selecionar_doutores, selecionar_indicacoes,
    Titulado,
)


class ModeloHistorico(unittest.TestCase):
    def test_coautoria_e_capacidade_docente(self):
        artigos = {
            "1": Artigo("1", 2021, "A1", 1.5, "A", {"professora"}),
            "2": Artigo("2", 2021, "A1", 1.5, "B", {"professora"}),
        }
        docentes = {"professora": [2021, 2022]}
        lista, amostra = selecionar_docentes(artigos, docentes, 2021, 2022,
                                            dois_alunos={"1"})
        self.assertEqual((len(lista), amostra), (1, 1))
        self.assertEqual(lista[0][0].doi, "1")

    def test_indicacoes_sem_repetir_titulado_ou_doi(self):
        d1 = Titulado("Doutor A", "tese", "o", 2022)
        d2 = Titulado("Doutor B", "tese", "o", 2022)
        a = Artigo("1", 2022, "A1", 1.5, "A")
        b = Artigo("2", 2022, "A2", 0.3, "B")
        lista = selecionar_indicacoes([(d1, a), (d1, b), (d2, a)])
        self.assertEqual(len(lista), 2)
        self.assertEqual({x.doi for _, x in lista}, {"1", "2"})

    def test_minimo_de_dez_no_denominador_discente(self):
        d = Titulado("Doutora", "tese", "o", 2023)
        a = Artigo("1", 2023, "A1", 0.0, "A")
        escolhidos, denominador = selecionar_doutores([(d, a)], 1)
        self.assertEqual(len(escolhidos), 1)
        self.assertEqual(denominador, 10)

    def test_qualis_c_evento_e_np_no_subitem_213(self):
        c = Artigo("c", 2022, "C", 0.0, "C")
        evento = Artigo("e", 2022, "", 0.0, "Evento", tipo_documento="evento")
        np_artigo = Artigo("n", 2022, "NP", 0.0, "NP")
        sem_dado = Artigo("s", 2022, "", 0.0, "Sem Qualis verificado")
        self.assertEqual([a.pontos_qualis_213 for a in (c, evento, np_artigo, sem_dado)],
                         [0.10, 0.10, 0.0, 0.0])

    def test_indicacao_pode_aproveitar_evento_com_peso_010(self):
        t = Titulado("Mestre", "dissertacao", "o", 2023)
        evento = Artigo("e", 2023, "", 0.0, "Evento", tipo_documento="evento")
        self.assertEqual(selecionar_indicacoes([(t, evento)])[0][1].pontos_qualis_213, 0.10)


if __name__ == "__main__":
    unittest.main()
