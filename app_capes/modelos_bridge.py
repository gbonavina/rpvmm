"""Executa um dos modelos isolados, com entradas e saídas distintas por regra."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

from src.catalogo_modelos import MODELOS, ler_resultado


RAIZ = Path(__file__).resolve().parent.parent


def arquivos_do_modelo(modelo_id: str, raiz: Path = RAIZ) -> dict[str, Path | list[Path]]:
    if modelo_id == "eng3_2021_2024":
        base = raiz / "resultados_2021_2024"
        return {
            "alunos_artigos": base / "alunos_artigos_2021_2024_final.csv",
            "artigos_docentes": base / "artigos_docentes_2021_2024_enriquecido.csv",
            # arquivo antigo + correlação da coleta nova (prioridade no mesmo par)
            "similaridade": [base / "thesis_articles_similarity_2021_2024.csv",
                             raiz / "dados_coletados" / "correlacao_teses_artigos_2021_2024.csv"],
            "alunos": raiz / "ALUNOS-Completo.csv",
            "sophia": raiz / "dados_coletados" / "teses_dissertacoes_sophia.csv",
        }
    if modelo_id == "eng3_2025_2028":
        base = raiz / "RPVM_2026_10_05"
        return {
            "alunos_artigos": base / "outputs" / "alunos_artigos_scival_completo.csv",
            "artigos_docentes": base / "data" / "artigos_docentes_2025.csv",
            "similaridade": raiz / "data" / "thesis_articles_similarity.csv",
            "alunos": base / "data" / "alunos.csv",
            "percentis": raiz / "percentis_periodicos.csv",
        }
    raise ValueError(f"Modelo desconhecido: {modelo_id}")


def montar_comando(modelo_id: str, cadastro: Path, saida: Path, *,
                   inicio: int = 2025, fim: int = 2026, sim_min: float = 0.4,
                   fwci_max: float = 3.0, raiz: Path = RAIZ) -> list[str]:
    if modelo_id not in MODELOS:
        raise ValueError("Selecione uma das duas regras disponíveis")
    if not cadastro.is_file():
        raise FileNotFoundError(f"Cadastro de permanência não encontrado: {cadastro}")
    if not 0 <= sim_min <= 1:
        raise ValueError("A similaridade deve estar entre 0 e 1")
    if modelo_id == "eng3_2025_2028" and not (2025 <= inicio <= fim <= 2028 and fwci_max > 0):
        raise ValueError("Informe um período de 2025 a 2028 e um teto FWCI positivo")
    entradas = arquivos_do_modelo(modelo_id, raiz)
    for nome, caminhos in entradas.items():
        for caminho in (caminhos if isinstance(caminhos, list) else [caminhos]):
            if not caminho.is_file():
                raise FileNotFoundError(f"Arquivo {nome} ausente: {caminho}")
    argumentos = [sys.executable, str(raiz / MODELOS[modelo_id]["script"]),
                  "--docentes", str(cadastro), "--saida", str(saida),
                  "--sim-min", str(sim_min)]
    for nome, caminhos in entradas.items():
        argumentos.append("--" + nome.replace("_", "-"))
        argumentos.extend(str(c) for c in (caminhos if isinstance(caminhos, list) else [caminhos]))
    manuais = raiz / "resultados_2021_2024" / "artigos_manuais_2021_2024.csv"
    if modelo_id == "eng3_2021_2024" and manuais.is_file():
        argumentos.extend(["--artigos-manuais", str(manuais)])
    if modelo_id == "eng3_2025_2028":
        argumentos.extend(["--inicio", str(inicio), "--fim", str(fim),
                           "--fwci-max", str(fwci_max)])
    return argumentos


def executar_modelo(modelo_id: str, cadastro: Path, saida: Path, **parametros) -> tuple[dict, pd.DataFrame]:
    comando = montar_comando(modelo_id, cadastro, saida, **parametros)
    resposta = subprocess.run(comando, cwd=RAIZ, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", check=False)
    if resposta.returncode:
        raise RuntimeError((resposta.stderr or resposta.stdout)[-2500:])
    resumo = ler_resultado(saida, modelo_id)
    painel = pd.read_csv(saida / "painel_anual.csv")
    return resumo, painel
