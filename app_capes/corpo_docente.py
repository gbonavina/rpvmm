"""Avaliação do Corpo Docente (Engenharias III, ficha 2025-2028).

Reúne, para cada docente, os dados que a ficha usa para avaliar o corpo docente
e calcula os indicadores do programa:

- 1.1.1 (adequação do corpo docente): categoria, dedicação, tempo de doutorado
  (início de carreira), instituição do doutorado (diversidade), pós-doutorado,
  bolsa de produtividade CNPq;
- 2.4.1 (IBAD/IBPD): lista com uma vaga por ano como permanente, preenchida com
  os artigos de maior estrato em coautoria com discentes/egressos (cada artigo
  conta para um único docente), amostra dos 60% maiores estratos;
- 2.4.2 (h2): número N de permanentes com h >= N, média dos anos;
- 2.4.3: % de permanentes com h >= limiar (P80 do h2 da área, informado pelo
  usuário), média dos anos, excluindo quem tem < 3 anos de doutorado e fica
  abaixo do limiar;
- 2.4.4 (internacionalização, qualitativo): evidências contadas no Lattes;
- orientações no PPG-PO (Lattes) e alertas para a decisão de expansão.

Inclui um simulador: retirar docentes ou acrescentar docentes hipotéticos e ver
o efeito em cada indicador.

O cadastro do corpo docente fica em `<saída>/corpo_docente.csv`, criado na
primeira execução a partir do `professors.json`, para o usuário editar
categoria, anos como permanente, Scopus IDs e índice h.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pandas as pd
import pulp
import requests
from bs4 import BeautifulSoup

from app_capes.collectors import chave_nome, clean_text, faixa_fwci_str, faixa_percentil_str, primeiro_ultimo, to_float
from app_capes import corpo_docente_extras as ex
from app_capes.config import MAIN_BRANCH_DIR, WORKSPACE_ROOT, AppConfig

PESO_FAIXA = {1: 1.0, 2: 0.875, 3: 0.75, 4: 0.625, 5: 0.5, 6: 0.375, 7: 0.25, 8: 0.125}
SCIVAL_AUTHOR_URL = "https://api.elsevier.com/analytics/scival/author/metrics"
SCOPUS_AUTHOR_URL = "https://api.elsevier.com/content/author/author_id/{}"

COLUNAS_CADASTRO = [
    "docente", "instituicao", "lattes_id", "categoria", "anos_permanente", "linhas",
    "dedicacao", "scopus_ids", "h_index", "fonte_h", "observacao",
]

Log = Callable[[str], None]


# ==============================================================================
# Cadastro do corpo docente (CSV editável)
# ==============================================================================

def caminho_cadastro(cfg: AppConfig) -> Path:
    return Path(cfg.output_dir) / "corpo_docente.csv"


def _anos_str(ini: int, fim: int) -> str:
    return ";".join(str(a) for a in range(ini, fim + 1))


def _scopus_ids_conhecidos() -> dict[str, list[str]]:
    """Scopus IDs aceitos em perfis_scopus_2021_2024.csv (por chave de nome)."""
    for pasta in (MAIN_BRANCH_DIR, WORKSPACE_ROOT):
        p = pasta / "resultados_2021_2024" / "perfis_scopus_2021_2024.csv"
        if p.exists():
            df = pd.read_csv(p, encoding="utf-8-sig", dtype=str).fillna("")
            df = df[(df["papel"] == "docente") & (df["aceito"].str.lower() == "true")]
            res: dict[str, list[str]] = {}
            for pessoa, sid in zip(df["pessoa"], df["scopus_id"]):
                res.setdefault(chave_nome(pessoa), []).append(sid)
            return res
    return {}


def _base_site() -> pd.DataFrame | None:
    p = next((p for p in (MAIN_BRANCH_DIR / "data" / "corpo_docente_base.csv",
                          WORKSPACE_ROOT / "data" / "corpo_docente_base.csv") if p.exists()), None)
    if p is None:
        return None
    df = pd.read_csv(p, encoding="utf-8-sig", dtype=str).fillna("")
    if "linhas" not in df.columns:
        df["linhas"] = ""
    return df


def criar_cadastro(cfg: AppConfig, log: Log = print) -> Path:
    """Cria corpo_docente.csv a partir do professors.json (sem sobrescrever)."""
    destino = caminho_cadastro(cfg)
    if destino.exists():
        return destino
    sids = _scopus_ids_conhecidos()
    base = next((p for p in (MAIN_BRANCH_DIR / "data" / "corpo_docente_base.csv",
                             WORKSPACE_ROOT / "data" / "corpo_docente_base.csv") if p.exists()), None)
    if base is not None:  # lista do site do PPG-PO, revisada
        df = pd.read_csv(base, encoding="utf-8-sig", dtype=str).fillna("")
        for c in COLUNAS_CADASTRO:
            if c not in df.columns:
                df[c] = ""
        df["anos_permanente"] = [
            v if v or cat.lower() != "permanente" else _anos_str(cfg.ano_inicio, cfg.ano_fim)
            for v, cat in zip(df["anos_permanente"], df["categoria"])
        ]
        df["scopus_ids"] = [v or ";".join(sids.get(chave_nome(n), [])) for v, n in zip(df["scopus_ids"], df["docente"])]
        destino.parent.mkdir(parents=True, exist_ok=True)
        df[COLUNAS_CADASTRO].to_csv(destino, index=False, encoding="utf-8-sig")
        log(f"Cadastro do corpo docente criado em {destino} ({len(df)} docentes). Revise categoria e anos.")
        return destino
    profs = json.loads(Path(cfg.professors_json).read_text(encoding="utf-8")) if cfg.professors_json and Path(cfg.professors_json).exists() else []
    linhas, vistos = [], set()
    for p in profs:
        nome = clean_text(p.get("name"))
        if not nome or chave_nome(nome) in vistos:
            continue
        vistos.add(chave_nome(nome))
        linhas.append({
            "docente": nome,
            "instituicao": p.get("institution", ""),
            "lattes_id": p.get("lattes_id", ""),
            "categoria": "permanente",
            "anos_permanente": _anos_str(cfg.ano_inicio, cfg.ano_fim),
            "dedicacao": "",
            "scopus_ids": ";".join(sids.get(chave_nome(nome), [])),
            "h_index": "",
            "fonte_h": "",
            "observacao": "",
        })
    df = pd.DataFrame(linhas, columns=COLUNAS_CADASTRO)
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False, encoding="utf-8-sig")
    log(f"Cadastro do corpo docente criado em {destino} ({len(df)} docentes). Revise categoria e anos.")
    return destino


def carregar_cadastro(cfg: AppConfig, log: Log = print) -> pd.DataFrame:
    p = criar_cadastro(cfg, log)
    df = pd.read_csv(p, encoding="utf-8-sig", dtype=str).fillna("")
    for c in COLUNAS_CADASTRO:
        if c not in df.columns:
            df[c] = ""
    if (df["linhas"] == "").all():  # cadastro antigo: completa as linhas pela lista do site
        base = _base_site()
        if base is not None:
            mapa = {chave_nome(n): l for n, l in zip(base["docente"], base["linhas"])}
            df["linhas"] = df["docente"].map(lambda n: mapa.get(chave_nome(n), ""))
    df["lattes_id"] = df["lattes_id"].str.replace(r"\D", "", regex=True).str.zfill(16).where(df["lattes_id"] != "", "")
    return df[df["docente"].str.strip() != ""].reset_index(drop=True)


def salvar_cadastro(cfg: AppConfig, df: pd.DataFrame) -> None:
    df[COLUNAS_CADASTRO].to_csv(caminho_cadastro(cfg), index=False, encoding="utf-8-sig")


def anos_assumidos(valor: str, ini: int, fim: int, categoria: str) -> bool:
    """True quando o cadastro só lista anos do quadriênio anterior, terminando em ini-1.

    O cadastro é criado com os anos do quadriênio ativo na época (ex.: 2021;2022;2023;2024).
    Quem era permanente até o último ano do quadriênio anterior e não tem anos informados no
    quadriênio avaliado é considerado permanente que continua no programa.
    """
    if categoria.strip().lower() not in ("permanente", "p", ""):
        return False
    todos = {int(a) for a in re.findall(r"\d{4}", str(valor))}
    return bool(todos) and not any(ini <= a <= fim for a in todos) and max(todos) == ini - 1


def anos_permanente(valor: str, ini: int, fim: int, categoria: str) -> list[int]:
    if categoria.strip().lower() not in ("permanente", "p", ""):
        return []
    anos = sorted({int(a) for a in re.findall(r"\d{4}", str(valor)) if ini <= int(a) <= fim})
    if not anos and re.fullmatch(r"\s*[1-9]\s*", str(valor)):  # quantidade de anos
        return list(range(ini, ini + int(valor)))[: fim - ini + 1]
    if not anos and anos_assumidos(valor, ini, fim, categoria):
        return list(range(ini, fim + 1))
    # Janela que atravessa quadriênios (ex.: 2024–2026): quem foi permanente até o fim
    # do quadriênio anterior segue permanente nos anos seguintes, como em anos_assumidos.
    todos = {int(a) for a in re.findall(r"\d{4}", str(valor))}
    if anos and max(todos) < fim and max(todos) % 4 == 0:
        anos += list(range(max(todos) + 1, fim + 1))
    return anos


def ano_registro(row) -> int | None:
    """Ano de publicação de um artigo (Scopus primeiro; depois Lattes)."""
    for col in ("ano_publicacao_scopus", "ano_lattes", "ano"):
        v = to_float(row.get(col)) if hasattr(row, "get") else None
        if v and 1900 < v < 2100:
            return int(v)
    return None


def no_periodo(df: pd.DataFrame, ini: int, fim: int) -> pd.DataFrame:
    """Mantém as linhas do período; linhas sem ano ficam (não dá para saber)."""
    if df.empty:
        return df
    anos = pd.to_numeric(df.apply(ano_registro, axis=1), errors="coerce")
    return df[anos.isna() | anos.between(ini, fim)]


# ==============================================================================
# Lattes: formação, bolsa PQ, internacionalização
# ==============================================================================

def _secao(soup: BeautifulSoup, ancora: str):
    a = soup.find("a", attrs={"name": ancora})
    return a.find_parent("div", class_="title-wrapper") if a else None


def _entradas(secao) -> list[tuple[str, str]]:
    """Pares (anos, texto) das entradas de uma seção do Lattes."""
    if secao is None:
        return []
    res = []
    for anos in secao.select("div.layout-cell-3"):
        texto = anos.find_next_sibling("div", class_="layout-cell-9")
        if texto:
            res.append((clean_text(anos.get_text(" ")), clean_text(texto.get_text(" "))))
    return res


def perfil_lattes(html_path: Path, ini: int, fim: int) -> dict:
    vazio = {"ano_doutorado": None, "instituicao_doutorado": "", "doutorado_exterior": False,
             "pos_doutorado": "", "bolsa_pq": "", "corpo_editorial": 0, "premios_periodo": 0,
             "lattes_atualizado": ""}
    if not html_path or not html_path.exists():
        return vazio
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    res = dict(vazio)
    texto = clean_text(soup.get_text(" "))

    m = re.search(r"Bolsista de Produtividade[^-]*- Nível (\w+)", texto)
    if m:
        res["bolsa_pq"] = m.group(1)
    m = re.search(r"Última atualização do currículo em (\d{2}/\d{2}/\d{4})", texto)
    if m:
        res["lattes_atualizado"] = m.group(1)

    for anos, txt in _entradas(_secao(soup, "FormacaoAcademicaTitulacao")):
        if txt.startswith("Doutorado"):
            m = re.search(r"Ano de obtenção:\s*(\d{4})", txt)
            ano = int(m.group(1)) if m else None
            if ano is None:  # em andamento ou sem ano: usa o fim do intervalo
                anos_n = re.findall(r"\d{4}", anos)
                ano = int(anos_n[-1]) if len(anos_n) == 2 else None
            partes = txt.split(". ")
            inst = partes[1].strip() if len(partes) > 1 else ""
            res["ano_doutorado"] = ano
            res["instituicao_doutorado"] = inst
            res["doutorado_exterior"] = not inst.rstrip(".").endswith("Brasil")
            break

    pos = _entradas(_secao(soup, "FormacaoAcademicaPosDoutorado"))
    res["pos_doutorado"] = "; ".join(
        f"{anos} {t.split('. ')[1] if '. ' in t else t}"[:90] for anos, t in pos
    )
    res["corpo_editorial"] = len(_entradas(_secao(soup, "MembroCorpoEditorial")))
    res["premios_periodo"] = sum(
        1 for anos, _ in _entradas(_secao(soup, "PremiosTitulos"))
        if any(ini <= int(a) <= fim for a in re.findall(r"\d{4}", anos))
    )
    return res


# ==============================================================================
# Orientações (outputs/orientacoes_lattes.csv)
# ==============================================================================

def _ano_orientacao(row: pd.Series) -> int | None:
    if str(row.get("status_orientacao")) == "em andamento":
        v = to_float(row.get("ano_inicio"))
        return int(v) if v else None
    m = re.search(r"\.\s*((?:19|20)\d{2})\.\s*(?:Dissertação|Tese)", str(row.get("texto_lattes", "")))
    return int(m.group(1)) if m else None


def orientacoes_por_docente(orient_csv: Path | None, ini: int, fim: int) -> pd.DataFrame:
    cols = ["chave", "mestrado_concluido", "doutorado_concluido", "mestrado_andamento",
            "doutorado_andamento", "orientacoes_outros_ppg"]
    if not orient_csv or not orient_csv.exists():
        return pd.DataFrame(columns=cols)
    o = pd.read_csv(orient_csv, encoding="utf-8-sig", dtype=str).fillna("")
    o = o[o["papel_docente"] == "orientador"]
    o = o[o["tipo_orientacao"].str.startswith(("Dissertação", "Tese"))].copy()
    o["nivel"] = o["tipo_orientacao"].map(lambda t: "mestrado" if t.startswith("Disserta") else "doutorado")
    o["ano"] = o.apply(_ano_orientacao, axis=1)
    o["ppgpo"] = o["texto_lattes"].str.contains("Pesquisa Operacional", case=False) | (o["aluno_csv"] != "")
    o["chave"] = o["docente"].map(chave_nome)
    linhas = []
    for chave, g in o.groupby("chave"):
        conc = g[(g["status_orientacao"] == "concluída") & g["ano"].between(ini, fim)]
        anda = g[g["status_orientacao"] == "em andamento"]
        linhas.append({
            "chave": chave,
            "mestrado_concluido": int(((conc["nivel"] == "mestrado") & conc["ppgpo"]).sum()),
            "doutorado_concluido": int(((conc["nivel"] == "doutorado") & conc["ppgpo"]).sum()),
            "mestrado_andamento": int(((anda["nivel"] == "mestrado") & anda["ppgpo"]).sum()),
            "doutorado_andamento": int(((anda["nivel"] == "doutorado") & anda["ppgpo"]).sum()),
            "orientacoes_outros_ppg": int((~conc["ppgpo"]).sum() + (~anda["ppgpo"]).sum()),
        })
    return pd.DataFrame(linhas, columns=cols)


# ==============================================================================
# Artigos com discentes/egressos e lista do 2.4.1
# ==============================================================================

def _faixa(rotulo: str) -> int | None:
    m = re.fullmatch(r"[FP]([1-8])", str(rotulo or "").strip())
    return int(m.group(1)) if m else None


@dataclass
class ArtigoDisc:
    doi: str
    titulo: str
    ano: int | None
    f: int | None
    p: int | None
    docentes: set[str] = field(default_factory=set)  # chaves de nome

    @property
    def peso(self) -> float:
        return PESO_FAIXA.get(self.f, 0.0) + 0.01 * PESO_FAIXA.get(self.p, 0.0)


class _Casador:
    """Associa nomes (Lattes/Scopus, com ou sem acento) às chaves do cadastro."""

    def __init__(self, nomes: list[str]) -> None:
        self.por_chave = {chave_nome(n): chave_nome(n) for n in nomes}
        self.por_ext: dict[tuple[str, str], list[str]] = {}
        for n in nomes:
            ext = primeiro_ultimo(n)
            if ext:
                self.por_ext.setdefault(ext, []).append(chave_nome(n))

    def __call__(self, nome: str) -> str | None:
        ck = chave_nome(nome)
        if ck in self.por_chave:
            return ck
        cands = self.por_ext.get(primeiro_ultimo(nome) or ("", ""), [])
        return cands[0] if len(cands) == 1 else None


def artigos_com_discentes(alunos_df: pd.DataFrame, docentes_df: pd.DataFrame, casar: _Casador,
                          ini: int, fim: int) -> list[ArtigoDisc]:
    if alunos_df.empty or "doi" not in alunos_df.columns:
        return []
    autores_doc: dict[str, set[str]] = {}
    if not docentes_df.empty and "doi" in docentes_df.columns:
        for prof, doi in zip(docentes_df.get("professor", []), docentes_df["doi"]):
            ck = casar(prof)
            if ck and doi:
                autores_doc.setdefault(str(doi).lower(), set()).add(ck)
    arts: dict[str, ArtigoDisc] = {}
    for _, r in alunos_df.iterrows():
        doi = str(r.get("doi", "")).strip().lower()
        if not doi:
            continue
        ano_v = to_float(r.get("ano_publicacao_scopus") or r.get("ano"))
        ano = int(ano_v) if ano_v else None
        if ano is not None and not ini <= ano <= fim:
            continue
        f = _faixa(r.get("faixa_F")) or _faixa(faixa_fwci_str(r.get("fwci")))
        p = _faixa(r.get("faixa_P")) or _faixa(faixa_percentil_str(r.get("percentil")))
        a = arts.setdefault(doi, ArtigoDisc(doi, str(r.get("artigo", "")), ano, f, p))
        a.f = a.f or f
        a.p = a.p or p
        ck = casar(str(r.get("docente", "")))
        if ck:
            a.docentes.add(ck)
    for doi, a in arts.items():
        a.docentes |= autores_doc.get(doi, set())
    return [a for a in arts.values() if a.docentes]


def lista_241(vagas: dict[str, int], artigos: list[ArtigoDisc]) -> tuple[dict, list[dict]]:
    """Alocação ótima artigo -> docente (uma vaga por ano como permanente).

    Maximiza a soma dos pesos F (desempate por P). Como a estrutura é um matroide
    transversal, o ótimo também maximiza os 60% maiores estratos.
    """
    np_total = sum(vagas.values())
    # Sem FWCI o artigo ainda ocupa a vaga e pontua no IBPD (faixa do periódico).
    cand = [(a, d) for a in artigos if a.f or a.p for d in a.docentes if vagas.get(d, 0) > 0]
    escolha: list[tuple[ArtigoDisc, str]] = []
    if cand:
        prob = pulp.LpProblem("lista_241", pulp.LpMaximize)
        x = {(a.doi, d): pulp.LpVariable(f"x_{i}", cat="Binary") for i, (a, d) in enumerate(cand)}
        prob += pulp.lpSum(a.peso * x[a.doi, d] for a, d in cand)
        for doi in {a.doi for a, _ in cand}:
            prob += pulp.lpSum(v for (dd, _), v in x.items() if dd == doi) <= 1
        for d, cap in vagas.items():
            prob += pulp.lpSum(v for (_, dc), v in x.items() if dc == d) <= cap
        prob.solve(pulp.PULP_CBC_CMD(msg=False))
        escolha = [(a, d) for a, d in cand if (x[a.doi, d].value() or 0) > 0.5]

    entradas = sorted(escolha, key=lambda t: t[0].peso, reverse=True)
    np60 = int(round(0.6 * np_total))
    amostra = entradas[:np60]
    nulas = max(np60 - len(amostra), 0)
    ibad = sum(PESO_FAIXA.get(a.f, 0) for a, _ in amostra) / np60 if np60 else 0.0
    ibpd = sum(PESO_FAIXA.get(a.p, 0) for a, _ in amostra) / np60 if np60 else 0.0
    dois_amostra = {a.doi for a, _ in amostra}
    detalhes = [{
        "docente_chave": d, "doi": a.doi, "artigo": a.titulo, "ano": a.ano or "",
        "faixa_F": f"F{a.f}" if a.f else "-", "faixa_P": f"P{a.p}" if a.p else "-",
        "na_amostra_60": a.doi in dois_amostra,
    } for a, d in entradas]
    ind = {"NP": np_total, "NP60": np60, "preenchidas": len(entradas), "nulas_amostra": nulas,
           "IBAD": ibad, "IBPD": ibpd, "IND_2.4.1": 0.5 * ibad + 0.5 * ibpd}
    return ind, detalhes


# ==============================================================================
# Índice h, h2 e distribuição
# ==============================================================================

def h2(valores: list[float]) -> int:
    hs = sorted((v for v in valores if v is not None), reverse=True)
    return max((n for n in range(1, len(hs) + 1) if hs[n - 1] >= n), default=0)


def indicadores_h(docs: list[dict], ini: int, fim: int, limiar: float) -> dict:
    """docs: dicionários com 'anos' (list[int]), 'h' (float|None), 'ano_doutorado' (int|None)."""
    h2_anos, pct_anos, sem_h = {}, {}, set()
    for ano in range(ini, fim + 1):
        ativos = [d for d in docs if ano in d["anos"]]
        if not ativos:
            continue
        sem_h |= {d["nome"] for d in ativos if d["h"] is None}
        h2_anos[ano] = h2([d["h"] for d in ativos])
        considerados = [
            d for d in ativos
            if not (d["ano_doutorado"] and fim - d["ano_doutorado"] < 3 and (d["h"] or 0) < limiar)
        ]
        acima = sum(1 for d in considerados if (d["h"] or 0) >= limiar)
        pct_anos[ano] = 100.0 * acima / len(considerados) if considerados else 0.0
    media = lambda dd: sum(dd.values()) / len(dd) if dd else 0.0  # noqa: E731
    return {"h2_por_ano": h2_anos, "h2_medio": media(h2_anos),
            "pct_h_acima_por_ano": pct_anos, "pct_h_acima_medio": media(pct_anos),
            "docentes_sem_h": sorted(sem_h)}


def buscar_indice_h(scopus_ids: list[str], api_key: str, inst_token: str = "") -> tuple[float | None, str]:
    """h sem autocitações (SciVal); se indisponível, h do Scopus (com autocitações).

    Para docentes com vários perfis Scopus, usa o maior valor encontrado (os
    perfis devem ser mesclados no Scopus para o valor oficial).
    """
    ids = [s for s in scopus_ids if s.isdigit()]
    if not api_key or not ids:
        return None, "sem_id_ou_chave"
    headers = {"Accept": "application/json", "X-ELS-APIKey": api_key.strip()}
    if inst_token.strip():
        headers["X-ELS-Insttoken"] = inst_token.strip()
    try:
        r = requests.get(SCIVAL_AUTHOR_URL, headers=headers, timeout=30, params={
            "metricTypes": "HIndices", "authors": ",".join(ids), "yearRange": "10yrs",
            "includeSelfCitations": "false", "byYear": "false", "indexType": "hIndex",
        })
        if r.status_code == 200:
            vals = []
            for item in r.json().get("results") or []:
                for m in item.get("metrics") or []:
                    if m.get("metricType") == "HIndices" and str(m.get("indexType", "h-index")).lower() in ("h-index", "hindex"):
                        num = to_float(m.get("value"))
                        if num is not None:
                            vals.append(num)
            if vals:
                return max(vals), "scival_sem_autocitacao"
    except Exception:
        pass
    vals = []
    for sid in ids:
        try:
            r = requests.get(SCOPUS_AUTHOR_URL.format(sid), headers=headers, timeout=30, params={"view": "METRICS"})
            if r.status_code != 200:
                continue
            resp = r.json().get("author-retrieval-response") or [{}]
            resp = resp[0] if isinstance(resp, list) else resp
            num = to_float(resp.get("h-index"))
            if num is not None:
                vals.append(num)
        except Exception:
            continue
    if vals:
        return max(vals), "scopus_com_autocitacao"
    return None, "indisponivel"


def atualizar_indices_h(cfg: AppConfig, log: Log = print, stop=None) -> pd.DataFrame:
    df = carregar_cadastro(cfg, log)
    for i, r in df.iterrows():
        if stop is not None and stop.is_set():
            break
        ids = [s.strip() for s in re.split(r"[;,\s]+", r["scopus_ids"]) if s.strip()]
        if not ids:
            log(f"  {r['docente']}: sem Scopus ID no cadastro, pulei.")
            continue
        h, fonte = buscar_indice_h(ids, cfg.scopus_api_key, cfg.scopus_inst_token)
        if h is not None:
            df.at[i, "h_index"] = f"{h:.0f}"
            df.at[i, "fonte_h"] = fonte
        log(f"  {r['docente']}: h = {h if h is not None else '-'} ({fonte})")
    salvar_cadastro(cfg, df)
    return df


# ==============================================================================
# Avaliação completa
# ==============================================================================

def _ler(*caminhos: Path) -> pd.DataFrame:
    for p in caminhos:
        if p and Path(p).exists():
            try:
                df = pd.read_csv(p, encoding="utf-8-sig", dtype=str).fillna("")
            except Exception:
                continue
            df.attrs["arquivo"] = str(p)
            return df
    return pd.DataFrame()


def _quadrienios(ini: int, fim: int) -> list[tuple[int, int]]:
    """Quadriênios CAPES (2017–2020, 2021–2024, ...) que se sobrepõem à janela."""
    return [(a, a + 3) for a in range(2017, fim + 1, 4) if a + 3 >= ini]


def _ler_janela(caminhos_por_periodo, ini: int, fim: int) -> pd.DataFrame:
    """Usa o arquivo da janela exata; se não houver (ex.: 2024–2026), junta os dos quadriênios."""
    exato = _ler(*caminhos_por_periodo(ini, fim))
    if not exato.empty:
        return exato
    partes = [_ler(*caminhos_por_periodo(a, b)) for a, b in _quadrienios(ini, fim)]
    partes = [p for p in partes if not p.empty]
    if not partes:
        return pd.DataFrame()
    df = pd.concat(partes, ignore_index=True).fillna("")
    df.attrs["arquivo"] = " + ".join(p.attrs.get("arquivo", "") for p in partes)
    return df


def _completar_fwci(alunos: pd.DataFrame, bases: list[Path], out: Path) -> pd.DataFrame:
    """A coleta nova pode vir sem FWCI (exige VPN); reaproveita o FWCI já obtido para o mesmo DOI."""
    if alunos.empty or "doi" not in alunos.columns:
        return alunos
    if "fwci" not in alunos.columns:
        alunos["fwci"] = ""
    mapa: dict[str, str] = {}
    fontes = [b / "resultados_2021_2024" / "alunos_artigos_2021_2024_final.csv" for b in bases]
    fontes += sorted(out.glob("alunos_artigos_*.csv")) + sorted(out.glob("artigos_docentes_*_enriquecido.csv"))
    for p in fontes:
        df = _ler(p)
        if df.empty or not {"doi", "fwci"} <= set(df.columns):
            continue
        for doi, fwci in zip(df["doi"].str.lower().str.strip(), df["fwci"]):
            if doi and str(fwci).strip() and doi not in mapa:
                mapa[doi] = fwci
    vazio = alunos["fwci"].astype(str).str.strip().eq("")
    alunos.loc[vazio, "fwci"] = alunos.loc[vazio, "doi"].str.lower().str.strip().map(mapa).fillna("")
    return alunos


def _fontes(cfg: AppConfig) -> dict[str, pd.DataFrame | Path | None]:
    out, ini, fim = Path(cfg.output_dir), cfg.ano_inicio, cfg.ano_fim
    bases = [MAIN_BRANCH_DIR, WORKSPACE_ROOT]
    docentes = _ler_janela(lambda i, f: [
        out / f"artigos_docentes_{i}_{f}_enriquecido.csv", out / f"artigos_docentes_{i}_{f}.csv",
        *[b / "resultados_2021_2024" / "artigos_docentes_2021_2024_enriquecido.csv" for b in bases if (i, f) == (2021, 2024)],
        *[b / "data" / "artigos_percentil_final.csv" for b in bases if i >= 2025],
    ], ini, fim)
    alunos = _ler_janela(lambda i, f: [
        out / f"alunos_artigos_{i}_{f}.csv",
        *[b / "resultados_2021_2024" / "alunos_artigos_2021_2024_final.csv" for b in bases if (i, f) == (2021, 2024)],
        *[b / "RPVM_2026_10_05" / "outputs" / "alunos_artigos_scival_completo.csv" for b in bases if i >= 2025],
    ], ini, fim)
    alunos = _completar_fwci(alunos, bases, out)
    orient = next((p for p in [out / "orientacoes_lattes.csv",
                               *[b / "RPVM_2026_10_05" / "outputs" / "orientacoes_lattes.csv" for b in bases]]
                   if p.exists()), None)
    return {"docentes": docentes, "alunos": alunos, "orientacoes": orient}


def _html_lattes(cfg: AppConfig, lattes_id: str) -> Path | None:
    if not lattes_id:
        return None
    pastas = [Path(cfg.lattes_dir)] if cfg.lattes_dir else []
    pastas += [b / d for b in (MAIN_BRANCH_DIR, WORKSPACE_ROOT) for d in ("data/lattes", "RPVM_2026_10_05/data/lattes")]
    return next((p / f"{lattes_id}.html" for p in pastas if (p / f"{lattes_id}.html").exists()), None)


@dataclass
class Avaliacao:
    fichas: pd.DataFrame
    lista: pd.DataFrame
    indicadores: dict
    alertas: list[str]
    docs: list[dict]          # base para a simulação
    artigos: list[ArtigoDisc]
    extras: dict = field(default_factory=dict)   # tabelas dos ângulos extras


def avaliar_corpo_docente(cfg: AppConfig, limiar_h: float, log: Log = print,
                          ate_ano: int | None = None) -> Avaliacao:
    """ate_ano: considera só os anos até ele (diagnóstico no meio do quadriênio)."""
    ini, fim = cfg.ano_inicio, cfg.ano_fim
    cad = carregar_cadastro(cfg, log)
    fontes = _fontes(cfg)
    casar = _Casador(cad["docente"].tolist())
    artigos = artigos_com_discentes(fontes["alunos"], fontes["docentes"], casar, ini, fim)
    orient = orientacoes_por_docente(fontes["orientacoes"], ini, fim).set_index("chave")
    log(f"{len(cad)} docentes no cadastro, {len(artigos)} artigos com discentes/egressos em {ini}-{fim}.")

    # produção total por docente (todas as coautorias)
    prod: dict[str, list[float | None]] = {}
    dd = no_periodo(fontes["docentes"], ini, fim)
    if not dd.empty and "professor" in dd.columns:
        for prof, fwci in zip(dd["professor"], dd.get("fwci", pd.Series([""] * len(dd)))):
            ck = casar(prof)
            if ck:
                prod.setdefault(ck, []).append(to_float(fwci))

    docs = []
    for _, r in cad.iterrows():
        ck = chave_nome(r["docente"])
        lat = perfil_lattes(_html_lattes(cfg, r["lattes_id"]), ini, fim)
        if not _html_lattes(cfg, r["lattes_id"]):
            lat["observacao_lattes"] = "HTML do Lattes não encontrado"
        docs.append({
            "nome": r["docente"], "chave": ck, "instituicao": r["instituicao"], "categoria": r["categoria"] or "permanente",
            "anos": [a for a in anos_permanente(r["anos_permanente"], ini, fim, r["categoria"])
                     if ate_ano is None or a <= ate_ano],
            "dedicacao": r["dedicacao"], "h": to_float(r["h_index"]), "fonte_h": r["fonte_h"],
            "ano_doutorado": lat["ano_doutorado"], "lattes": lat,
            "linhas": ex._linhas(r.get("linhas", "")),
            "html": _html_lattes(cfg, r["lattes_id"]),
        })

    assumidos = [r["docente"] for _, r in cad.iterrows()
                 if anos_assumidos(r["anos_permanente"], ini, fim, r["categoria"])]
    vagas = {d["chave"]: len(d["anos"]) for d in docs}
    ind241, detalhes = lista_241(vagas, artigos)
    ind_h = indicadores_h(docs, ini, fim, limiar_h)
    lista = pd.DataFrame(detalhes)
    nome_por_chave = {d["chave"]: d["nome"] for d in docs}
    if not lista.empty:
        lista.insert(0, "docente", lista.pop("docente_chave").map(nome_por_chave))

    linhas = []
    for d in docs:
        ck, lat = d["chave"], d["lattes"]
        meus = [a for a in artigos if ck in a.docentes]
        alocados = lista[lista["docente"] == d["nome"]] if not lista.empty else pd.DataFrame()
        o = orient.loc[ck] if ck in orient.index else None
        fw = [v for v in prod.get(ck, []) if v is not None]
        anos_dout = (fim - d["ano_doutorado"]) if d["ano_doutorado"] else None
        linhas.append({
            "docente": d["nome"],
            "instituicao": d["instituicao"],
            "categoria": d["categoria"],
            "anos_permanente": len(d["anos"]),
            "artigos_lattes": len(prod.get(ck, [])),
            "fwci_medio": round(sum(fw) / len(fw), 2) if fw else "",
            "artigos_com_discente": len(meus),
            "com_discente_F1_F2": sum(1 for a in meus if a.f and a.f <= 2),
            "com_discente_sem_FWCI": sum(1 for a in meus if not a.f),
            "vagas_2_4_1": len(d["anos"]),
            "vagas_preenchidas": len(alocados),
            "melhor_F": f"F{min(a.f for a in meus if a.f)}" if any(a.f for a in meus) else "-",
            "h_index": f"{d['h']:.0f}" if d["h"] is not None else "",
            "h_acima_limiar": "" if d["h"] is None else ("sim" if d["h"] >= limiar_h else "não"),
            "fonte_h": d["fonte_h"],
            "mestrado_concl": int(o["mestrado_concluido"]) if o is not None else 0,
            "doutorado_concl": int(o["doutorado_concluido"]) if o is not None else 0,
            "mestrado_andam": int(o["mestrado_andamento"]) if o is not None else 0,
            "doutorado_andam": int(o["doutorado_andamento"]) if o is not None else 0,
            "ano_doutorado": d["ano_doutorado"] or "",
            "anos_de_doutorado": anos_dout if anos_dout is not None else "",
            "inicio_carreira": "sim" if anos_dout is not None and anos_dout < 10 else "",
            "instituicao_doutorado": lat["instituicao_doutorado"],
            "doutorado_exterior": "sim" if lat["doutorado_exterior"] else "",
            "pos_doutorado": lat["pos_doutorado"],
            "bolsa_pq": lat["bolsa_pq"],
            "corpo_editorial": lat["corpo_editorial"],
            "premios_periodo": lat["premios_periodo"],
            "lattes_atualizado": lat["lattes_atualizado"],
            "dedicacao": d["dedicacao"],
        })
    fichas = pd.DataFrame(linhas)
    for d, n in zip(docs, fichas["artigos_com_discente"]):
        d["artigos_com_discente"] = int(n)

    # ---------------- ângulos extras (além da ficha) ----------------
    hoje = pd.Timestamp.now().date()
    alunos = ex.carregar_alunos(cfg.alunos_csv, casar, hoje)
    carga, res_carga, atrasados = ex.carga_orientacao(alunos, docs, ini, fim)
    tab_linhas, alertas_linhas = ex.cobertura_linhas(docs, alunos)
    pares, rede_doc, res_rede = ex.rede_colaboracao(fontes["docentes"], docs, casar, alunos, ini, fim)
    carga_por_nome = {r["docente"]: r for _, r in carga.iterrows()} if not carga.empty else {}
    lat_extra, risco = [], []
    for d in docs:
        e = ex.lattes_extras(d["html"], d["nome"], ini, fim)
        nivel, motivos = ex.risco_saida(d, e, carga_por_nome.get(d["nome"]), hoje.year, fim)
        lat_extra.append({"docente": d["nome"], **{k: v for k, v in e.items() if k != "ano_graduacao"}})
        risco.append({"docente": d["nome"], "categoria": d["categoria"], "instituicao": d["instituicao"],
                      "ano_doutorado": d["ano_doutorado"] or "",
                      "idade_estimada": (hoje.year - e["ano_graduacao"] + 23) if e["ano_graduacao"] else "",
                      "risco_saida": nivel, "motivos": motivos})
    tab_recursos = pd.DataFrame(lat_extra)
    tab_risco = pd.DataFrame(risco)
    tab_risco["_ordem"] = tab_risco["risco_saida"].map({"alto": 0, "médio": 1, "baixo": 2})
    tab_risco = tab_risco.sort_values(["_ordem", "docente"]).drop(columns="_ordem").reset_index(drop=True)

    perm = fichas[fichas["anos_permanente"] > 0]
    n_perm = len(perm)
    orientandos = int(perm[["mestrado_andam", "doutorado_andam"]].sum().sum()) if n_perm else 0
    inst_dout = perm["instituicao_doutorado"].replace("", pd.NA).dropna()
    indicadores = {
        "periodo": f"{ini}-{fim}" + (f" (anos até {ate_ano})" if ate_ano else ""),
        "permanentes_anos_assumidos": len(assumidos),
        "docentes_cadastrados": len(fichas),
        "permanentes": n_perm,
        "colaboradores": int((fichas["categoria"].str.lower() == "colaborador").sum()),
        **ind241,
        **{k: v for k, v in ind_h.items() if k != "docentes_sem_h"},
        "limiar_h": limiar_h,
        "orientandos_andamento_por_permanente": orientandos / n_perm if n_perm else 0.0,
        "pct_inicio_carreira": 100.0 * (perm["inicio_carreira"] == "sim").sum() / n_perm if n_perm else 0.0,
        "pct_doutorado_exterior": 100.0 * (perm["doutorado_exterior"] == "sim").sum() / n_perm if n_perm else 0.0,
        "instituicoes_doutorado_distintas": int(inst_dout.nunique()),
        "maior_concentracao_doutorado": (f"{inst_dout.value_counts().index[0]} ({inst_dout.value_counts().iloc[0]})"
                                         if not inst_dout.empty else ""),
        "pct_bolsa_pq": 100.0 * (perm["bolsa_pq"] != "").sum() / n_perm if n_perm else 0.0,
    }
    chaves_perm = set(perm["docente"])
    rec_perm = tab_recursos[tab_recursos["docente"].isin(chaves_perm)] if not tab_recursos.empty else tab_recursos
    risco_perm = tab_risco[tab_risco["docente"].isin(chaves_perm)]
    extras_ind = {
        "carga": res_carga,
        "rede": res_rede,
        "recursos": {
            "projetos_periodo": int(rec_perm["projetos_periodo"].sum()) if not rec_perm.empty else 0,
            "permanentes_coordenando_projeto": int((rec_perm["projetos_coordenados"] > 0).sum()) if not rec_perm.empty else 0,
            "permanentes_com_projeto_financiado": int((rec_perm["projetos_financiados"] > 0).sum()) if not rec_perm.empty else 0,
            "projetos_com_empresa": int(rec_perm["projetos_com_empresa"].sum()) if not rec_perm.empty else 0,
            "patentes_periodo": int(rec_perm["patentes_periodo"].sum()) if not rec_perm.empty else 0,
            "software_registrado_periodo": int(rec_perm["software_registrado_periodo"].sum()) if not rec_perm.empty else 0,
            "producao_tecnica_periodo": int(rec_perm["producao_tecnica_periodo"].sum()) if not rec_perm.empty else 0,
            "financiadores": sorted({f for v in rec_perm.get("financiadores", []) for f in str(v).split("; ") if f}),
        },
        "risco": {
            "alto": risco_perm.loc[risco_perm["risco_saida"] == "alto", "docente"].tolist(),
            "medio": risco_perm.loc[risco_perm["risco_saida"] == "médio", "docente"].tolist(),
        },
    }

    alertas = []
    for _, f in perm.iterrows():
        if f["vagas_preenchidas"] < f["vagas_2_4_1"]:
            alertas.append(f"{f['docente']}: {f['vagas_preenchidas']} de {f['vagas_2_4_1']} vagas do 2.4.1 preenchidas "
                           f"({f['artigos_com_discente']} artigos com discente/egresso).")
        if alunos.empty and f["mestrado_andam"] + f["doutorado_andam"] == 0:
            alertas.append(f"{f['docente']}: nenhum orientando em andamento no PPG-PO segundo o Lattes.")
    sem_fwci = sum(1 for a in artigos if not a.f)
    if sem_fwci:
        alertas.insert(0, f"{sem_fwci} artigos com discente/egresso estão sem FWCI e não entram na lista do 2.4.1. "
                          "Rode o Passo 2 (Scopus + SciVal) da Coleta Automática para completar.")
    if ate_ano is None and ini <= pd.Timestamp.now().year < fim:
        alertas.insert(0, f"Quadriênio {ini}-{fim} em andamento: vagas dos anos futuros aparecem como nulas.")
    if assumidos:
        alertas.insert(0, f"{len(assumidos)} permanentes sem anos de {ini}-{fim} no cadastro foram considerados "
                          f"permanentes em todo o quadriênio (continuam de {ini - 1}). Confira em 'Editar cadastro'.")
    if ind_h["docentes_sem_h"]:
        alertas.append(f"Sem índice h no cadastro ({len(ind_h['docentes_sem_h'])}): use 'Buscar índice h' ou preencha corpo_docente.csv.")
    for d in docs:
        if d["lattes"].get("observacao_lattes"):
            alertas.append(f"{d['nome']}: {d['lattes']['observacao_lattes']} (lattes_id {cad.loc[cad['docente'] == d['nome'], 'lattes_id'].iloc[0] or 'vazio'}).")

    if res_carga:
        for n in res_carga["permanentes_sem_orientandos"]:
            alertas.append(f"{n}: nenhum orientando ativo no cadastro de alunos.")
        for n in res_carga["docentes_carga_alta"]:
            alertas.append(f"{n}: carga de orientação alta (muitos alunos ativos).")
        if res_carga["pct_ativos_com_prazo_vencido"] >= 20:
            alertas.append(f"{res_carga['pct_ativos_com_prazo_vencido']:.0f}% dos alunos ativos estão com o prazo de defesa vencido.")
    alertas += alertas_linhas
    for n in res_rede.get("permanentes_sem_coautoria_interna", []):
        alertas.append(f"{n}: nenhum artigo com outro docente do programa no período.")
    for n in extras_ind["risco"]["alto"]:
        motivo = tab_risco.loc[tab_risco["docente"] == n, "motivos"].iloc[0]
        alertas.append(f"{n}: risco alto de saída ({motivo}).")

    extras = {"carga": carga, "atrasados": atrasados, "linhas": tab_linhas, "pares": pares,
              "rede": rede_doc, "recursos": tab_recursos, "risco": tab_risco, "indicadores": extras_ind}

    pasta = Path(cfg.output_dir) / f"corpo_docente_{ini}_{fim}"
    pasta.mkdir(parents=True, exist_ok=True)
    fichas.to_csv(pasta / "fichas_docentes.csv", index=False, encoding="utf-8-sig")
    lista.to_csv(pasta / "lista_2_4_1_docentes.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame([{k: v for k, v in indicadores.items() if not isinstance(v, dict)}]).to_csv(
        pasta / "indicadores_programa.csv", index=False, encoding="utf-8-sig")
    for nome_t in ("carga", "atrasados", "linhas", "pares", "rede", "recursos", "risco"):
        extras[nome_t].to_csv(pasta / f"{nome_t}.csv", index=False, encoding="utf-8-sig")
    log(f"Resultados gravados em {pasta}")
    return Avaliacao(fichas, lista, indicadores, alertas, docs, artigos, extras)


# ==============================================================================
# Simulador de expansão / saída de docentes
# ==============================================================================

@dataclass
class DocenteHipotetico:
    nome: str
    anos: int = 4
    h: float | None = None
    artigos_por_ano: int = 1   # artigos com discente/egresso por ano
    faixa_f: int = 3
    faixa_p: int = 3
    ano_doutorado: int | None = None


def simular(base: Avaliacao, cfg: AppConfig, limiar_h: float,
            remover: list[str] | None = None, novos: list[DocenteHipotetico] | None = None) -> pd.DataFrame:
    """Compara os indicadores atuais com o cenário (remoções e entradas)."""
    ini, fim = cfg.ano_inicio, cfg.ano_fim
    rem = {chave_nome(n) for n in (remover or [])}
    docs = [d for d in base.docs if d["chave"] not in rem]
    artigos = [ArtigoDisc(a.doi, a.titulo, a.ano, a.f, a.p, set(a.docentes) - rem) for a in base.artigos]
    for i, n in enumerate(novos or []):
        ck = f"__novo_{i}_{chave_nome(n.nome)}"
        ultimo = max((a for d in base.docs for a in d["anos"]), default=fim)
        anos = [a for a in range(ultimo - n.anos + 1, ultimo + 1) if a >= ini]
        docs.append({"nome": n.nome, "chave": ck, "anos": anos, "h": n.h, "ano_doutorado": n.ano_doutorado})
        for a in anos:
            for k in range(n.artigos_por_ano):
                artigos.append(ArtigoDisc(f"{ck}_{a}_{k}", "hipotético", a, n.faixa_f, n.faixa_p, {ck}))

    def pacote(ds, arts):
        i241, _ = lista_241({d["chave"]: len(d["anos"]) for d in ds}, [a for a in arts if a.docentes])
        ih = indicadores_h(ds, ini, fim, limiar_h)
        return {
            "Permanentes": sum(1 for d in ds if d["anos"]),
            "NP (vagas 2.4.1)": i241["NP"],
            "Entradas nulas na amostra 60%": i241["nulas_amostra"],
            "IBAD": i241["IBAD"], "IBPD": i241["IBPD"], "IND 2.4.1": i241["IND_2.4.1"],
            "h2 médio (2.4.2)": ih["h2_medio"],
            f"% com h >= {limiar_h:g} (2.4.3)": ih["pct_h_acima_medio"],
        }

    antes = pacote(base.docs, base.artigos)
    depois = pacote(docs, artigos)
    return pd.DataFrame({
        "indicador": list(antes),
        "atual": [round(v, 3) for v in antes.values()],
        "cenário": [round(v, 3) for v in depois.values()],
        "diferença": [round(depois[k] - antes[k], 3) for k in antes],
    })
