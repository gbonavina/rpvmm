"""Mantém só coautores que eram discentes ou egressos do próprio Programa.

Regra (fichas Eng III): o artigo precisa ter coautoria com discente ou egresso
do Programa. Exclui-se quem só aparece como aluno especial e artigos
publicados antes do primeiro ingresso do aluno no Programa.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.similaridade_teses import chave_nome


def filtrar_discentes_programa(alunos_artigos: pd.DataFrame, alunos_csv: Path,
                               log=print) -> pd.DataFrame:
    cadastro = pd.read_csv(alunos_csv)
    cadastro = cadastro[cadastro["Tipo"].astype(str).str.strip().str.casefold().eq("regular")]
    ingresso = (cadastro.assign(k=cadastro["Name"].map(chave_nome),
                                ano=pd.to_numeric(cadastro["Entrada"].astype(str).str[:4], errors="coerce"))
                .groupby("k")["ano"].min())
    chave = alunos_artigos["aluno"].map(chave_nome)
    ano_pub = pd.to_numeric(alunos_artigos["ano_publicacao_scopus"], errors="coerce")
    entrada = chave.map(ingresso)
    manter = chave.isin(ingresso.index) & ~(ano_pub < entrada)
    removidos = alunos_artigos.loc[~manter & alunos_artigos["aluno"].ne("aluno"), ["aluno", "doi"]].drop_duplicates()
    if len(removidos):
        log(f"Coautores fora do Programa (especial, não cadastrado ou artigo anterior ao ingresso): "
            f"{len(removidos)} registro(s) removido(s): " + "; ".join(f"{a} ({d})" for a, d in removidos.values))
    return alunos_artigos[manter].copy()
