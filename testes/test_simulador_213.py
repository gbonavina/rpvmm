import unittest

import pandas as pd

from src.simulador_213 import otimizar, pontuar, problemas, trocar


def tabela():
    return pd.DataFrame([
        {"titulado": "A", "nivel": "tese", "orientador": "x", "doi": "d1", "pontos_veiculo": 1.0, "pontos_fwci": 0.5},
        {"titulado": "A", "nivel": "tese", "orientador": "x", "doi": "d2", "pontos_veiculo": 0.5, "pontos_fwci": 0.0},
        {"titulado": "B", "nivel": "dissertacao", "orientador": "x", "doi": "d3", "pontos_veiculo": 0.0, "pontos_fwci": 1.0},
    ])


class TestSimulador213(unittest.TestCase):
    def test_pontuar_divide_por_dez_vagas(self):
        r = pontuar(tabela().loc[[0, 2]])
        self.assertAlmostEqual(r["2.1.3"], 0.5 * (1.0 / 10) + 0.5 * (1.5 / 10))
        self.assertAlmostEqual(r["D"], 0.9)

    def test_trocar_substitui_artigo_do_mesmo_titulado(self):
        nova, msg = trocar([0, 2], tabela(), 1)
        self.assertEqual(msg, "")
        self.assertEqual(sorted(nova), [1, 2])

    def test_limite_de_dissertacoes(self):
        t = pd.DataFrame([{"titulado": str(i), "nivel": "dissertacao", "doi": f"d{i}"} for i in range(4)])
        self.assertTrue(problemas(t))
        self.assertEqual(problemas(t.iloc[:3]), [])

    def test_otimizar_respeita_limiar(self):
        t = tabela().assign(pontos=[0.75, 0.25, 0.5], similaridade=[0.3, 0.9, 0.9])
        self.assertEqual(sorted(otimizar(t, 0.4)), [1, 2])
        self.assertEqual(sorted(otimizar(t, 0.0)), [0, 2])

    def test_otimizar_ignora_pares_nao_admissiveis(self):
        t = tabela().assign(pontos=[0.75, 0.25, 0.5], similaridade=[0.9, 0.9, 0.9], admissivel=[False, True, True])
        self.assertEqual(sorted(otimizar(t, 0.4)), [1, 2])

    def test_titulados_sem_artigo_nao_conflitam(self):
        t = pd.DataFrame([{"titulado": "A", "nivel": "tese", "doi": ""},
                          {"titulado": "B", "nivel": "tese", "doi": ""}])
        self.assertEqual(problemas(t), [])


if __name__ == "__main__":
    unittest.main()
