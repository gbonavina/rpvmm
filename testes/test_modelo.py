"""Testes das decisões que mudaram a elegibilidade e os denominadores."""

import sys
import tempfile
import types
import unittest
from pathlib import Path

import pandas as pd

# Os testes de regras e dados também rodam sem o CBC instalado. O teste da
# otimização completa deve ser feito no ambiente do projeto com PuLP.
sys.modules.setdefault("pulp", types.ModuleType("pulp"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.otimizacao_capes import (  # noqa: E402
    Artigo, Instancia, Titulado, associar_candidatos, carregar_docentes,
    painel_anual_241,
)


class Regras2025a2028(unittest.TestCase):
    def test_docente_sem_artigo_conta_e_ano_em_branco_falha(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "docentes.csv"
            arquivo.write_text("docente,anos\nPessoa A,2025;2026\nPessoa B,2026\n", encoding="utf-8")
            lista = carregar_docentes(arquivo, ["Pessoa A"], 2025, 2026)
            self.assertEqual(len(lista), 2)
            self.assertEqual(sum(map(len, lista.values())), 3)
            arquivo.write_text("docente,anos\nPessoa A,\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                carregar_docentes(arquivo, ["Pessoa A"], 2025, 2026)

    def test_similaridade_de_dissertacao_nao_valida_tese(self):
        titulado = Titulado("Pessoa A", "tese", "Orientador A", 2025)
        tabela = pd.DataFrame([{"aluno": "Pessoa A", "doi": "10.1/x", "primeiro_autor": 1}])
        associar_candidatos([titulado], tabela, {("pessoa a", "10.1/x", "dissertacao"): 0.9})
        self.assertEqual(titulado.candidatos, [("10.1/x", None)])
        artigo = Artigo("10.1/x", "Artigo", 2025, 1.0, 95, "Revista")
        instancia = Instancia({artigo.doi: artigo}, {"docente a": [2025]}, [titulado], 2025, 2025, 0.4, 3.0)
        self.assertEqual(instancia.pares_213(), [])

    def test_previa_nao_usa_publicacao_futura(self):
        titulado = Titulado("Pessoa A", "tese", "Orientador A", 2025, [("10.1/x", 0.8)])
        artigo = Artigo("10.1/x", "Artigo", 2027, 1.0, 95, "Revista")
        instancia = Instancia({artigo.doi: artigo}, {"docente a": [2025]}, [titulado], 2025, 2026, 0.4, 3.0)
        self.assertEqual(instancia.pares_213(), [])

    def test_ano_sem_publicacao_tem_indice_zero(self):
        instancia = Instancia({}, {"docente a": [2025, 2026]}, [], 2025, 2026, 0.4, 3.0)
        painel = painel_anual_241(instancia)
        self.assertEqual(painel["indice_2_4_1_ano_0_a_100"].tolist(), [0, 0])
        self.assertEqual(painel["vagas_anuais"].tolist(), [1, 1])


if __name__ == "__main__":
    unittest.main()
