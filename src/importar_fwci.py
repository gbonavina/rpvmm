"""Preenche FWCI/percentil ausentes nas bases dos modelos a partir da
exportação da página "Consulta Rápida DOI" do app (.xlsx ou .csv).

Uso: python src/importar_fwci.py caminho/do/resultado.xlsx
Só preenche células vazias; valores já existentes não são alterados.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
BASES = [
    RAIZ / "resultados_2021_2024" / "alunos_artigos_2021_2024_final.csv",
    RAIZ / "RPVM_2026_10_05" / "outputs" / "alunos_artigos_scival_completo.csv",
    RAIZ / "RPVM_2026_10_05" / "data" / "artigos_docentes_2025.csv",
]


def main(arquivo: Path) -> None:
    novo = pd.read_excel(arquivo) if arquivo.suffix.lower() == ".xlsx" else pd.read_csv(arquivo, encoding="utf-8-sig")
    novo["doi"] = novo["doi"].astype(str).str.strip().str.lower()
    novo = novo.drop_duplicates("doi").set_index("doi")
    for base in BASES:
        df = pd.read_csv(base, encoding="utf-8-sig", dtype=str)
        chave = df["doi"].astype(str).str.strip().str.lower()
        total = 0
        for col in ("fwci", "percentil", "citations"):
            if col not in df.columns or col not in novo.columns:
                continue
            vazio = df[col].isna() | df[col].astype(str).str.strip().eq("")
            valor = chave.map(novo[col])
            preencher = vazio & valor.notna() & valor.astype(str).str.strip().ne("")
            df.loc[preencher, col] = valor[preencher].astype(str)
            total += int(preencher.sum())
        df.to_csv(base, index=False, encoding="utf-8-sig")
        print(f"{base.relative_to(RAIZ)}: {total} célula(s) preenchida(s)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
