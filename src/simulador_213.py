"""Simulador do item 2.1.3: recalcula a nota quando o usuário troca indicações.

Lê ``candidatos_2_1_3.csv`` (gerado pelos dois modelos) com todos os pares
titulado × artigo, inclusive os de similaridade baixa, eventos e titulados sem
artigo (``admissivel`` = falso: podem ser indicados para comparar com a lista
enviada, mas o otimizador não os escolhe). Cada par traz ``pontos_veiculo`` e ``pontos_fwci``
já na escala 0–1 da regra de origem, de modo que as duas fichas usam a mesma
conta: 2.1.3 = Σ (0,5·veículo + 0,5·FWCI) / vagas.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

VAGAS = 10
MAX_NIVEL = {"tese": 7, "dissertacao": 3}
COLUNAS = ["titulado", "nivel", "orientador", "doi", "artigo", "ano", "estrato", "fwci",
           "pontos_veiculo", "pontos_fwci", "pontos", "similaridade", "otimo", "elegivel", "admissivel"]


def carregar_candidatos(pasta: Path) -> pd.DataFrame:
    caminho = Path(pasta) / "candidatos_2_1_3.csv"
    if not caminho.is_file():
        raise FileNotFoundError(
            "Sem lista de candidatos do 2.1.3. Clique em 'Calcular regra selecionada' para gerá-la.")
    tabela = pd.read_csv(caminho, encoding="utf-8-sig")
    tabela["otimo"] = tabela["otimo"].astype(str).str.lower().eq("true")
    if "elegivel" not in tabela.columns:
        tabela["elegivel"] = True
    tabela["elegivel"] = tabela["elegivel"].astype(str).str.lower().eq("true")
    if "admissivel" not in tabela.columns:
        tabela["admissivel"] = True
    tabela["admissivel"] = tabela["admissivel"].astype(str).str.lower().eq("true")
    tabela["doi"] = tabela["doi"].fillna("").astype(str)
    for coluna in ("pontos_veiculo", "pontos_fwci", "pontos"):
        tabela[coluna] = pd.to_numeric(tabela[coluna], errors="coerce").fillna(0.0)
    return tabela.reset_index(drop=True)


def pontuar(selecao: pd.DataFrame, vagas: int = VAGAS) -> dict:
    """Índice 2.1.3 (0–1) e componentes para as linhas selecionadas."""
    veiculo = float(selecao["pontos_veiculo"].sum()) / vagas if len(selecao) else 0.0
    fwci = float(selecao["pontos_fwci"].sum()) / vagas if len(selecao) else 0.0
    repetidos = 0
    if len(selecao):
        repetidos = int((selecao["orientador"].value_counts() - 1).clip(lower=0).sum())
    return {"2.1.3": 0.5 * veiculo + 0.5 * fwci, "veiculo": veiculo, "fwci": fwci,
            "indicacoes": len(selecao), "D": (vagas - repetidos) / vagas}


def problemas(selecao: pd.DataFrame, vagas: int = VAGAS) -> list[str]:
    """Regras da ficha que a seleção viola (lista vazia = seleção válida)."""
    erros = []
    if len(selecao) > vagas:
        erros.append(f"Mais de {vagas} indicações")
    for nivel, limite in MAX_NIVEL.items():
        n = int((selecao["nivel"] == nivel).sum())
        if n > limite:
            erros.append(f"{n} {'teses' if nivel == 'tese' else 'dissertações'} (máximo {limite})")
    dup = selecao["titulado"][selecao["titulado"].duplicated()].unique()
    if len(dup):
        erros.append("Titulado repetido: " + ", ".join(dup))
    dois = selecao["doi"].fillna("").astype(str)
    dois = dois[dois.str.strip().ne("")]  # titulado sem artigo não conflita com ninguém
    dup = dois[dois.duplicated()].unique()
    if len(dup):
        erros.append("Mesmo artigo indicado duas vezes: " + ", ".join(dup))
    return erros


def trocar(selecao_idx: list[int], candidatos: pd.DataFrame, novo: int) -> tuple[list[int], str]:
    """Inclui o par ``novo``; se o titulado já tem indicação, substitui a dele.

    Devolve a nova lista de índices e uma mensagem (vazia se deu certo).
    """
    if novo in selecao_idx:
        return selecao_idx, "Esse par já está indicado."
    linha = candidatos.loc[novo]
    nova = [i for i in selecao_idx if candidatos.loc[i, "titulado"] != linha["titulado"]]
    nova.append(novo)
    erros = problemas(candidatos.loc[nova])
    if erros:
        return selecao_idx, "Troca não permitida: " + "; ".join(erros) + ". Remova uma indicação antes."
    return nova, ""


def otimizar(candidatos: pd.DataFrame, limiar: float, vagas: int = VAGAS) -> list[int]:
    """Melhor seleção (máximo de pontos) só com pares de similaridade >= limiar.

    Mesmas regras do modelo 2021–2024: uma indicação por titulado e por artigo,
    até 7 teses e 3 dissertações. Resolve um MILP pequeno com HiGHS (scipy).
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    sim = pd.to_numeric(candidatos["similaridade"], errors="coerce")
    ok = sim.ge(limiar).fillna(False)
    if "admissivel" in candidatos.columns:
        ok &= candidatos["admissivel"].astype(bool)
    elegiveis = candidatos.index[ok].tolist()
    if not elegiveis:
        return []
    sub = candidatos.loc[elegiveis]
    linhas, limites = [], []
    for coluna in ("titulado", "doi"):
        for _, grupo in sub.groupby(coluna):
            if len(grupo) > 1:
                linhas.append([1.0 if i in grupo.index else 0.0 for i in elegiveis])
                limites.append(1.0)
    for nivel, limite in MAX_NIVEL.items():
        linhas.append([1.0 if sub.at[i, "nivel"] == nivel else 0.0 for i in elegiveis])
        limites.append(float(limite))
    linhas.append([1.0] * len(elegiveis))
    limites.append(float(vagas))
    r = milp(c=-(sub["pontos"].to_numpy(dtype=float) + 1e-6), integrality=np.ones(len(elegiveis)),
             bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(linhas), -np.inf, np.array(limites)))
    if not r.success or r.x is None:
        return []
    return [i for i, x in zip(elegiveis, r.x) if x > 0.5]
