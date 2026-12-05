"""Apresentação do item 2.1 sem confundir índices parciais com nota CAPES."""

from __future__ import annotations


PESOS_21 = {"2.1.1": 0.20, "2.1.2": 0.10, "2.1.3": 0.70}  # iguais nas fichas 2021-2024 e 2025-2028


def nota_estimada_21(resumo: dict, n211: float, n212: float) -> dict:
    """Nota estimada do item 2.1 (0-10): 2.1.1 e 2.1.2 informados, 2.1.3 calculado."""
    n213 = 10 * float(resumo["indicadores"]["2.1.3"])
    nota = PESOS_21["2.1.1"] * n211 + PESOS_21["2.1.2"] * n212 + PESOS_21["2.1.3"] * n213
    return {"2.1.1": n211, "2.1.2": n212, "2.1.3": n213, "item_2_1": nota}


def formatar_relatorio_21(resumo: dict, n211: float | None = None, n212: float | None = None) -> str:
    indicadores = resumo.get("indicadores", {})
    valor = indicadores.get("2.1.3")
    if valor is None:
        raise ValueError("O resultado não contém o indicador 2.1.3")
    componentes = resumo.get("componentes_2_1_3", {})
    contagens = resumo.get("contagens", {})
    historico = resumo.get("modelo_id") == "eng3_2021_2024"
    linhas = [
        f"ITEM 2.1 · {resumo.get('regras', 'Engenharias III')}",
        "Prévia quantitativa dos dados disponíveis; sem conceito CAPES.",
        "",
        "2.1.1 · Qualidade e diversidade das teses e dissertações",
        "  Não avaliado integralmente: requer exame dos trabalhos e pareceres.",
    ]
    if "2.1.1_D" in indicadores:
        linhas.append(f"  Diversidade de orientadores (D), indicador auxiliar: {100 * indicadores['2.1.1_D']:.1f}/100")
        linhas.append("  D sozinho não representa a nota do 2.1.1.")
    linhas.extend([
        "",
        "2.1.2 · Diversidade das bancas",
        "  Não avaliado: requer dados de instituições e avaliadores.",
        "",
        "2.1.3 · Produção associada aos trabalhos indicados",
    ])
    if historico:
        linhas.append(f"  Nota estimada pela escala de 2021–2024: {10 * valor:.2f}/10")
        linhas.append(f"  Valor interno normalizado: {valor:.4f} (0–1)")
    else:
        linhas.append(f"  Indicador da ficha 2025–2028: {valor:.4f} (0–1)")
        linhas.append(f"  Equivalente visual: {10 * valor:.2f}/10; não é nota CAPES nem conceito.")
    nome_veiculo = "Qualis" if historico else "Veículo (IBV)"
    chave = "qualis" if historico else "veiculo"
    escala = 10 if historico else 1
    if chave in componentes:
        linhas.append(f"  {nome_veiculo}: {escala * componentes[chave]:.2f}/{escala}")
    if "fwci" in componentes:
        linhas.append(f"  FWCI: {escala * componentes['fwci']:.2f}/{escala}")
    if "indicacoes" in contagens:
        vagas = contagens.get("vagas_indicacoes", 10)
        linhas.append(f"  Trabalhos indicados: {contagens['indicacoes']}/{vagas}")
    if n211 is not None and n212 is not None:
        est = nota_estimada_21(resumo, n211, n212)
        topo = [
            "",
            f"NOTA ESTIMADA DO ITEM 2.1: {est['item_2_1']:.2f} / 10",
            f"  = 0,2 × 2.1.1 ({n211:.2f}, informado) + 0,1 × 2.1.2 ({n212:.2f}, informado)"
            f" + 0,7 × 2.1.3 ({est['2.1.3']:.2f}, calculado)",
            "  Referência PPGPO (Quadrienal 2025): 7,89 = Bom; 8,00 = Muito Bom.",
        ]
        if not historico:
            topo.append("  Na ficha 2025–2028 o 2.1.3 é estratificado a posteriori; aqui usa-se IND × 10.")
        linhas[1:2] = topo
        linhas.extend([
            "",
            "2.1.1 e 2.1.2 são qualitativos: os valores informados (padrão: última avaliação",
            "do PPGPO) entram como estão. Vínculos tese–artigo não comprovados são",
            "descartados pela CAPES e exigem revisão.",
        ])
        return "\n".join(linhas)
    linhas.extend([
        "",
        "Não há nota completa do item 2.1: 2.1.1 e 2.1.2 dependem de avaliação",
        "qualitativa. Entradas ausentes e vínculos não comprovados exigem revisão.",
    ])
    return "\n".join(linhas)
