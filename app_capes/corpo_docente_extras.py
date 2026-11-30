"""Ângulos extras da avaliação do corpo docente (além do que a ficha pontua).

- carga de orientação (alunos ativos, tempo até a defesa, alunos com prazo vencido);
- cobertura das linhas de pesquisa (docentes e alunos por linha);
- rede de colaboração (coautoria entre docentes; sanduíche e coorientação no exterior);
- Lattes: projetos e financiadores, patentes, software e produção técnica;
- risco de saída (tempo de doutorado, idade estimada, vínculo).
"""

from __future__ import annotations

import datetime as dt
import itertools
import re
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from app_capes.collectors import chave_nome, clean_text, to_float

NIVEIS = {"Mestrado": "M", "Doutorado": "D", "Doutorado Direto": "D"}
PRAZO_MESES = {"M": 24, "D": 48}


# ==============================================================================
# Datas do cadastro de alunos
# ==============================================================================

def _data(valor: object) -> dt.date | None:
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*", str(valor or ""))
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _semestre(valor: object) -> dt.date | None:
    m = re.search(r"(\d{4})\s*/\s*([12])", str(valor or ""))
    return dt.date(int(m.group(1)), 2 if m.group(2) == "1" else 8, 1) if m else None


def _meses(a: dt.date, b: dt.date) -> float:
    return (b.year - a.year) * 12 + (b.month - a.month) + (b.day - a.day) / 30


def _add_meses(d: dt.date, meses: float) -> dt.date:
    total = d.month - 1 + int(round(meses))
    return dt.date(d.year + total // 12, total % 12 + 1, 1)


def carregar_alunos(alunos_csv: Path | str | None, casar, hoje: dt.date | None = None) -> pd.DataFrame:
    """Uma linha por aluno regular de mestrado/doutorado, com orientador casado ao cadastro."""
    if not alunos_csv or not Path(alunos_csv).exists():
        return pd.DataFrame()
    hoje = hoje or dt.date.today()
    a = pd.read_csv(alunos_csv, encoding="utf-8-sig", dtype=str).fillna("")
    a = a[a["Nível"].isin(NIVEIS) & (a.get("Tipo", "Regular") != "Especial")].copy()
    linhas = []
    for _, r in a.iterrows():
        nivel = NIVEIS[r["Nível"]]
        inicio = _data(r.get("Data da admissão regular")) or _semestre(r.get("Admissão regular")) or _semestre(r.get("Entrada"))
        defesa = _data(r.get("Data defesa"))
        ano_def = to_float(r.get("Defesa"))
        if defesa is None and ano_def:
            defesa = dt.date(int(ano_def), 7, 1)
        prazo = _data(r.get("Limite defesa (calculado)")) or _data(r.get("Prazo regular"))
        if prazo is None and inicio:
            prazo = _add_meses(inicio, PRAZO_MESES[nivel] + (to_float(r.get("Extensão prazo (meses)")) or 0))
        situacao = r.get("Situação", "")
        orient = casar(r.get("Orientador", "")) if r.get("Orientador") else None
        coors = [c for c in (casar(x) for x in re.split(r"[,;]", r.get("Co-orientador", "")) if x.strip()) if c]
        linhas.append({
            "aluno": clean_text(r["Name"]),
            "nivel": nivel,
            "situacao": situacao,
            "orientador": clean_text(r.get("Orientador")),
            "orientador_chave": orient or "",
            "coorientadores_chave": ";".join(coors),
            "linha_aluno": clean_text(r.get("Linha de Pesquisa")),
            "inicio": inicio,
            "defesa": defesa if situacao == "Egresso" else None,
            "prazo": prazo,
            "meses_ate_defesa": round(_meses(inicio, defesa), 1) if (inicio and defesa and situacao == "Egresso") else None,
            "atrasado": bool(situacao == "Ativo" and prazo and prazo < hoje),
            "prazo_em_6_meses": bool(situacao == "Ativo" and prazo and hoje <= prazo <= _add_meses(hoje, 6)),
            "sanduiche": r.get("Sanduíche exterior?", "") == "checked",
            "pais_sanduiche": clean_text(r.get("País sanduíche")),
            "orientador_exterior": clean_text(r.get("Orientador exterior")),
        })
    return pd.DataFrame(linhas)


# ==============================================================================
# 1. Carga de orientação
# ==============================================================================

def carga_orientacao(alunos: pd.DataFrame, docs: list[dict], ini: int, fim: int) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    cols = ["docente", "ativos_mestrado", "ativos_doutorado", "coorientacoes_ativas", "ativos_total",
            "com_prazo_vencido", "prazo_em_6_meses", "titulados_periodo", "meses_medio_mestrado",
            "meses_medio_doutorado", "sanduiches", "carga"]
    if alunos.empty:
        return pd.DataFrame(columns=cols), {}, pd.DataFrame()
    ativos = alunos[alunos["situacao"] == "Ativo"]
    tit = alunos[(alunos["situacao"] == "Egresso") & alunos["defesa"].map(lambda d: bool(d) and ini <= d.year <= fim)]
    linhas = []
    for d in docs:
        ck = d["chave"]
        meus = ativos[ativos["orientador_chave"] == ck]
        coo = ativos[ativos["coorientadores_chave"].str.split(";").map(lambda xs: ck in xs)]
        t = tit[tit["orientador_chave"] == ck]
        mm = t.loc[t["nivel"] == "M", "meses_ate_defesa"].dropna()
        md = t.loc[t["nivel"] == "D", "meses_ate_defesa"].dropna()
        total = len(meus)
        linhas.append({
            "docente": d["nome"],
            "ativos_mestrado": int((meus["nivel"] == "M").sum()),
            "ativos_doutorado": int((meus["nivel"] == "D").sum()),
            "coorientacoes_ativas": len(coo),
            "ativos_total": total,
            "com_prazo_vencido": int(meus["atrasado"].sum()),
            "prazo_em_6_meses": int(meus["prazo_em_6_meses"].sum()),
            "titulados_periodo": len(t),
            "meses_medio_mestrado": round(mm.mean(), 1) if not mm.empty else "",
            "meses_medio_doutorado": round(md.mean(), 1) if not md.empty else "",
            "sanduiches": int(alunos[(alunos["orientador_chave"] == ck) & alunos["sanduiche"]].shape[0]),
            "carga": "",
        })
    df = pd.DataFrame(linhas, columns=cols)
    perm = df[[bool(d["anos"]) for d in docs]]
    media = perm["ativos_total"].mean() if not perm.empty else 0.0
    for i, r in df.iterrows():
        if r["ativos_total"] >= max(8, 2 * media):
            df.at[i, "carga"] = "alta"
        elif r["ativos_total"] == 0:
            df.at[i, "carga"] = "sem orientandos"
    mm = tit.loc[tit["nivel"] == "M", "meses_ate_defesa"].dropna()
    md = tit.loc[tit["nivel"] == "D", "meses_ate_defesa"].dropna()
    resumo = {
        "alunos_ativos": len(ativos),
        "ativos_mestrado": int((ativos["nivel"] == "M").sum()),
        "ativos_doutorado": int((ativos["nivel"] == "D").sum()),
        "ativos_sem_orientador_no_cadastro": int((ativos["orientador_chave"] == "").sum()),
        "ativos_por_permanente": len(ativos) / len(perm) if len(perm) else 0.0,
        "media_ativos_por_permanente": media,
        "pct_ativos_com_prazo_vencido": 100.0 * ativos["atrasado"].sum() / len(ativos) if len(ativos) else 0.0,
        "titulados_periodo": len(tit),
        "meses_medio_mestrado": mm.mean() if not mm.empty else None,
        "meses_medio_doutorado": md.mean() if not md.empty else None,
        "docentes_carga_alta": df.loc[df["carga"] == "alta", "docente"].tolist(),
        "permanentes_sem_orientandos": perm.loc[perm["ativos_total"] == 0, "docente"].tolist(),
    }
    atrasados = ativos[ativos["atrasado"]][["aluno", "nivel", "orientador", "inicio", "prazo"]].sort_values("prazo")
    return df, resumo, atrasados


# ==============================================================================
# 2. Cobertura das linhas de pesquisa
# ==============================================================================

def _linhas(valor: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;|]", str(valor or "")) if x.strip()]


def _linha_canonica(nome: str, linhas: list[str]) -> str:
    n = chave_nome(nome)
    for l in linhas:
        if n and (n in chave_nome(l) or chave_nome(l).split()[0] == n.split()[0]):
            return l
    return nome


def cobertura_linhas(docs: list[dict], alunos: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    todas = sorted({l for d in docs for l in d.get("linhas", [])})
    if not todas:
        return pd.DataFrame(), ["Cadastro sem a coluna 'linhas': preencha para ver a cobertura das linhas de pesquisa."]
    ativos = alunos[alunos["situacao"] == "Ativo"] if not alunos.empty else pd.DataFrame()
    por_chave = {d["chave"]: d for d in docs}
    contagem = {l: 0.0 for l in todas}
    if not ativos.empty:
        for _, a in ativos.iterrows():
            if a["linha_aluno"]:
                l = _linha_canonica(a["linha_aluno"], todas)
                if l in contagem:
                    contagem[l] += 1
                    continue
            d = por_chave.get(a["orientador_chave"])
            if d and d.get("linhas"):  # divide o aluno entre as linhas do orientador
                for l in d["linhas"]:
                    contagem[l] += 1 / len(d["linhas"])
    linhas, alertas = [], []
    for l in todas:
        membros = [d for d in docs if l in d.get("linhas", []) and d["anos"]]
        exclusivos = [d for d in membros if len(d["linhas"]) == 1]
        n = len(membros)
        alunos_l = contagem[l]
        h = [d["h"] for d in membros if d["h"] is not None]
        linhas.append({
            "linha": l,
            "permanentes": n,
            "exclusivos_da_linha": len(exclusivos),
            "alunos_ativos_estimados": round(alunos_l, 1),
            "alunos_por_docente": round(alunos_l / n, 1) if n else "",
            "artigos_com_discente": sum(d.get("artigos_com_discente", 0) for d in membros),
            "h_mediano": sorted(h)[len(h) // 2] if h else "",
            "docentes": "; ".join(d["nome"] for d in membros),
        })
        if n <= 3:
            alertas.append(f"Linha '{l}' tem só {n} permanentes: fica frágil se alguém sair.")
    df = pd.DataFrame(linhas)
    if not df.empty and (df["alunos_por_docente"] != "").any():
        razao = pd.to_numeric(df["alunos_por_docente"], errors="coerce")
        media = razao.mean()
        for _, r in df[razao > 1.5 * media].iterrows():
            alertas.append(f"Linha '{r['linha']}' tem {r['alunos_por_docente']} alunos por docente, "
                           f"acima da média das linhas ({media:.1f}): candidata a receber docentes.")
    return df, alertas


# ==============================================================================
# 3. Rede de colaboração
# ==============================================================================

def rede_colaboracao(artigos_docentes: pd.DataFrame, docs: list[dict], casar, alunos: pd.DataFrame,
                     ini: int, fim: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    nomes = {d["chave"]: d["nome"] for d in docs}
    autores: dict[str, set[str]] = {}
    if not artigos_docentes.empty and {"professor", "doi"} <= set(artigos_docentes.columns):
        anos = artigos_docentes.get("ano_publicacao_scopus", pd.Series([""] * len(artigos_docentes)))
        for prof, doi, ano in zip(artigos_docentes["professor"], artigos_docentes["doi"], anos):
            a = to_float(ano)
            if a and not ini <= a <= fim:
                continue
            ck = casar(prof)
            if ck and str(doi).strip():
                autores.setdefault(str(doi).strip().lower(), set()).add(ck)
    pares: dict[tuple[str, str], int] = {}
    for grupo in autores.values():
        for a, b in itertools.combinations(sorted(grupo), 2):
            pares[(a, b)] = pares.get((a, b), 0) + 1
    df_pares = pd.DataFrame([
        {"docente_a": nomes.get(a, a), "docente_b": nomes.get(b, b), "artigos_juntos": n,
         "linhas_diferentes": "sim" if not set(_dl(docs, a)) & set(_dl(docs, b)) else ""}
        for (a, b), n in sorted(pares.items(), key=lambda t: -t[1])
    ])
    linhas = []
    for d in docs:
        ck = d["chave"]
        parceiros = {b if a == ck else a for (a, b) in pares if ck in (a, b)}
        artigos = sum(1 for g in autores.values() if ck in g)
        em_coaut = sum(1 for g in autores.values() if ck in g and len(g) > 1)
        meus_alunos = alunos[alunos["orientador_chave"] == ck] if not alunos.empty else pd.DataFrame()
        exterior = meus_alunos[meus_alunos["orientador_exterior"] != ""] if not meus_alunos.empty else pd.DataFrame()
        linhas.append({
            "docente": d["nome"],
            "artigos_periodo": artigos,
            "artigos_com_outro_docente": em_coaut,
            "pct_em_coautoria_interna": round(100.0 * em_coaut / artigos) if artigos else "",
            "parceiros_internos": len(parceiros),
            "nomes_parceiros": "; ".join(sorted(nomes.get(p, p) for p in parceiros)),
            "coorientadores_no_exterior": "; ".join(sorted(set(exterior["orientador_exterior"]))) if not exterior.empty else "",
            "sanduiches_paises": "; ".join(sorted(set(meus_alunos.loc[meus_alunos["sanduiche"], "pais_sanduiche"]) - {""})) if not meus_alunos.empty else "",
        })
    df_doc = pd.DataFrame(linhas)
    perm = [d for d in docs if d["anos"]]
    n = len(perm)
    chaves_perm = {d["chave"] for d in perm}
    pares_perm = [p for p in pares if p[0] in chaves_perm and p[1] in chaves_perm]
    isolados = [d["nome"] for d in perm if not any(d["chave"] in p for p in pares_perm)]
    resumo = {
        "pares_de_coautores": len(pares_perm),
        "densidade_rede_pct": 100.0 * len(pares_perm) / (n * (n - 1) / 2) if n > 1 else 0.0,
        "permanentes_sem_coautoria_interna": isolados,
        "pares_entre_linhas": int((df_pares["linhas_diferentes"] == "sim").sum()) if not df_pares.empty else 0,
        "alunos_com_sanduiche": int(alunos["sanduiche"].sum()) if not alunos.empty else 0,
        "paises_sanduiche": sorted(set(alunos.loc[alunos["sanduiche"], "pais_sanduiche"]) - {""}) if not alunos.empty else [],
    }
    return df_pares, df_doc, resumo


def _dl(docs: list[dict], ck: str) -> list[str]:
    return next((d.get("linhas", []) for d in docs if d["chave"] == ck), [])


# ==============================================================================
# 4. Lattes: projetos, financiadores, patentes, software, produção técnica
# ==============================================================================

FINANCIADORES_CONHECIDOS = {
    "FAPESP": "FAPESP", "Conselho Nacional de Desenvolvimento": "CNPq", "Coordenação de Aperfeiçoamento": "CAPES", "CAPES": "CAPES", "Conselho Nacional": "CNPq",
    "Financiadora de Estudos e Projetos": "FINEP", "Fundação de Amparo à Ciência e Tecnologia do Estado de Pernambuco": "FACEPE",
    "Fundação de Amparo à Pesquisa do Estado de Minas Gerais": "FAPEMIG", "Fundação de Amparo à Pesquisa do Estado de São Paulo": "FAPESP",
    "Empresa Brasileira de Pesquisa e Inovação Industrial": "EMBRAPII", "Petróleo Brasileiro": "Petrobras",
    "Departamento de Ciência e Tecnologia Aeroespacial": "DCTA", "Força Aérea": "FAB",
}
EMPRESA_RE = re.compile(r"\b(S\.?\s?A\.?|Ltda|Ltd|Inc\.?|Petrobras|Petróleo Brasileiro|Embraer|Vale|EMBRAPII|Google|Microsoft|IBM|Itaú|Bradesco|Natura)\b", re.I)


def _ano_ok(texto: str, ini: int, fim: int) -> bool:
    m = re.search(r"\.\s*((?:19|20)\d{2})\.", texto) or re.search(r"\b((?:19|20)\d{2})\b", texto)
    return bool(m) and ini <= int(m.group(1)) <= fim


def _itens_secao(soup: BeautifulSoup, ancora: str) -> list[str]:
    a = soup.find("a", attrs={"name": ancora})
    if a is None:
        return []
    itens = []
    for el in a.find_all_next():
        if el.name == "a" and el.get("name") and el is not a:
            break
        if el.name == "div" and "layout-cell-11" in (el.get("class") or []):
            itens.append(clean_text(el.get_text(" ")))
    return itens


def _projetos(soup: BeautifulSoup) -> list[tuple[str, str]]:
    a = soup.find("a", attrs={"name": "ProjetosPesquisa"})
    w = a.find_parent("div", class_="title-wrapper") if a else None
    if w is None:
        return []
    projetos, atual = [], None
    for cel in w.select("div.layout-cell-3, div.layout-cell-9"):
        txt = clean_text(cel.get_text(" "))
        if "layout-cell-3" in cel.get("class", []):
            if txt:
                atual = [txt, ""]
                projetos.append(atual)
        elif atual is not None:
            atual[1] += " " + txt
    return [(p[0], p[1]) for p in projetos]


def _sigla_financiador(nome: str) -> str:
    for k, v in FINANCIADORES_CONHECIDOS.items():
        if k.lower() in nome.lower():
            return v
    m = re.search(r"\s-\s([A-Z][A-Za-z0-9/&\-]{1,15})\s*$", nome)
    if m:
        return m.group(1)
    return nome if len(nome) <= 60 else nome[:60].rsplit(" ", 1)[0] + "…"


def lattes_extras(html_path: Path | None, nome: str, ini: int, fim: int) -> dict:
    vazio = {"projetos_periodo": 0, "projetos_coordenados": 0, "projetos_financiados": 0,
             "financiadores": "", "projetos_com_empresa": 0, "patentes_periodo": 0,
             "software_registrado_periodo": 0, "software_sem_registro_periodo": 0,
             "producao_tecnica_periodo": 0, "ano_graduacao": None}
    if not html_path or not Path(html_path).exists():
        return vazio
    soup = BeautifulSoup(Path(html_path).read_text(encoding="utf-8", errors="ignore"), "html.parser")
    res = dict(vazio)
    ext = nome.split()
    fins: set[str] = set()
    for anos, txt in _projetos(soup):
        ns = [int(x) for x in re.findall(r"\d{4}", anos)]
        if not ns:
            continue
        ini_p, fim_p = ns[0], (fim if "Atual" in anos or len(ns) == 1 else ns[-1])
        if ini_p > fim or fim_p < ini or "Natureza: Pesquisa" not in txt and "Natureza:" in txt:
            continue
        res["projetos_periodo"] += 1
        coord = re.findall(r"([^/:]+?)\s-\s*Coordenador", txt)
        if any(ext[0].lower() in c.lower() and ext[-1].lower() in c.lower() for c in coord):
            res["projetos_coordenados"] += 1
        m = re.search(r"Financiador\(es\):\s*(.+?)(?:Número de|Integrantes:|$)", txt)
        if m:
            res["projetos_financiados"] += 1
            partes = [p.strip() for p in re.split(r"\s/\s", m.group(1)) if p.strip()]
            for p in partes:
                nome_f = re.sub(r"\s-\s*(Auxílio financeiro|Bolsa|Cooperação|Remuneração|Outra)[^/]*$", "", p, flags=re.I).strip(" .")
                fins.add(_sigla_financiador(nome_f))
            if EMPRESA_RE.search(m.group(1)):
                res["projetos_com_empresa"] += 1
    res["financiadores"] = "; ".join(sorted(fins))
    res["patentes_periodo"] = sum(_ano_ok(t, ini, fim) for t in _itens_secao(soup, "Patente"))
    res["software_registrado_periodo"] = sum(_ano_ok(t, ini, fim) for t in _itens_secao(soup, "ProgramaComputador"))
    res["software_sem_registro_periodo"] = sum(_ano_ok(t, ini, fim) for t in _itens_secao(soup, "SoftwareSemPatente"))
    res["producao_tecnica_periodo"] = sum(
        _ano_ok(t, ini, fim)
        for anc in ("SoftwareSemPatente", "ProdutosTecnologicos", "ProcessosTecnicas", "TrabalhosTecnicos",
                    "AssessoriaConsultoria", "DemaisProducaoTecnica")
        for t in _itens_secao(soup, anc)
    )
    a = soup.find("a", attrs={"name": "FormacaoAcademicaTitulacao"})
    w = a.find_parent("div", class_="title-wrapper") if a else None
    if w is not None:
        for cel in w.select("div.layout-cell-3"):
            txt = cel.find_next_sibling("div", class_="layout-cell-9")
            if txt and clean_text(txt.get_text(" ")).startswith("Graduação"):
                ns = re.findall(r"\d{4}", cel.get_text(" "))
                if ns:
                    res["ano_graduacao"] = int(ns[-1])
    return res


# ==============================================================================
# 5. Risco de saída
# ==============================================================================

def risco_saida(d: dict, extras: dict, carga: dict | None, hoje_ano: int, fim: int) -> tuple[str, str]:
    motivos, pontos = [], 0
    if d.get("ano_doutorado"):
        anos_dout = hoje_ano - d["ano_doutorado"]
        if anos_dout >= 35:
            motivos.append(f"{anos_dout} anos de doutorado")
            pontos += 2
        elif anos_dout >= 30:
            motivos.append(f"{anos_dout} anos de doutorado")
            pontos += 1
    if extras.get("ano_graduacao"):
        idade = hoje_ano - extras["ano_graduacao"] + 23
        if idade >= 70:
            motivos.append(f"idade estimada ~{idade} (aposentadoria compulsória aos 75)")
            pontos += 2
        elif idade >= 65:
            motivos.append(f"idade estimada ~{idade}")
            pontos += 1
    cat = str(d.get("categoria", "")).lower()
    if cat not in ("permanente", ""):
        motivos.append(f"categoria '{cat}'")
        pontos += 1
    if str(d.get("instituicao", "")).upper() not in ("ITA", "UNIFESP", ""):
        motivos.append(f"vínculo principal em outra instituição ({d['instituicao']})")
        pontos += 1
    if carga is not None and carga.get("ativos_total", 0) == 0:
        motivos.append("sem orientandos ativos")
        pontos += 1
    nivel = "alto" if pontos >= 3 else "médio" if pontos >= 1 else "baixo"
    return nivel, "; ".join(motivos)
