"""Gera um diagnóstico reproduzível das entradas antes do backtest CAPES.

Uso: python src/auditar_validacao_capes.py
O relatório não calcula nota CAPES nem altera os dados de entrada.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "dados_coletados" / "auditoria_validacao"


def linhas_validas(tabela: pd.DataFrame, coluna: str) -> int:
    return int(tabela[coluna].notna().sum())


def auditar() -> tuple[Path, Path]:
    historico = pd.read_csv(RAIZ / "resultados_2021_2024" / "alunos_artigos_2021_2024_final.csv")
    docentes = pd.read_csv(RAIZ / "resultados_2021_2024" / "artigos_docentes_2021_2024_enriquecido.csv")
    atual = pd.read_csv(RAIZ / "RPVM_2026_10_05" / "outputs" / "alunos_artigos_scival_completo.csv")
    cadastros = [RAIZ / f"docentes_modelo_{periodo}.csv"
                 for periodo in ("2021_2024", "2025_2028")]
    vagas = [(p.name, pd.read_csv(p)["anos"].notna().sum()) for p in cadastros]
    eventos = historico["tipo_documento"].astype(str).str.casefold().eq("evento")
    qualis = historico["qualis"].astype("string").str.upper()
    sem_qualis_periodico = int((~eventos & qualis.isna()).sum())
    candidatos_2025 = historico[historico["ano_publicacao_scopus"].eq(2025)].copy()
    colunas = ["doi", "artigo", "aluno", "tipo_documento"]
    evidencias = candidatos_2025[colunas].drop_duplicates().sort_values(["doi", "aluno"])
    evidencias["online_em_2024"] = ""
    evidencias["url_comprovante"] = ""
    evidencias["observacao"] = ""

    SAIDA.mkdir(parents=True, exist_ok=True)
    caminho_evidencias = SAIDA / "verificacao_publicacoes_2025.csv"
    evidencias.to_csv(caminho_evidencias, index=False, encoding="utf-8-sig")
    caminho_relatorio = SAIDA / "RELATORIO_VALIDACAO.md"
    nota_ponderada = .20 * 9.20 + .10 * 10.00 + .70 * 7.24
    texto = f"""# Auditoria inicial da base CAPES Engenharias III

Este arquivo é um diagnóstico das entradas. A ficha de avaliação/reconsideração
do PPGPO informa 2.1.3 = 7,24/10, item 2.1 = 8,00/10 após reconsideração
e nota final do programa = 4. São referências externas, não saídas do app.

## Integridade observada

| Base | Linhas | DOI preenchido | FWCI preenchido | Qualis preenchido |
| --- | ---: | ---: | ---: | ---: |
| Aluno-artigo 2021–2024 | {len(historico)} | {linhas_validas(historico, 'doi')} | {linhas_validas(historico, 'fwci')} | {linhas_validas(historico, 'qualis')} |
| Docente-artigo 2021–2024 | {len(docentes)} | {linhas_validas(docentes, 'doi')} | {linhas_validas(docentes, 'fwci')} | {linhas_validas(docentes, 'qualis')} |
| Aluno-artigo 2025–2028 (dados disponíveis) | {len(atual)} | {linhas_validas(atual, 'doi')} | {linhas_validas(atual, 'fwci')} | {linhas_validas(atual, 'qualis')} |

- Cadastros de permanência com anos preenchidos: {vagas[0][0]} = {vagas[0][1]}; {vagas[1][0]} = {vagas[1][1]}. O modelo exige o vínculo correto por ano.
- Na base histórica de alunos: {int(eventos.sum())} registros de eventos, {int(qualis.eq('C').sum())} Qualis C, {sem_qualis_periodico} registros de periódico sem Qualis preenchido. Os dois primeiros casos têm peso 0,10 no 2.1.3; os últimos pedem verificação manual antes de tratá-los como sem estrato.
- {len(evidencias)} linhas de aluno-artigo publicadas em 2025 estão na planilha de verificação. Só podem entrar na janela histórica mediante comprovação de disponibilização online em 2024.

## Calibração pendente

1. Conferir a lista **efetivamente indicada à CAPES**, o tipo de cada produção, Qualis, FWCI, autoria e vínculo comprovado com cada tese/dissertação. A otimização local escolhe uma lista potencialmente diferente.
2. A ficha informa 2.1.1 = 9,20, 2.1.2 = 10,00 e 2.1.3 = 7,24 após reconsideração. Usando os pesos publicados, a soma é **{nota_ponderada:.3f}**, ou **{nota_ponderada:.2f}/10**, enquanto a ficha informa **8,00/10**. Esclarecer a diferença com o detalhamento da avaliação antes de exigir correspondência exata do item.
3. O programa não pode ter uma nota completa reproduzida a partir apenas dos CSVs de artigos: o item 2.1.1 exige fichas e justificativas; o 2.1.2 exige composição das bancas.
4. Revisar artigos sem DOI, patentes e softwares, não representados plenamente no modelo de artigos atual.
5. Para 2025–2028, confirmar o teto FWCI definido na avaliação; o parâmetro atual é um cenário, e o quadrienio está incompleto.

Fonte da referência real: ficha de avaliação/reconsideração do PPGPO, páginas 5–6 e 9, publicada na biblioteca do projeto.
"""
    caminho_relatorio.write_text(texto, encoding="utf-8")
    return caminho_relatorio, caminho_evidencias


if __name__ == "__main__":
    for caminho in auditar():
        print(caminho)
