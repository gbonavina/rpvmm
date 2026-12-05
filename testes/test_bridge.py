"""Integração de caminhos e parâmetros sem abrir janela ou chamar solver."""

import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app_capes.modelos_bridge import arquivos_do_modelo, montar_comando


class IntegracaoApp(unittest.TestCase):
    def test_regras_selecionam_arquivos_e_flags_independentes(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            cadastro = raiz / "docentes.csv"
            cadastro.write_text("docente,anos\nNome,2021\n", encoding="utf-8")
            for ident in ("eng3_2021_2024", "eng3_2025_2028"):
                for entrada in arquivos_do_modelo(ident, raiz).values():
                    for arquivo in (entrada if isinstance(entrada, list) else [entrada]):
                        arquivo.parent.mkdir(parents=True, exist_ok=True)
                        arquivo.touch()
                comando = montar_comando(ident, cadastro, raiz / "saida", raiz=raiz)
                if ident == "eng3_2025_2028":
                    self.assertIn("--fwci-max", comando)
                    self.assertIn("--percentis", comando)
                    self.assertIn("otimizacao_capes.py", comando[1])
                else:
                    self.assertNotIn("--fwci-max", comando)
                    self.assertNotIn("--percentis", comando)
                    self.assertIn("modelo_historico_2021_2024.py", comando[1])


if __name__ == "__main__":
    unittest.main()
