"""A tela do item 2.1 não transforma ausências em zeros ou nota geral."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app_capes.relatorio_21 import formatar_relatorio_21


class Relatorio21(unittest.TestCase):
    def test_historico_mostra_apenas_21_e_componentes(self):
        resumo = {"modelo_id": "eng3_2021_2024", "regras": "2021–2024",
                  "indicadores": {"2.1.3": .58475, "2.2.1": .4, "2.4.2": .6},
                  "componentes_2_1_3": {"qualis": .5875, "fwci": .582},
                  "contagens": {"indicacoes": 9, "vagas_indicacoes": 10}}
        texto = formatar_relatorio_21(resumo)
        self.assertIn("2.1.3", texto)
        self.assertIn("Nota estimada pela escala de 2021–2024: 5.85/10", texto)
        self.assertIn("Qualis: 5.88/10", texto)
        self.assertIn("9/10", texto)
        self.assertIn("Não avaliado", texto)
        self.assertNotIn("2.2.1", texto)
        self.assertNotIn("2.4.2", texto)
        self.assertNotIn("quesito 2:", texto)

    def test_atual_d_nao_virar_nota_do_211(self):
        resumo = {"modelo_id": "eng3_2025_2028", "regras": "2025–2028",
                  "indicadores": {"2.1.3": .4436, "2.1.1_D": .8}}
        texto = formatar_relatorio_21(resumo)
        self.assertIn("Indicador da ficha 2025–2028: 0.4436 (0–1)", texto)
        self.assertIn("Equivalente visual: 4.44/10; não é nota CAPES", texto)
        self.assertIn("D sozinho não representa a nota", texto)

    def test_fwci_sem_componente_veiculo(self):
        texto = formatar_relatorio_21({"modelo_id": "eng3_2025_2028",
                                       "indicadores": {"2.1.3": 0.5},
                                       "componentes_2_1_3": {"fwci": 0.6}})
        self.assertIn("FWCI: 0.60/1", texto)


if __name__ == "__main__":
    unittest.main()
