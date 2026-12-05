"""Recupera discentes citados só pelas iniciais ("T. S. Santos") na lista de autores.

`src/coautores_discentes.py` exige o primeiro nome por extenso, então um autor
registrado como "T. S. Santos" nunca casa com "Thiago Siqueira Santos". Este
passo local (sem API) relê a coluna ``autores_do_artigo`` dos artigos já
coletados e aceita a forma abreviada somente quando:

- o último sobrenome é igual e cada inicial/parte bate, na ordem, com o nome
  do aluno (primeira inicial = primeiro nome);
- exatamente um aluno do cadastro é compatível com aquela forma;
- o orientador desse aluno é coautor do artigo (evita homônimos);
- o artigo saiu no ano de entrada do aluno ou depois.

As linhas novas recebem ``tipo_correspondencia = "iniciais + orientador coautor"``.

Uso: python src/coautores_iniciais.py [--arquivo resultados_2021_2024/alunos_artigos_2021_2024_final.csv]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.similaridade_teses import chave_nome, tokens_nome  # noqa: E402

TIPO = "iniciais + orientador coautor"


def forma_compativel(aluno: str, autor: str) -> bool:
    """'T. S. Santos' ~ 'Thiago Siqueira Santos'; partes na ordem, iniciais valem."""
    a, s = tokens_nome(aluno), tokens_nome(autor)
    if len(a) < 2 or len(s) < 2 or a[-1] != s[-1] or not a[0].startswith(s[0]):
        return False
    if len(s[0]) > 1 and s[0] != a[0]:
        return False
    restantes = a[1:-1]
    for parte in s[1:-1]:
        idx = next((i for i, m in enumerate(restantes)
                    if m == parte or (len(parte) == 1 and m.startswith(parte))), None)
        if idx is None:
            return False
        restantes = restantes[idx + 1:]
    return True


def carregar_cadastro(caminho: Path) -> pd.DataFrame:
    tab = pd.read_csv(caminho, encoding="utf-8-sig")
    tab = tab[tab["Nível"].isin({"Mestrado", "Doutorado", "Doutorado Direto"})
              & tab["Situação"].isin({"Ativo", "Egresso"})].copy()
    tab["nome"] = tab["Name"].str.split(",").str[0].str.strip()
    tab["ano_entrada"] = tab["Entrada"].astype(str).str.extract(r"(\d{4})")[0].astype(float)
    tab["orientadores"] = tab[["Orientador", "Co-orientador"]].fillna("").apply(
        lambda r: {chave_nome(v) for v in r if str(v).strip()}, axis=1)
    return tab.sort_values("ano_entrada").groupby("nome", as_index=False).agg(
        situacao_aluno=("Situação", "first"), nivel_aluno=("Nível", lambda v: " | ".join(sorted(set(v)))),
        ano_entrada=("ano_entrada", "min"), orientadores=("orientadores", lambda v: set().union(*v)))


def recuperar(artigos: pd.DataFrame, cadastro: pd.DataFrame) -> pd.DataFrame:
    ja = {(chave_nome(a), str(d).lower()) for a, d in zip(artigos["aluno"], artigos["doi"])}
    novas = []
    for doi, grupo in artigos.groupby(artigos["doi"].str.lower()):
        base = grupo.iloc[0]
        autores = [x.strip() for x in str(base.get("autores_do_artigo", "")).split("|") if x.strip()]
        docentes = {chave_nome(d) for d in grupo["docente"].dropna()}
        ano = pd.to_numeric(base.get("ano_publicacao_scopus"), errors="coerce")
        for pos, autor in enumerate(autores, start=1):
            candidatos = cadastro[cadastro["nome"].map(lambda n: forma_compativel(n, autor))]
            if len(candidatos) != 1:
                continue
            aluno = candidatos.iloc[0]
            if (chave_nome(aluno["nome"]), doi) in ja or not (aluno["orientadores"] & docentes):
                continue
            if pd.notna(ano) and pd.notna(aluno["ano_entrada"]) and ano < aluno["ano_entrada"]:
                continue
            for _, linha in grupo.drop_duplicates("docente").iterrows():
                nova = linha.copy()
                nova["aluno"] = aluno["nome"]
                nova["nome_autor_scopus"] = autor
                nova["scopus_author_id_aluno"] = ""
                nova["posicao_autor"] = pos
                nova["primeiro_autor"] = "1" if pos == 1 else "0"
                nova["tipo_correspondencia"] = TIPO
                nova["situacao_aluno"] = aluno["situacao_aluno"]
                nova["nivel_aluno"] = aluno["nivel_aluno"]
                nova["ano_entrada"] = int(aluno["ano_entrada"]) if pd.notna(aluno["ano_entrada"]) else ""
                if "origem" in nova.index:
                    nova["origem"] = "iniciais (orientador coautor)"
                novas.append(nova)
            ja.add((chave_nome(aluno["nome"]), doi))
    return pd.DataFrame(novas, columns=artigos.columns)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--arquivo", type=Path, default=RAIZ / "resultados_2021_2024" / "alunos_artigos_2021_2024_final.csv")
    p.add_argument("--alunos", type=Path, default=RAIZ / "ALUNOS-Completo.csv")
    p.add_argument("--simular", action="store_true", help="só lista, não grava")
    args = p.parse_args()
    artigos = pd.read_csv(args.arquivo, encoding="utf-8-sig")
    novas = recuperar(artigos, carregar_cadastro(args.alunos))
    for _, n in novas.drop_duplicates(["aluno", "doi"]).iterrows():
        print(f"+ {n['aluno']} <- '{n['nome_autor_scopus']}' em {n['doi']} ({n['ano_publicacao_scopus']}, {n['qualis']})")
    if not args.simular and len(novas):
        pd.concat([artigos, novas], ignore_index=True).to_csv(args.arquivo, index=False, encoding="utf-8-sig")
        print(f"{novas[['aluno', 'doi']].drop_duplicates().shape[0]} vínculos acrescentados em {args.arquivo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
