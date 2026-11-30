"""Cálculos do '🧭 Painel Geral': panorama de tudo o que o app coleta, por quadriênio.

Para cada quadriênio (o anterior e o atual) reúne:
- a conferência da coleta (de onde veio cada dado e quantos registros caem no período);
- os números do corpo docente (cadastro, produção, item 2.4.1, índice h, formação, orientação,
  linhas, colaboração, projetos, risco de saída), usando a mesma avaliação da aba 👥 Corpo Docente;
- os números do corpo discente (ingressos, titulações, tempo até a defesa, desligamentos,
  bolsas, sanduíche, publicações com alunos, teses e dissertações no Sophia);
- uma tabela ano a ano.

Este módulo não depende da interface: `montar_painel` devolve só dados.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pandas as pd

from app_capes import corpo_docente as cd
from app_capes import corpo_docente_extras as ex
from app_capes.collectors import faixa_fwci_str, to_float
from app_capes.config import AppConfig

Log = Callable[[str], None]


# ==============================================================================
# Estruturas devolvidas para a interface
# ==============================================================================

@dataclass
class Quadrienio:
    ini: int
    fim: int
    ate: int | None  # último ano considerado quando o quadriênio está em andamento

    @property
    def rotulo(self) -> str:
        return f"{self.ini}–{self.fim}"

    @property
    def rotulo_longo(self) -> str:
        return self.rotulo + (f" (parcial, até {self.ate})" if self.ate else "")

    @property
    def ultimo(self) -> int:
        return self.ate or self.fim

    @property
    def anos(self) -> int:
        return self.ultimo - self.ini + 1


@dataclass
class Linha:
    nome: str
    ajuda: str
    valores: list[str]
    numeros: list[float | None]
    melhor: str | None = None   # "maior", "menor" ou None (só informativo)
    total: bool = False         # contagem que cresce com o tempo: compara pelo ritmo anual


@dataclass
class Secao:
    chave: str
    titulo: str
    linhas: list[Linha] = field(default_factory=list)


@dataclass
class Checagem:
    fonte: str
    ajuda: str
    status: list[str]   # "ok", "alerta", "falta" (um por quadriênio)
    textos: list[str]


@dataclass
class Painel:
    quadrienios: list[Quadrienio]
    coleta: list[Checagem]
    secoes: list[Secao]
    por_ano: pd.DataFrame
    avisos: list[str]


def quadrienios_padrao(hoje: dt.date | None = None) -> list[Quadrienio]:
    """O quadriênio anterior (completo) e o atual (parcial até o ano de hoje)."""
    ano = (hoje or dt.date.today()).year
    atual = 2021 + 4 * ((ano - 2021) // 4)
    res = []
    for ini in (atual - 4, atual):
        fim = ini + 3
        res.append(Quadrienio(ini, fim, ano if ini <= ano < fim else None))
    return res


# ==============================================================================
# Formatação (padrão brasileiro)
# ==============================================================================

def _br(v: float | None, casas: int = 1) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _int(v: float | None) -> str:
    return "—" if v is None else _br(v, 0)


def _pct(v: float | None) -> str:
    return "—" if v is None else _br(v, 0) + "%"


def _frac(a: int, b: int) -> float | None:
    return 100.0 * a / b if b else None


# ==============================================================================
# Cadastro de alunos (dados brutos, para ingressos, bolsas, sexo e sanduíche)
# ==============================================================================

def _ano_semestre(valor: object) -> int | None:
    m = re.search(r"(\d{4})\s*/\s*[12]", str(valor or ""))
    return int(m.group(1)) if m else None


def _anos_sanduiche(valor: object) -> tuple[int, int] | None:
    anos = [int(a) for a in re.findall(r"(?:19|20)\d{2}", str(valor or ""))]
    return (min(anos), max(anos)) if anos else None


def carregar_discentes(alunos_csv: str | Path | None) -> pd.DataFrame:
    """Uma linha por aluno regular de mestrado/doutorado (mesmo filtro da aba 👥 Corpo Docente)."""
    if not alunos_csv or not Path(alunos_csv).exists():
        return pd.DataFrame()
    a = pd.read_csv(alunos_csv, encoding="utf-8-sig", dtype=str).fillna("")
    a = a[a["Nível"].isin(ex.NIVEIS) & (a.get("Tipo", "Regular") != "Especial")].copy()
    linhas = []
    for _, r in a.iterrows():
        defesa = ex._data(r.get("Data defesa"))
        ano_def = defesa.year if defesa else (int(to_float(r.get("Defesa"))) if to_float(r.get("Defesa")) else None)
        inicio = ex._data(r.get("Data da admissão regular")) or ex._semestre(r.get("Admissão regular")) \
            or ex._semestre(r.get("Entrada"))
        situacao = r.get("Situação", "")
        meses = None
        if situacao == "Egresso" and inicio and (defesa or ano_def):
            meses = ex._meses(inicio, defesa or dt.date(ano_def, 7, 1))
        sand = _anos_sanduiche(r.get("Período sanduíche")) if r.get("Sanduíche exterior?") == "checked" else None
        linhas.append({
            "aluno": r.get("Name", ""),
            "nivel": ex.NIVEIS[r["Nível"]],
            "situacao": situacao,
            "ano_entrada": _ano_semestre(r.get("Entrada")) or (inicio.year if inicio else None),
            "ano_defesa": ano_def if situacao == "Egresso" else None,
            "meses_ate_defesa": round(meses, 1) if meses is not None and meses > 0 else None,
            "bolsista": bool(r.get("Bolsista", "").strip()) and "desist" not in r.get("Bolsista", "").lower(),
            "sexo": r.get("Sexo", ""),
            "sanduiche": r.get("Sanduíche exterior?") == "checked",
            "sanduiche_ini": sand[0] if sand else None,
            "sanduiche_fim": sand[1] if sand else None,
        })
    return pd.DataFrame(linhas)


def _sophia(cfg: AppConfig) -> pd.DataFrame:
    for p in (Path(cfg.output_dir) / "teses_dissertacoes_sophia.csv", Path(cfg.materiais_csv or "")):
        if cfg.output_dir and p.is_file():
            try:
                df = pd.read_csv(p, encoding="utf-8-sig", dtype=str).fillna("")
            except Exception:  # noqa: BLE001
                continue
            df = df[df.get("material", pd.Series(dtype=str)).str.contains("Dissertação|Tese", case=False, regex=True)].copy()
            df["ano_n"] = df["ano"].map(lambda v: int(m.group(0)) if (m := re.search(r"(?:19|20)\d{2}", str(v))) else None)
            df["tipo"] = df["material"].map(lambda m: "tese" if "tese" in m.lower() else "dissertacao")
            df.attrs["arquivo"] = str(p)
            return df
    return pd.DataFrame()


# ==============================================================================
# Contagens auxiliares
# ==============================================================================

def _anos_serie(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float)
    return pd.to_numeric(df.apply(cd.ano_registro, axis=1), errors="coerce")


def _artigos_unicos(df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    chave = df["doi"].str.strip().str.lower() if "doi" in df.columns else pd.Series([""] * len(df), index=df.index)
    titulo = df.get("artigo", pd.Series([""] * len(df), index=df.index)).str.strip().str.lower()
    return int(chave.where(chave != "", "t:" + titulo).nunique())


def _producao(docentes: pd.DataFrame, q: Quadrienio, sem_ano: bool = True) -> dict:
    """Artigos dos docentes no quadriênio, cobertura de FWCI e faixas F."""
    if docentes.empty:
        return {"arquivo": "", "total_arquivo": 0, "no_periodo": 0, "fora": 0, "sem_ano": 0,
                "unicos": 0, "com_fwci": 0, "fwci_medio": None, "pct_f1_f2": None}
    anos = _anos_serie(docentes)
    dentro = docentes[anos.between(q.ini, q.ultimo) | (anos.isna() & sem_ano)]
    if "doi" in dentro.columns:
        dentro = dentro.assign(_k=dentro["doi"].str.strip().str.lower())
        tit = dentro["artigo"].str.lower() if "artigo" in dentro.columns else pd.Series("", index=dentro.index)
        dentro = dentro.assign(_k=dentro["_k"].where(dentro["_k"] != "", "t:" + tit))
        unicos = dentro.drop_duplicates("_k")
    else:
        unicos = dentro
    fw = pd.to_numeric(unicos.get("fwci", pd.Series(dtype=str)), errors="coerce")
    faixas = fw.dropna().map(lambda v: cd._faixa(faixa_fwci_str(v)))
    return {
        "arquivo": docentes.attrs.get("arquivo", ""),
        "total_arquivo": len(docentes),
        "no_periodo": len(dentro),
        "fora": int((anos.notna() & ~anos.between(q.ini, q.ultimo)).sum()),
        "sem_ano": int(anos.isna().sum()),
        "unicos": len(unicos),
        "com_fwci": int(fw.notna().sum()),
        "fwci_medio": float(fw.mean()) if fw.notna().any() else None,
        "pct_f1_f2": _frac(int((faixas <= 2).sum()), int(faixas.notna().sum())),
    }


def _com_alunos(alunos_art: pd.DataFrame, q: Quadrienio, sem_ano: bool = True) -> dict:
    if alunos_art.empty:
        return {"arquivo": "", "total_arquivo": 0, "fora": 0, "artigos": 0, "alunos": 0, "primeiro_autor": 0}
    anos = _anos_serie(alunos_art)
    dentro = alunos_art[anos.between(q.ini, q.ultimo) | (anos.isna() & sem_ano)]
    nome_col = "aluno" if "aluno" in dentro.columns else None
    prim = 0
    if "primeiro_autor" in dentro.columns:
        p = dentro[dentro["primeiro_autor"].astype(str).str.lower().isin(("1", "true", "sim"))]
        prim = _artigos_unicos(p)
    return {
        "arquivo": alunos_art.attrs.get("arquivo", ""),
        "total_arquivo": len(alunos_art),
        "fora": int((anos.notna() & ~anos.between(q.ini, q.ultimo)).sum()),
        "artigos": _artigos_unicos(dentro),
        "alunos": int(dentro[nome_col].nunique()) if nome_col else 0,
        "primeiro_autor": prim,
    }


def _discentes(al: pd.DataFrame, q: Quadrienio, hoje: dt.date) -> dict:
    if al.empty:
        return {}
    entre = lambda s: s.notna() & s.between(q.ini, q.ultimo)  # noqa: E731
    ing = al[entre(al["ano_entrada"])]
    tit = al[entre(al["ano_defesa"])]
    sexo = ing[ing["sexo"].isin(["Feminino", "Masculino"])]
    sand = al[al["sanduiche"] & al["sanduiche_ini"].notna()
              & (al["sanduiche_ini"] <= q.ultimo) & (al["sanduiche_fim"] >= q.ini)]
    mm = tit.loc[tit["nivel"] == "M", "meses_ate_defesa"].dropna()
    md = tit.loc[tit["nivel"] == "D", "meses_ate_defesa"].dropna()
    atual = q.ini <= hoje.year <= q.fim
    ativos = al[al["situacao"] == "Ativo"]
    return {
        "ing_m": int((ing["nivel"] == "M").sum()), "ing_d": int((ing["nivel"] == "D").sum()),
        "tit_m": int((tit["nivel"] == "M").sum()), "tit_d": int((tit["nivel"] == "D").sum()),
        "meses_m": float(mm.mean()) if not mm.empty else None,
        "meses_d": float(md.mean()) if not md.empty else None,
        "deslig": int((ing["situacao"] == "Desligado").sum()), "ing": len(ing),
        "bolsa": int(ing["bolsista"].sum()),
        "fem": int((sexo["sexo"] == "Feminino").sum()), "com_sexo": len(sexo),
        "sanduiche": len(sand),
        "ativos": len(ativos) if atual else None,
        "ativos_m": int((ativos["nivel"] == "M").sum()) if atual else None,
        "ativos_d": int((ativos["nivel"] == "D").sum()) if atual else None,
    }


# ==============================================================================
# Montagem do painel
# ==============================================================================

def montar_painel(cfg: AppConfig, limiar_h: float = 15.0, log: Log = print,
                  quadrienios: list[Quadrienio] | None = None, hoje: dt.date | None = None) -> Painel:
    hoje = hoje or dt.date.today()
    qs = quadrienios or quadrienios_padrao(hoje)
    discentes = carregar_discentes(cfg.alunos_csv)
    sophia = _sophia(cfg)
    orient_csv = cd._fontes(cfg)["orientacoes"]

    avs, prods, alus, disc, cadastros, h_ok = [], [], [], [], [], []
    for q in qs:
        log(f"Painel Geral: lendo {q.rotulo_longo}...")
        cq = dataclasses.replace(cfg, ano_inicio=q.ini, ano_fim=q.fim)
        av = cd.avaliar_corpo_docente(cq, limiar_h, log=lambda _m: None, ate_ano=q.ate)
        fontes = cd._fontes(cq)
        avs.append(av)
        prods.append(_producao(fontes["docentes"], q))
        alus.append(_com_alunos(fontes["alunos"], q))
        disc.append(_discentes(discentes, q, hoje))
        cad = cd.carregar_cadastro(cq, log=lambda _m: None)
        cadastros.append(cad)
        h_ok.append(int(pd.to_numeric(cad["h_index"], errors="coerce").notna().sum()))

    n = len(qs)
    col = lambda f: [f(i) for i in range(n)]  # noqa: E731

    # ------------------------------------------------------------ conferência da coleta
    coleta: list[Checagem] = []

    def arq(p: str) -> str:
        return Path(p).name if p else "nenhum arquivo"

    st, tx = [], []
    for i, q in enumerate(qs):
        ind = avs[i].indicadores
        assumidos = int(ind.get("permanentes_anos_assumidos", 0))
        verificar = int((cadastros[i]["categoria"].str.lower() == "verificar").sum())
        t = f"{ind['permanentes']} permanentes, {ind['colaboradores']} colaboradores"
        if assumidos:
            t += f"; {assumidos} sem anos de {q.ini}–{q.fim} (assumidos como continuação de {q.ini - 1})"
        if verificar:
            t += f"; {verificar} com categoria 'verificar'"
        st.append("falta" if ind["permanentes"] == 0 else "alerta" if assumidos or verificar else "ok")
        tx.append(t)
    coleta.append(Checagem(
        "Cadastro do corpo docente", "Arquivo corpo_docente.csv (botão 📝 Editar cadastro na aba 👥 Corpo Docente). "
        "A coluna 'anos_permanente' diz em quais anos cada docente conta como permanente em cada quadriênio. "
        "Se ela só traz os anos do quadriênio anterior, o painel considera que o docente continua permanente.",
        st, tx))

    st, tx = [], []
    for p in prods:
        if not p["total_arquivo"]:
            st.append("falta"); tx.append("Nenhum artigo coletado. Rode a 🚀 Coleta Automática para este quadriênio.")
            continue
        t = f"{p['unicos']} artigos no período ({arq(p['arquivo'])})"
        if p["fora"]:
            t += f"; {p['fora']} linhas de outros anos foram ignoradas"
        if p["sem_ano"]:
            t += f"; {p['sem_ano']} sem ano (mantidas)"
        st.append("alerta" if p["sem_ano"] > 0.2 * p["total_arquivo"] else "ok"); tx.append(t)
    coleta.append(Checagem("Artigos dos docentes (Lattes)", "Artigos publicados pelos docentes. Só entram os "
                           "anos do quadriênio; artigos sem ano no arquivo são mantidos porque não dá para saber.",
                           st, tx))

    st, tx = [], []
    for p in prods:
        if not p["unicos"]:
            st.append("falta"); tx.append("Sem artigos para medir."); continue
        pct = 100.0 * p["com_fwci"] / p["unicos"]
        st.append("ok" if pct >= 80 else "alerta" if pct >= 40 else "falta")
        tx.append(f"FWCI em {p['com_fwci']} de {p['unicos']} artigos ({_pct(pct)})"
                  + ("" if pct >= 80 else ". Rode o Passo 2 (Scopus + SciVal) com a VPN da UNIFESP/ITA."))
    coleta.append(Checagem("Métricas Scopus/SciVal (FWCI)", "O FWCI decide a faixa F1–F8 de cada artigo no item "
                           "2.4.1. Artigo sem FWCI não entra na lista da CAPES.", st, tx))

    st, tx = [], []
    for a in alus:
        if not a["total_arquivo"]:
            st.append("falta"); tx.append("Nenhum artigo com aluno coletado. Rode o Passo 3 da Coleta Automática."); continue
        t = f"{a['artigos']} artigos com {a['alunos']} alunos/egressos ({arq(a['arquivo'])})"
        if a["fora"]:
            t += f"; {a['fora']} linhas de outros anos foram ignoradas"
        st.append("ok"); tx.append(t)
    coleta.append(Checagem("Artigos com alunos (SciVal)", "Artigos dos docentes em que um aluno ou egresso do "
                           "programa é coautor. Base do item 2.4.1.", st, tx))

    st, tx = [], []
    for i, q in enumerate(qs):
        fich = avs[i].fichas
        conc = int(fich[["mestrado_concl", "doutorado_concl"]].sum().sum()) if not fich.empty else 0
        if not orient_csv:
            st.append("falta"); tx.append("Arquivo orientacoes_lattes.csv não encontrado."); continue
        st.append("ok"); tx.append(f"{conc} orientações concluídas no PPG-PO no período ({arq(str(orient_csv))})")
    coleta.append(Checagem("Orientações (Lattes)", "Orientações de mestrado e doutorado declaradas no Lattes dos "
                           "docentes. As concluídas são contadas pelo ano de conclusão; as 'em andamento' são as de hoje.",
                           st, tx))

    st, tx = [], []
    for i, q in enumerate(qs):
        d = disc[i]
        if not d:
            st.append("falta"); tx.append("Cadastro de alunos não configurado (⚙️ API Key & Arquivos)."); continue
        st.append("ok" if d["ing"] else "alerta")
        tx.append(f"{d['ing']} ingressos e {d['tit_m'] + d['tit_d']} defesas no período (ALUNOS-Completo.csv)")
    coleta.append(Checagem("Cadastro de alunos", "Planilha da secretaria com todos os alunos regulares. Ingressos "
                           "contam pelo semestre de entrada; defesas pela data da defesa.", st, tx))

    st, tx = [], []
    for q in qs:
        if sophia.empty:
            st.append("falta"); tx.append("Sem arquivo do Sophia. Rode o Passo 4 da Coleta Automática."); continue
        s = sophia[sophia["ano_n"].between(q.ini, q.ultimo)]
        st.append("ok" if len(s) else "alerta")
        tx.append(f"{len(s)} teses/dissertações no período ({arq(sophia.attrs.get('arquivo', ''))})")
    coleta.append(Checagem("Teses e dissertações (Sophia/ITA)", "Trabalhos depositados na biblioteca do ITA, "
                           "contados pelo ano do documento.", st, tx))

    coleta.append(Checagem(
        "Índice h (SciVal)", "Índice h de cada docente, buscado no SciVal/Scopus com a VPN (aba 👥 Corpo Docente → "
        "🔎 Buscar índice h). É o mesmo valor para os dois quadriênios: é o índice de hoje.",
        ["ok" if h else "falta" for h in h_ok],
        [f"{h} de {len(c)} docentes com índice h" if h else "Ainda não buscado (precisa da VPN)."
         for h, c in zip(h_ok, cadastros)]))

    # ------------------------------------------------------------ corpo docente
    def ind(i: int, k: str, padrao=0.0):
        return avs[i].indicadores.get(k, padrao)

    def ext(i: int, grupo: str, k: str, padrao=0):
        return avs[i].extras.get("indicadores", {}).get(grupo, {}).get(k, padrao)

    sem_h = [h == 0 for h in h_ok]
    doc = Secao("docente", "👥  Corpo docente")
    L = doc.linhas.append
    L(Linha("Docentes no cadastro", "Todos os nomes do cadastro do corpo docente.",
            col(lambda i: _int(ind(i, "docentes_cadastrados"))), col(lambda i: ind(i, "docentes_cadastrados"))))
    L(Linha("Permanentes", "Docentes com pelo menos um ano como permanente no quadriênio.",
            col(lambda i: _int(ind(i, "permanentes"))), col(lambda i: ind(i, "permanentes")), "maior"))
    L(Linha("Colaboradores", "Docentes marcados como colaboradores no cadastro.",
            col(lambda i: _int(ind(i, "colaboradores"))), col(lambda i: ind(i, "colaboradores"))))
    L(Linha("Artigos publicados", "Artigos únicos (por DOI) dos docentes no quadriênio.",
            col(lambda i: _int(prods[i]["unicos"])), col(lambda i: prods[i]["unicos"]), "maior", True))
    L(Linha("Artigos por permanente ao ano", "Artigos publicados ÷ permanentes ÷ anos considerados.",
            col(lambda i: _br(prods[i]["unicos"] / ind(i, "permanentes") / qs[i].anos) if ind(i, "permanentes") else "—"),
            col(lambda i: prods[i]["unicos"] / ind(i, "permanentes") / qs[i].anos if ind(i, "permanentes") else None),
            "maior"))
    L(Linha("FWCI médio", "Impacto normalizado do Scopus/SciVal: 1,0 = média mundial da área. Só conta "
            "artigos com FWCI coletado.", col(lambda i: _br(prods[i]["fwci_medio"], 2)),
            col(lambda i: prods[i]["fwci_medio"]), "maior"))
    L(Linha("Artigos nas faixas F1–F2", "Percentual dos artigos com FWCI que estão nas duas melhores faixas da ficha.",
            col(lambda i: _pct(prods[i]["pct_f1_f2"])), col(lambda i: prods[i]["pct_f1_f2"]), "maior"))
    L(Linha("Artigos com aluno ou egresso", "Artigos de docentes com coautoria de discentes/egressos (base do 2.4.1).",
            col(lambda i: _int(len(avs[i].artigos))), col(lambda i: len(avs[i].artigos)), "maior", True))
    L(Linha("Vagas do 2.4.1 preenchidas", "A CAPES reserva uma vaga por permanente por ano e conta as 60% melhores "
            "(NP60). Mostra quantas dessas vagas têm artigo com aluno.",
            col(lambda i: f"{int(ind(i, 'preenchidas'))} de {int(ind(i, 'NP60'))}" if ind(i, "NP60") else "—"),
            col(lambda i: _frac(int(ind(i, "preenchidas")), int(ind(i, "NP60")))), "maior"))
    L(Linha("Nota do item 2.4.1", "Índice calculado como na ficha (IBAD/IBPD). Quadriênio em andamento: os anos "
            "futuros ainda não contam.", col(lambda i: _br(ind(i, "IND_2.4.1"), 3)),
            col(lambda i: ind(i, "IND_2.4.1")), "maior"))
    L(Linha("h2 do programa (2.4.2)", "Maior N tal que N permanentes têm índice h ≥ N. Precisa do índice h.",
            col(lambda i: "—" if sem_h[i] else _br(ind(i, "h2_medio"), 1)),
            col(lambda i: None if sem_h[i] else ind(i, "h2_medio")), "maior"))
    L(Linha(f"Permanentes com h ≥ {limiar_h:g} (2.4.3)", "Percentual dos permanentes acima do limiar da área "
            "(provisório até a CAPES divulgar).",
            col(lambda i: "—" if sem_h[i] else _pct(ind(i, "pct_h_acima_medio"))),
            col(lambda i: None if sem_h[i] else ind(i, "pct_h_acima_medio")), "maior"))
    L(Linha("Início de carreira", "Permanentes com menos de 10 anos de doutorado.",
            col(lambda i: _pct(ind(i, "pct_inicio_carreira"))), col(lambda i: ind(i, "pct_inicio_carreira"))))
    L(Linha("Doutorado no exterior", "Permanentes que fizeram o doutorado fora do Brasil (Lattes).",
            col(lambda i: _pct(ind(i, "pct_doutorado_exterior"))), col(lambda i: ind(i, "pct_doutorado_exterior")), "maior"))
    L(Linha("Bolsa de produtividade CNPq", "Permanentes com bolsa PQ ou DT declarada no Lattes.",
            col(lambda i: _pct(ind(i, "pct_bolsa_pq"))), col(lambda i: ind(i, "pct_bolsa_pq")), "maior"))
    L(Linha("Orientações concluídas (Lattes)", "Mestrados e doutorados concluídos no PPG-PO no período, segundo o Lattes.",
            col(lambda i: _int(int(avs[i].fichas[["mestrado_concl", "doutorado_concl"]].sum().sum()))),
            col(lambda i: int(avs[i].fichas[["mestrado_concl", "doutorado_concl"]].sum().sum())), "maior", True))
    L(Linha("Linhas de pesquisa cobertas", "Linhas de pesquisa com pelo menos um permanente.",
            col(lambda i: _int(len(avs[i].extras.get("linhas", pd.DataFrame())))),
            col(lambda i: len(avs[i].extras.get("linhas", pd.DataFrame())))))
    L(Linha("Pares de docentes coautores", "Duplas de permanentes que publicaram juntas no período (colaboração interna).",
            col(lambda i: _int(ext(i, "rede", "pares_de_coautores"))), col(lambda i: ext(i, "rede", "pares_de_coautores")),
            "maior", True))
    L(Linha("Permanentes sem coautoria interna", "Permanentes sem nenhum artigo com outro docente do programa.",
            col(lambda i: _int(len(ext(i, "rede", "permanentes_sem_coautoria_interna", [])))),
            col(lambda i: len(ext(i, "rede", "permanentes_sem_coautoria_interna", []))), "menor"))
    L(Linha("Projetos de pesquisa", "Projetos no período declarados no Lattes dos permanentes.",
            col(lambda i: _int(ext(i, "recursos", "projetos_periodo"))), col(lambda i: ext(i, "recursos", "projetos_periodo")),
            "maior", True))
    L(Linha("Permanentes com projeto financiado", "Permanentes com ao menos um projeto com financiador (FAPESP, CNPq...).",
            col(lambda i: _int(ext(i, "recursos", "permanentes_com_projeto_financiado"))),
            col(lambda i: ext(i, "recursos", "permanentes_com_projeto_financiado")), "maior"))
    L(Linha("Patentes e softwares registrados", "Soma de patentes e softwares registrados no período (Lattes).",
            col(lambda i: _int(ext(i, "recursos", "patentes_periodo") + ext(i, "recursos", "software_registrado_periodo"))),
            col(lambda i: ext(i, "recursos", "patentes_periodo") + ext(i, "recursos", "software_registrado_periodo")),
            "maior", True))
    L(Linha("Risco alto de saída", "Permanentes com risco alto de deixar o programa (aposentadoria, vínculo). "
            "Estimativa de hoje: igual nos dois quadriênios.",
            col(lambda i: _int(len(ext(i, "risco", "alto", [])))), col(lambda i: len(ext(i, "risco", "alto", []))), "menor"))

    # ------------------------------------------------------------ corpo discente
    dis = Secao("discente", "🎓  Corpo discente")
    D = dis.linhas.append
    g = lambda i, k: disc[i].get(k) if disc[i] else None  # noqa: E731
    if any(disc):
        D(Linha("Ingressantes no mestrado", "Alunos regulares que entraram no período (semestre de entrada).",
                col(lambda i: _int(g(i, "ing_m"))), col(lambda i: g(i, "ing_m")), "maior", True))
        D(Linha("Ingressantes no doutorado", "Inclui doutorado direto.",
                col(lambda i: _int(g(i, "ing_d"))), col(lambda i: g(i, "ing_d")), "maior", True))
        D(Linha("Mestres titulados", "Defesas de mestrado no período (data da defesa no cadastro).",
                col(lambda i: _int(g(i, "tit_m"))), col(lambda i: g(i, "tit_m")), "maior", True))
        D(Linha("Doutores titulados", "Defesas de doutorado no período.",
                col(lambda i: _int(g(i, "tit_d"))), col(lambda i: g(i, "tit_d")), "maior", True))
        D(Linha("Tempo médio até a defesa (mestrado)", "Meses entre a admissão e a defesa, para quem defendeu no período.",
                col(lambda i: (_br(g(i, "meses_m"), 0) + " meses") if g(i, "meses_m") else "—"),
                col(lambda i: g(i, "meses_m")), "menor"))
        D(Linha("Tempo médio até a defesa (doutorado)", "Meses entre a admissão e a defesa, para quem defendeu no período.",
                col(lambda i: (_br(g(i, "meses_d"), 0) + " meses") if g(i, "meses_d") else "—"),
                col(lambda i: g(i, "meses_d")), "menor"))
        D(Linha("Desligados entre os ingressantes", "Percentual dos que entraram no período e já foram desligados (evasão).",
                col(lambda i: _pct(_frac(g(i, "deslig"), g(i, "ing")) if disc[i] else None)),
                col(lambda i: _frac(g(i, "deslig"), g(i, "ing")) if disc[i] else None), "menor"))
        D(Linha("Ingressantes com bolsa", "Percentual dos ingressantes do período com bolsa (CAPES, CNPq, FAPESP...).",
                col(lambda i: _pct(_frac(g(i, "bolsa"), g(i, "ing")) if disc[i] else None)),
                col(lambda i: _frac(g(i, "bolsa"), g(i, "ing")) if disc[i] else None), "maior"))
        D(Linha("Mulheres entre os ingressantes", "Percentual entre quem tem o sexo preenchido no cadastro.",
                col(lambda i: _pct(_frac(g(i, "fem"), g(i, "com_sexo")) if disc[i] else None)),
                col(lambda i: _frac(g(i, "fem"), g(i, "com_sexo")) if disc[i] else None)))
        D(Linha("Doutorado sanduíche no exterior", "Alunos com período sanduíche que cai no quadriênio.",
                col(lambda i: _int(g(i, "sanduiche"))), col(lambda i: g(i, "sanduiche")), "maior", True))
        D(Linha("Alunos ativos hoje", "Situação atual do cadastro (só faz sentido no quadriênio em andamento).",
                col(lambda i: f"{g(i, 'ativos')} ({g(i, 'ativos_m')} M, {g(i, 'ativos_d')} D)" if g(i, "ativos") is not None else "—"),
                col(lambda i: g(i, "ativos"))))
    D(Linha("Artigos com alunos/egressos", "Artigos únicos com coautoria de discentes ou egressos no período.",
            col(lambda i: _int(alus[i]["artigos"])), col(lambda i: alus[i]["artigos"]), "maior", True))
    D(Linha("Alunos/egressos que publicaram", "Alunos ou egressos distintos que aparecem como coautores.",
            col(lambda i: _int(alus[i]["alunos"])), col(lambda i: alus[i]["alunos"]), "maior", True))
    D(Linha("Artigos com aluno como 1º autor", "Artigos em que o aluno ou egresso é o primeiro autor.",
            col(lambda i: _int(alus[i]["primeiro_autor"])), col(lambda i: alus[i]["primeiro_autor"]), "maior", True))
    if not sophia.empty:
        cnt = lambda i, t: int(((sophia["tipo"] == t) & sophia["ano_n"].between(qs[i].ini, qs[i].ultimo)).sum())  # noqa: E731
        D(Linha("Dissertações no Sophia (ITA)", "Dissertações depositadas na biblioteca do ITA no período.",
                col(lambda i: _int(cnt(i, "dissertacao"))), col(lambda i: cnt(i, "dissertacao")), "maior", True))
        D(Linha("Teses no Sophia (ITA)", "Teses depositadas na biblioteca do ITA no período.",
                col(lambda i: _int(cnt(i, "tese"))), col(lambda i: cnt(i, "tese")), "maior", True))

    # ------------------------------------------------------------ ano a ano
    anos = list(range(qs[0].ini, qs[-1].fim + 1))
    linhas_ano = []
    for ano in anos:
        qa = Quadrienio(ano, ano, None)
        idx = next(i for i, q in enumerate(qs) if q.ini <= ano <= q.fim)
        fontes_ano = cd._fontes(dataclasses.replace(cfg, ano_inicio=qs[idx].ini, ano_fim=qs[idx].fim))
        p = _producao(fontes_ano["docentes"], qa, sem_ano=False)
        a = _com_alunos(fontes_ano["alunos"], qa, sem_ano=False)
        d = _discentes(discentes, qa, hoje) if not discentes.empty else {}
        futuro = ano > hoje.year
        linhas_ano.append({
            "ano": ano,
            "quadriênio": qs[idx].rotulo,
            "artigos_docentes": None if futuro else p["unicos"],
            "artigos_com_alunos": None if futuro else a["artigos"],
            "ingressos": None if futuro or not d else d["ing_m"] + d["ing_d"],
            "defesas": None if futuro or not d else d["tit_m"] + d["tit_d"],
            "sophia": None if futuro or sophia.empty else int(sophia["ano_n"].eq(ano).sum()),
        })
    por_ano = pd.DataFrame(linhas_ano)

    avisos = []
    for i, q in enumerate(qs):
        if q.ate:
            avisos.append(f"{q.rotulo} está em andamento: os números vão até {q.ate}. Totais são comparados pelo "
                          "ritmo por ano.")
        for a in avs[i].alertas[:1]:
            if "considerados permanentes" in a:
                avisos.append(f"{q.rotulo}: {a}")
    return Painel(qs, coleta, [doc, dis], por_ano, avisos)


def variacao(linha: Linha, qs: list[Quadrienio]) -> tuple[str, str]:
    """Texto e tom ('sucesso', 'perigo', 'suave') da variação entre o primeiro e o último quadriênio."""
    a, b = linha.numeros[0], linha.numeros[-1]
    if a is None or b is None or len(qs) < 2:
        return "", "suave"
    if linha.total:
        a, b = a / qs[0].anos, b / qs[-1].anos
    if a == 0 and b == 0:
        return "=", "suave"
    if a == 0:
        txt = "novo"
    else:
        d = 100.0 * (b - a) / abs(a)
        if abs(d) < 0.5:
            return "=", "suave"
        txt = f"{'▲' if d > 0 else '▼'} {_br(abs(d), 0)}%"
    if linha.total:
        txt += " /ano"
    sobe = b > a
    if linha.melhor is None:
        return txt, "suave"
    bom = sobe if linha.melhor == "maior" else not sobe
    return txt, "sucesso" if bom else "perigo"
