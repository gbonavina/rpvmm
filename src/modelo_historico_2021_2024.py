"""Prévia quantitativa isolada para Engenharias III, regras 2021–2024.

Otimiza 2.1.3 e 2.4.2; calcula 2.2.1 e 2.2.2. Não estima conceito
CAPES, itens qualitativos ou tecnologias ausentes dos dados.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from src.similaridade_teses import chave_nome, nivel_do_material  # noqa: E402
from src.discentes_programa import filtrar_discentes_programa  # noqa: E402

PASTA = RAIZ / "resultados_2021_2024"
PESO_QUALIS = {q: 1.0 - i * 0.125 for i, q in enumerate(
    ("A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4"))}
TETO_FWCI = 1.5
PESO_213 = 0.15 * 0.70
PESO_221 = 0.25 * 0.60
PESO_222 = 0.25 * 0.15
PESO_242 = 0.40 * 0.40


def numero(valor: object) -> float | None:
    try:
        x = float(str(valor).strip().replace(",", "."))
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def doi_limpo(valor: object) -> str:
    return str(valor).strip().casefold() if pd.notna(valor) else ""


@dataclass
class Artigo:
    doi: str
    ano: int | None
    qualis: str
    fwci: float | None
    titulo: str
    docentes: set[str] = field(default_factory=set)
    tipo_documento: str = ""

    @property
    def pontos_qualis(self) -> float:
        return PESO_QUALIS.get(self.qualis, 0.0)

    @property
    def pontos_qualis_213(self) -> float:
        """Peso do 2.1.3: congressos e Qualis C valem 0,10; NP vale zero.

        Sem Qualis preenchido em periódico permanece zero até conferência:
        ausência de metadado não prova ausência de estrato Qualis.
        """
        if self.qualis == "NP":
            return 0.0
        if self.tipo_documento == "evento" or self.qualis == "C":
            return 0.10
        return self.pontos_qualis

    @property
    def pontos_fwci(self) -> float:
        return min(max(self.fwci or 0.0, 0.0), TETO_FWCI) / TETO_FWCI


@dataclass(frozen=True)
class Titulado:
    nome: str
    nivel: str
    orientador: str
    defesa: int


def carregar_docentes(caminho: Path) -> dict[str, list[int]]:
    tabela = pd.read_csv(caminho, encoding="utf-8-sig", dtype=str)
    if not {"docente", "anos"}.issubset(tabela.columns):
        raise ValueError("Cadastro deve conter docente,anos")
    docentes: dict[str, list[int]] = {}
    for _, linha in tabela.iterrows():
        nome, anos = chave_nome(linha["docente"]), str(linha["anos"]).strip()
        if not nome or not anos or anos.lower() == "nan":
            raise ValueError("Todos os docentes precisam de anos explícitos")
        lista = [int(a.strip()) for a in anos.split(";")]
        if nome in docentes or len(lista) != len(set(lista)) or not set(lista) <= set(range(2021, 2025)):
            raise ValueError(f"Docente duplicado ou anos inválidos: {linha['docente']}")
        docentes[nome] = lista
    if not docentes:
        raise ValueError("Cadastro de permanentes vazio")
    return docentes


def carregar_artigos(alunos_artigos: pd.DataFrame, artigos_docentes: pd.DataFrame) -> dict[str, Artigo]:
    docentes_por_doi: dict[str, set[str]] = defaultdict(set)
    for _, linha in artigos_docentes.iterrows():
        doi = doi_limpo(linha.get("doi"))
        if doi:
            docentes_por_doi[doi].add(chave_nome(linha["professor"]))
    artigos: dict[str, Artigo] = {}
    for _, linha in pd.concat([alunos_artigos, artigos_docentes], ignore_index=True).iterrows():
        doi = doi_limpo(linha.get("doi"))
        if not doi:
            continue
        a = artigos.get(doi)
        if a is None:
            a = artigos[doi] = Artigo(doi, None, "", None, "", docentes_por_doi[doi].copy())
        ano = numero(linha.get("ano_publicacao_scopus"))
        if a.ano is None and ano is not None:
            a.ano = int(ano)
        q = str(linha.get("qualis", "")).strip().upper()
        if not a.qualis and q in PESO_QUALIS:
            a.qualis = q
        fwci = numero(linha.get("fwci"))
        if a.fwci is None and fwci is not None:
            a.fwci = fwci
        if not a.titulo:
            a.titulo = str(linha.get("artigo", ""))
        tipo = str(linha.get("tipo_documento", "")).strip().casefold()
        if tipo == "evento":
            a.tipo_documento = tipo
    return artigos


def carregar_titulados(caminho: Path) -> list[Titulado]:
    tabela = pd.read_csv(caminho)
    situacao = next(c for c in tabela if c.casefold().startswith("situa"))
    nivel = next(c for c in tabela if c.casefold().startswith("nível") or c.casefold().startswith("nivel"))
    tabela = tabela[tabela[situacao].eq("Egresso") & tabela["Defesa"].between(2021, 2024)]
    resultado = []
    for _, linha in tabela.drop_duplicates(["Name", nivel, "Defesa"]).iterrows():
        valor = str(linha[nivel]).casefold()
        # Pós-doutorado não é titulação do PPG (antes entrava como tese: 9 linhas a mais).
        if valor.startswith(("pós", "pos")):
            continue
        tipo = "tese" if "doutorado" in valor else "dissertacao" if "mestrado" in valor else None
        if tipo:
            resultado.append(Titulado(str(linha["Name"]).strip(), tipo,
                                      chave_nome(linha["Orientador"]), int(linha["Defesa"])))
    return resultado


def carregar_similaridades(caminhos: Path | list[Path]) -> dict[tuple[str, str, str], float]:
    """Similaridade tese–artigo por (autor, DOI, nível).

    Aceita várias fontes: a de prioridade maior vem por último e substitui as
    anteriores no mesmo par (a coleta nova recalcula pares que o arquivo antigo
    pontuava mal, como Bárbara Lessa Vianna: 0,12 no antigo e 0,83 no novo).
    Dentro de uma fonte, vale o maior valor entre os trabalhos do autor.
    """
    sims: dict[tuple[str, str, str], float] = {}
    for caminho in ([caminhos] if isinstance(caminhos, Path) else caminhos):
        tabela = pd.read_csv(caminho, encoding="utf-8-sig")
        desta: dict[tuple[str, str, str], float] = {}
        for _, linha in tabela.iterrows():
            valor = numero(linha.get("cosine_similarity"))
            doi = doi_limpo(linha.get("doi"))
            if valor is None or not doi:
                continue
            chave = (chave_nome(linha["autor"]), doi, nivel_do_material(linha["material"]))
            desta[chave] = max(desta.get(chave, -1.0), valor)
        sims.update(desta)
    return sims


def completar_nivel(sims: dict, titulados: list["Titulado"], sophia: Path | None) -> dict:
    """O Sophia às vezes rotula uma tese como dissertação (ex.: Felipe Simoyama).

    Se o titulado tem uma única obra no Sophia, a similaridade calculada com ela
    vale para o nível dele. Com várias obras (ex.: João Pedro Malere, que aparece
    como autor de trabalhos de outros), não dá para saber qual é a dele: fica vazio.
    """
    if sophia is None or not Path(sophia).is_file():
        return sims
    obras = pd.read_csv(sophia, encoding="utf-8-sig")
    n_obras = obras.assign(k=obras["autor"].map(chave_nome)).groupby("k")["titulo"].nunique()
    por_par: dict[tuple[str, str], float] = {}
    for (autor, doi, _nivel), valor in sims.items():
        por_par[(autor, doi)] = max(por_par.get((autor, doi), -1.0), valor)
    saida = dict(sims)
    for t in titulados:
        autor = chave_nome(t.nome)
        if n_obras.get(autor, 0) != 1:
            continue
        for (a, doi), valor in por_par.items():
            if a == autor and (autor, doi, t.nivel) not in saida:
                saida[(autor, doi, t.nivel)] = valor
    return saida


def carregar_manuais(caminho: Path | None) -> tuple[pd.DataFrame, dict]:
    """Artigos informados à mão (fora do Scopus/Lattes), com vínculo à tese confirmado pelo usuário."""
    if caminho is None or not Path(caminho).is_file():
        return pd.DataFrame(), {}
    tabela = pd.read_csv(caminho, encoding="utf-8-sig", dtype=str).fillna("")
    sims = {}
    for _, linha in tabela.iterrows():
        nivel = "tese" if "dout" in linha.get("nivel_trabalho", "").casefold() else "dissertacao"
        valor = numero(linha.get("similaridade_confirmada"))
        if valor is not None:
            sims[(chave_nome(linha["aluno"]), doi_limpo(linha["doi"]), nivel)] = valor
    return tabela, sims


def pares_titulado_artigo(titulados: list[Titulado], linhas: pd.DataFrame,
                          artigos: dict[str, Artigo], sims: dict, limiar: float,
                          inicio: int, fim: int, so_primeiro_autor: bool = False) -> list[tuple[Titulado, Artigo]]:
    """Coautoria comprovada por nível do trabalho; 2025 exige prova de online em 2024.

    ``so_primeiro_autor`` existe para a ficha 2025–2028; a de 2021–2024 não exige.
    """
    por_autor: dict[str, set[str]] = defaultdict(set)
    for _, linha in linhas.iterrows():
        if so_primeiro_autor and str(linha.get("primeiro_autor", "")).strip() not in ("1", "1.0", "True"):
            continue
        doi = doi_limpo(linha.get("doi"))
        if doi:
            por_autor[chave_nome(linha["aluno"])].add(doi)
    pares = []
    for t in titulados:
        autor = chave_nome(t.nome)
        for doi in por_autor.get(autor, set()):
            a = artigos.get(doi)
            if a and a.ano is not None and inicio <= a.ano <= fim and sims.get((autor, doi, t.nivel), -1) >= limiar:
                pares.append((t, a))
    return pares


def otimizar_pares(pares: list[tuple], pesos: list[float], grupos: list[tuple[object, int]],
                   max_total: int, limite_segundos: int = 120) -> list[int]:
    """MILP binário: uma linha por grupo e limite total, com HiGHS."""
    n = len(pares)
    if not n or max_total <= 0:
        return []
    linhas: list[tuple[dict[int, float], float]] = []
    for chave, capacidade in grupos:
        membros = {i: 1.0 for i, p in enumerate(pares) if chave[0] == p[chave[1]]}
        if membros:
            linhas.append((membros, float(capacidade)))
    linhas.append(({i: 1.0 for i in range(n)}, float(max_total)))
    matriz = lil_matrix((len(linhas), n), dtype=float)
    for j, (membros, _) in enumerate(linhas):
        for i, coef in membros.items():
            matriz[j, i] = coef
    limite = np.array([v for _, v in linhas])
    r = milp(c=-np.array(pesos, dtype=float) - 1e-8,
             integrality=np.ones(n), bounds=Bounds(np.zeros(n), np.ones(n)),
             constraints=LinearConstraint(matriz.tocsr(), -np.inf, limite),
             options={"time_limit": limite_segundos})
    if not r.success or r.x is None:
        raise RuntimeError(f"HiGHS não comprovou ótimo: {r.message}")
    return [i for i, x in enumerate(r.x) if x > 0.5]


def selecionar_docentes(artigos: dict[str, Artigo], docentes: dict[str, list[int]],
                         inicio: int, fim: int, dois_cursos: bool = True,
                         dois_alunos: set[str] | None = None) -> tuple[list[tuple[Artigo, str]], int]:
    vagas = sum(sum(inicio <= ano <= fim for ano in anos) for anos in docentes.values())
    # Convenção explícita para NP ímpar: arredondamento para cima.
    amostra = math.ceil(0.5 * vagas)
    dois_alunos = dois_alunos or set()
    pares = [(a, d) for a in artigos.values() if a.ano is not None and inicio <= a.ano <= fim
             and (not dois_cursos or a.doi in dois_alunos)
             and a.pontos_qualis > 0 for d in a.docentes if d in docentes and
             any(inicio <= ano <= fim for ano in docentes[d])]
    chaves = [(a.doi, d) for a, d in pares]
    grupos = [((doi, 0), 1) for doi in {a.doi for a, _ in pares}]
    grupos += [((d, 1), sum(inicio <= ano <= fim for ano in anos)) for d, anos in docentes.items()]
    idx = otimizar_pares(chaves, [a.pontos_qualis for a, _ in pares], grupos, amostra)
    return [pares[i] for i in idx], amostra


def selecionar_indicacoes(pares: list[tuple[Titulado, Artigo]]) -> list[tuple[Titulado, Artigo]]:
    # Uma indicação por pessoa, uma por DOI, até sete teses e três dissertações.
    chaves = [(chave_nome(t.nome), a.doi, t.nivel) for t, a in pares]
    grupos = [((nome, 0), 1) for nome in {p[0] for p in chaves}]
    grupos += [((doi, 1), 1) for doi in {p[1] for p in chaves}]
    grupos += [(("tese", 2), 7), (("dissertacao", 2), 3)]
    idx = otimizar_pares(chaves,
                         [0.5 * a.pontos_qualis_213 + 0.5 * a.pontos_fwci for _, a in pares],
                         grupos, 10)
    return [pares[i] for i in idx]


def selecionar_doutores(pares: list[tuple[Titulado, Artigo]], n_doutores: int) -> tuple[list[tuple[Titulado, Artigo]], int]:
    amostra = max(10, math.ceil(0.5 * n_doutores))
    chaves = [(chave_nome(t.nome), a.doi) for t, a in pares if t.nivel == "tese" and a.pontos_qualis > 0]
    elegiveis = [(t, a) for t, a in pares if t.nivel == "tese" and a.pontos_qualis > 0]
    grupos = [((nome, 0), 1) for nome in {p[0] for p in chaves}]
    grupos += [((doi, 1), 1) for doi in {p[1] for p in chaves}]
    idx = otimizar_pares(chaves, [a.pontos_qualis for _, a in elegiveis], grupos, amostra)
    return [elegiveis[i] for i in idx], amostra


def calcular(titulados: list[Titulado], artigos: dict[str, Artigo], alunos_artigos: pd.DataFrame,
             sims: dict, docentes: dict[str, list[int]], limiar: float) -> dict:
    # Um DOI na base de coautorias aluno-docente constitui evidência inicial.
    # Conferir o vínculo do discente/egresso e a aderência à linha de pesquisa.
    dois_alunos = {doi_limpo(v) for v in alunos_artigos.get("doi", []) if doi_limpo(v)}
    # Regra 2021–2024 (definida com o usuário): sem exigência de primeiro autor
    # e sem eventos no 2.1.3; só artigos em periódico.
    pares_213 = [(t, a) for t, a in pares_titulado_artigo(titulados, alunos_artigos, artigos, sims, limiar, 2019, 2024)
                 if a.tipo_documento != "evento"]
    unicos: dict[tuple[str, str, str], tuple] = {}
    for t, a in pares_213:
        unicos.setdefault((t.nome, t.nivel, a.doi), (t, a))
    pares_213 = list(unicos.values())
    indicacoes = selecionar_indicacoes(pares_213)
    qualis_213 = sum(a.pontos_qualis_213 for _, a in indicacoes) / 10
    fwci_213 = sum(a.pontos_fwci for _, a in indicacoes) / 10
    i213 = 0.5 * (qualis_213 + fwci_213)

    docentes_escolhidos, n_50 = selecionar_docentes(artigos, docentes, 2021, 2024,
                                                  dois_alunos=dois_alunos)
    i242 = sum(a.pontos_qualis for a, _ in docentes_escolhidos) / n_50 if n_50 else 0.0
    pares_22 = pares_titulado_artigo(titulados, alunos_artigos, artigos, sims, limiar, 2021, 2024)
    n_doutores = sum(t.nivel == "tese" for t in titulados)
    n_mestres = sum(t.nivel == "dissertacao" for t in titulados)
    doutores_escolhidos, n_221 = selecionar_doutores(pares_22, n_doutores)
    i221 = sum(a.pontos_qualis for _, a in doutores_escolhidos) / n_221
    mestres_publicados = {chave_nome(t.nome) for t, a in pares_22
                         if t.nivel == "dissertacao" and a.pontos_qualis > 0}
    i222 = len(mestres_publicados) / n_mestres if n_mestres else 0.0
    anos = []
    for ano in range(2021, 2025):
        lista, k = selecionar_docentes(artigos, docentes, ano, ano,
                                     dois_alunos=dois_alunos)
        vagas = sum(ano in anos_doc for anos_doc in docentes.values())
        anos.append({"ano": ano, "modelo_id": "eng3_2021_2024", "vagas": vagas,
                     "artigos_pontuados": len(lista), "amostra": k,
                     "indice_docente_0_a_100": 100 * sum(a.pontos_qualis for a, _ in lista) / k if k else 0.0,
                     "tipo": "diagnostico_anual_nao_oficial"})
    resumo = {"modelo_id": "eng3_2021_2024", "regras": "CAPES Engenharias III 2021-2024",
              "periodo_dados": [2021, 2024], "status": "parcial",
              "indicadores": {"2.1.3": i213, "2.2.1": i221, "2.2.2": i222, "2.4.2": i242},
              "componentes_2_1_3": {"qualis": qualis_213, "fwci": fwci_213, "fwci_teto": TETO_FWCI},
              "contagens": {"titulados": len(titulados), "teses": n_doutores, "dissertacoes": n_mestres,
                            "indicacoes": len(indicacoes), "vagas_indicacoes": 10,
                            "vagas_docentes": sum(map(len, docentes.values())),
                            "amostra_docente": n_50, "amostra_teses": n_221},
              "contribuicao_quantitativa_parcial": PESO_213 * i213 + PESO_221 * i221 + PESO_222 * i222 + PESO_242 * i242,
              "peso_coberto": PESO_213 + PESO_221 + PESO_222 + PESO_242,
              "limitacoes": ["Qualitativos, tecnologias, projetos e h2 fora do cálculo",
                             "Publicação de 2025 exige comprovação de online em 2024 e não entra sem essa informação",
                             "Associação tese-artigo aproximada por similaridade, sujeita a auditoria",
                             "2.4.2 requer coautoria discente/egresso e aderência à área, sujeitas a auditoria",
                             "Qualis ausente em periódico requer distinguir sem estrato de metadado incompleto",
                             "Eventos e produções sem DOI podem estar ausentes"]}
    escolhidos = {(t.nome, t.nivel, a.doi) for t, a in indicacoes}
    # admissivel = o par pode pontuar pela regra 2021–2024 (periódico, sem evento).
    candidatos = [{
        "titulado": t.nome, "nivel": t.nivel, "orientador": t.orientador, "doi": a.doi,
        "artigo": a.titulo, "ano": a.ano, "estrato": a.qualis or ("evento" if a.tipo_documento == "evento" else "sem Qualis"), "fwci": a.fwci,
        "pontos_veiculo": a.pontos_qualis_213, "pontos_fwci": a.pontos_fwci,
        "pontos": 0.5 * a.pontos_qualis_213 + 0.5 * a.pontos_fwci,
        "similaridade": sims.get((chave_nome(t.nome), a.doi, t.nivel)),
        "otimo": (t.nome, t.nivel, a.doi) in escolhidos,
        "elegivel": True, "admissivel": True,
    } for t, a in pares_213]
    # Pares abaixo do limiar de similaridade: não entram no ótimo, mas o
    # simulador os mostra para explicar por que um titulado ficou de fora.
    # Também entram eventos (valem zero na regra 2021–2024) e titulados sem artigo
    # na base, para o simulador refletir a lista realmente enviada à CAPES.
    vistos = {(t.nome, t.nivel, a.doi) for t, a in pares_213}
    for t, a in pares_titulado_artigo(titulados, alunos_artigos, artigos, sims, -math.inf, 2019, 2024):
        if (t.nome, t.nivel, a.doi) in vistos:
            continue
        vistos.add((t.nome, t.nivel, a.doi))
        evento = a.tipo_documento == "evento"
        veiculo = 0.0 if evento else a.pontos_qualis_213
        fwci = 0.0 if evento else a.pontos_fwci
        candidatos.append({
            "titulado": t.nome, "nivel": t.nivel, "orientador": t.orientador, "doi": a.doi,
            "artigo": a.titulo, "ano": a.ano, "estrato": "evento" if evento else (a.qualis or "sem Qualis"),
            "fwci": a.fwci, "pontos_veiculo": veiculo, "pontos_fwci": fwci, "pontos": 0.5 * veiculo + 0.5 * fwci,
            "similaridade": sims.get((chave_nome(t.nome), a.doi, t.nivel)), "otimo": False, "elegivel": False,
            "admissivel": not evento})
    com_par = {t for t, _ in [(c["titulado"], c["nivel"]) for c in candidatos]}
    for t in titulados:
        if t.nome not in com_par:
            candidatos.append({
                "titulado": t.nome, "nivel": t.nivel, "orientador": t.orientador, "doi": "",
                "artigo": "(sem artigo na base)", "ano": None, "estrato": "-", "fwci": None,
                "pontos_veiculo": 0.0, "pontos_fwci": 0.0, "pontos": 0.0, "similaridade": None,
                "otimo": False, "elegivel": False, "admissivel": False})
    return {"resumo": resumo, "anos": anos, "indicacoes": indicacoes, "candidatos_213": candidatos,
            "docentes": docentes_escolhidos, "doutores": doutores_escolhidos}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--alunos-artigos", type=Path, default=PASTA / "alunos_artigos_2021_2024_final.csv")
    p.add_argument("--artigos-docentes", type=Path, default=PASTA / "artigos_docentes_2021_2024_enriquecido.csv")
    p.add_argument("--similaridade", type=Path, nargs="+",
                   default=[PASTA / "thesis_articles_similarity_2021_2024.csv",
                            RAIZ / "dados_coletados" / "correlacao_teses_artigos_2021_2024.csv"],
                   help="Uma ou mais fontes; a última tem prioridade no mesmo par")
    p.add_argument("--sophia", type=Path, default=RAIZ / "dados_coletados" / "teses_dissertacoes_sophia.csv")
    p.add_argument("--artigos-manuais", type=Path, default=PASTA / "artigos_manuais_2021_2024.csv")
    p.add_argument("--alunos", type=Path, default=RAIZ / "ALUNOS-Completo.csv")
    p.add_argument("--docentes", type=Path, required=True)
    p.add_argument("--sim-min", type=float, default=0.4)
    p.add_argument("--saida", type=Path, default=RAIZ / "resultados_modelo_2021_2024")
    args = p.parse_args()
    if not 0 <= args.sim_min <= 1:
        p.error("--sim-min precisa estar entre 0 e 1")
    for caminho in (args.alunos_artigos, args.artigos_docentes, *args.similaridade, args.alunos, args.docentes):
        if not caminho.is_file():
            p.error(f"Arquivo ausente: {caminho}")
    alunos_artigos = pd.read_csv(args.alunos_artigos, encoding="utf-8-sig")
    manuais, sims_manuais = carregar_manuais(args.artigos_manuais)
    if len(manuais):
        alunos_artigos = pd.concat([alunos_artigos, manuais.drop(
            columns=[c for c in ("nivel_trabalho", "similaridade_confirmada", "observacao") if c in manuais])],
            ignore_index=True)
    alunos_artigos = filtrar_discentes_programa(alunos_artigos, args.alunos)
    artigos_docentes = pd.read_csv(args.artigos_docentes, encoding="utf-8-sig")
    titulados = carregar_titulados(args.alunos)
    sims = completar_nivel(carregar_similaridades(args.similaridade), titulados, args.sophia)
    sims.update(sims_manuais)
    resultado = calcular(titulados, carregar_artigos(alunos_artigos, artigos_docentes),
                        alunos_artigos, sims, carregar_docentes(args.docentes), args.sim_min)
    args.saida.mkdir(parents=True, exist_ok=True)
    (args.saida / "resumo_modelo.json").write_text(json.dumps(resultado["resumo"], ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(resultado["anos"]).to_csv(args.saida / "painel_anual.csv", index=False)
    pd.DataFrame([{"titulado": t.nome, "nivel": t.nivel, "orientador": t.orientador,
                   "doi": a.doi, "qualis": a.qualis, "fwci": a.fwci} for t, a in resultado["indicacoes"]]).to_csv(
                       args.saida / "indicacoes_2_1_3.csv", index=False)
    pd.DataFrame(resultado["candidatos_213"]).to_csv(args.saida / "candidatos_2_1_3.csv", index=False)
    pd.DataFrame([{"docente": d, "doi": a.doi, "ano": a.ano, "qualis": a.qualis}
                  for a, d in resultado["docentes"]]).to_csv(args.saida / "lista_2_4_2.csv", index=False)
    print(json.dumps(resultado["resumo"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
