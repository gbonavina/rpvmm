"""Preenche Qualis vazio de periódicos já coletados, pelo ISSN e depois pelo título.

Linhas vindas da coleta por perfil Scopus entraram sem passar por
`enriquecer_scopus.py`, por isso artigos em periódicos com estrato (ex.:
Reliability Engineering & System Safety, A1) apareciam sem Qualis. Eventos
(``tipo_documento == "evento"``) ficam como estão: o Qualis 2017–2020 classifica
periódicos, e o modelo dá a eles peso fixo de 0,10 no 2.1.3.

Uso: python src/completar_qualis.py [arquivos.csv ...] [--simular]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.transform import load_qualis, load_qualis_issn, qualis_de  # noqa: E402

# ISSN impresso que o Scopus devolve -> ISSN eletrônico usado no Qualis.
ISSN_ALTERNATIVO = {"19361963": "19361955"}  # ACM J. Data and Information Quality

PADRAO = [RAIZ / "resultados_2021_2024" / "alunos_artigos_2021_2024_final.csv",
          RAIZ / "resultados_2021_2024" / "artigos_docentes_2021_2024_enriquecido.csv"]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("arquivos", nargs="*", type=Path, default=PADRAO)
    p.add_argument("--simular", action="store_true")
    args = p.parse_args()
    por_titulo, por_issn = load_qualis(), load_qualis_issn()
    for arq in args.arquivos:
        tab = pd.read_csv(arq, encoding="utf-8-sig", dtype=str)
        vazio = tab["qualis"].isna() | tab["qualis"].str.strip().eq("")
        if "tipo_documento" in tab.columns:
            vazio &= ~tab["tipo_documento"].fillna("").str.casefold().eq("evento")
        achados = {}
        for i in tab.index[vazio]:
            issn = str(tab.at[i, "issn"]).replace("-", "") if "issn" in tab.columns and pd.notna(tab.at[i, "issn"]) else ""
            if issn in ISSN_ALTERNATIVO:
                tab.at[i, "issn"] = ISSN_ALTERNATIVO[issn]
            q = qualis_de(tab.at[i, "source"] if pd.notna(tab.at[i, "source"]) else "",
                          tab.at[i, "issn"] if "issn" in tab.columns and pd.notna(tab.at[i, "issn"]) else "",
                          por_titulo, por_issn)
            if q:
                tab.at[i, "qualis"] = q
                achados[tab.at[i, "doi"]] = (tab.at[i, "source"], q)
        for doi, (fonte, q) in achados.items():
            print(f"  {q:3} {doi}  {fonte}")
        resta = tab.loc[vazio & tab["qualis"].isna(), "source"].dropna().unique()
        print(f"{arq.name}: {len(achados)} DOIs com Qualis preenchido; {len(resta)} periódicos seguem sem estrato")
        if not args.simular and achados:
            tab.to_csv(arq, index=False, encoding="utf-8-sig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
