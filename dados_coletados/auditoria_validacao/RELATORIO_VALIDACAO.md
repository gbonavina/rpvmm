# Auditoria inicial da base CAPES Engenharias III

Este arquivo é um diagnóstico das entradas. A ficha de avaliação/reconsideração
do PPGPO informa 2.1.3 = 7,24/10, item 2.1 = 8,00/10 após reconsideração
e nota final do programa = 4. São referências externas, não saídas do app.

## Integridade observada

| Base | Linhas | DOI preenchido | FWCI preenchido | Qualis preenchido |
| --- | ---: | ---: | ---: | ---: |
| Aluno-artigo 2021–2024 | 117 | 117 | 117 | 72 |
| Docente-artigo 2021–2024 | 207 | 198 | 169 | 165 |
| Aluno-artigo 2025–2028 (dados disponíveis) | 35 | 35 | 17 | 35 |

- Cadastros de permanência com anos preenchidos: docentes_modelo_2021_2024.csv = 0; docentes_modelo_2025_2028.csv = 0. O modelo exige o vínculo correto por ano.
- Na base histórica de alunos: 34 registros de eventos, 3 Qualis C, 11 registros de periódico sem Qualis preenchido. Os dois primeiros casos têm peso 0,10 no 2.1.3; os últimos pedem verificação manual antes de tratá-los como sem estrato.
- 17 linhas de aluno-artigo publicadas em 2025 estão na planilha de verificação. Só podem entrar na janela histórica mediante comprovação de disponibilização online em 2024.

## Calibração pendente

1. Conferir a lista **efetivamente indicada à CAPES**, o tipo de cada produção, Qualis, FWCI, autoria e vínculo comprovado com cada tese/dissertação. A otimização local escolhe uma lista potencialmente diferente.
2. A ficha informa 2.1.1 = 9,20, 2.1.2 = 10,00 e 2.1.3 = 7,24 após reconsideração. Usando os pesos publicados, a soma é **7.908**, ou **7.91/10**, enquanto a ficha informa **8,00/10**. Esclarecer a diferença com o detalhamento da avaliação antes de exigir correspondência exata do item.
3. O programa não pode ter uma nota completa reproduzida a partir apenas dos CSVs de artigos: o item 2.1.1 exige fichas e justificativas; o 2.1.2 exige composição das bancas.
4. Revisar artigos sem DOI, patentes e softwares, não representados plenamente no modelo de artigos atual.
5. Para 2025–2028, confirmar o teto FWCI definido na avaliação; o parâmetro atual é um cenário, e o quadrienio está incompleto.

Fonte da referência real: ficha de avaliação/reconsideração do PPGPO, páginas 5–6 e 9, publicada na biblioteca do projeto.
