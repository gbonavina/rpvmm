"""Contrato de integração entre modelos isolados e a interface do RPVM."""

from __future__ import annotations

import json
from pathlib import Path

MODELOS = {
    "eng3_2025_2028": {
        "rotulo": "Regras 2025–2028 (vigentes)",
        "script": "src/otimizacao_capes.py",
        "indicador_docente": "2.4.1",
        "descricao_anual": "Percentil/CiteScore/JIF e FWCI, amostra de 60%",
    },
    "eng3_2021_2024": {
        "rotulo": "Regras 2021–2024 (históricas)",
        "script": "src/modelo_historico_2021_2024.py",
        "indicador_docente": "2.4.2",
        "descricao_anual": "Qualis, amostra de 50%",
    },
}


def ler_resultado(pasta: str | Path, modelo_id: str) -> dict:
    """Lê o mesmo contrato JSON em ambos os modelos, recusando troca de ciclos."""
    if modelo_id not in MODELOS:
        raise ValueError(f"Modelo desconhecido: {modelo_id}")
    resumo = json.loads((Path(pasta) / "resumo_modelo.json").read_text(encoding="utf-8"))
    if resumo.get("modelo_id") != modelo_id:
        raise ValueError("O resultado selecionado pertence a outro conjunto de regras")
    return resumo
