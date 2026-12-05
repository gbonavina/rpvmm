# Validação dos modelos CAPES (04/12/2026)

## O que foi feito nesta pasta

- A pasta não tinha o pacote integrado. Mesclei a versão mais recente
  (`rpvmm_main_auditoria_capes_com_dados.zip`, 03/12) da pasta `.codex`:
  página **Modelos CAPES (2021/2025)**, `modelos_bridge.py`, `gui_modelos.py`,
  `relatorio_21.py`, `modelo_historico_2021_2024.py`, `catalogo_modelos.py`,
  `auditar_validacao_capes.py`, `testes/`, LEIA-ME. Os arquivos substituídos
  estão em `_backup_pre_integracao_2026-12-04/` (ignorado pelo git).
- `src/backtest_capes_2021_2024.py`: passou a usar sua própria pasta
  `resultados_2021_2024` (a versão nova do `otimizacao_capes.py` aponta para
  `RPVM_2026_10_05`, o que quebraria o backtest legado).
- Nome "PauloMarcelo Tasinaffo" corrigido para "Paulo Marcelo Tasinaffo" nos
  dados (o cadastro não casava com os artigos). Originais no backup.
- Aba **Diagnóstico anual**: nova linha com o agregado do período, a média dos
  anos e a contribuição ao quesito 2.
- Cadastros de permanência preenchidos:
  - `docentes_modelo_2025_2028.csv`: os 19 permanentes informados, anos 2025;2026.
  - `docentes_modelo_2021_2024.csv`: os 25 permanentes de
    `dados_coletados/corpo_docente.csv`, todos com 2021–2024 (**a conferir na Sucupira**).

## Regras conferidas nas fichas oficiais

| Ciclo | Subitem | Peso no item 2.4 | Peso do 2.4 no quesito 2 | Amostra | Estratos |
|---|---|---|---|---|---|
| 2021–2024 | 2.4.2 | 40% | 40% | 50% maiores | Qualis A1–B4 |
| 2025–2028 | 2.4.1 | 50% | 30% | 60% maiores | IND = 0,5 IBAD (FWCI F1–F8) + 0,5 IBPD (percentil P1–P8) |

Cortes F1–F8 (FWCI ≥1; 0,875; 0,75; 0,625; 0,5; 0,375; 0,25; 0) e P1–P8
(≥95; 90; 85; 75; 62,5; 50; 37,5) conferem com o código. Os pesos do quesito 2
de 2025–2028 (2.1 = 25%, 2.3 = 25%, 2.4 = 30%) também conferem.

## Resultados (CBC, status Optimal)

**2025–2028 (prévia 2025–2026)**: 19 docentes, NP = 38, amostra 60% = 23.
6 artigos elegíveis, 4 na lista. IBAD = 0,1576, IBPD = 0,1522,
**IND 2.4.1 = 0,1549** (15,5/100), contribuição ao quesito 2 = 0,0232 de 0,15.
Conferido à mão: (1 + 1 + 0,625 + 1)/23 e (1 + 0,875 + 0,625 + 1)/23.
Anual: 2025 = 14,8; 2026 = 9,1 (2026 ainda incompleto).

**2021–2024**: NP = 100, amostra = 50, 24 artigos na lista.
**2.4.2 = 0,3875**, contra **0,70 na ficha oficial do PPGPO**.
Anual: 2021 = 17,3; 2022 = 40,4; 2023 = 7,7; 2024 = 61,5; agregado = 38,8.

## Por que 2021–2024 não reproduz 0,70

Sem exigir coautoria discente/egresso, o mesmo modelo dá 0,9625. O valor
oficial (0,70) fica entre os dois, então a diferença vem dos dados: a base
reconhece poucos artigos com discente ou **egresso** como coautor
(só 16 docentes têm algum). Também pesa o NP: se a lista real de permanentes
tiver menos de 25 docentes ou menos anos, a amostra diminui e o índice sobe.

O mesmo vale para 2.1.3: o modelo dá 5,95 e a ficha, 7,24.

## Pendências

1. Conferir os anos de permanência 2021–2024 (Sucupira / Coleta).
2. Coletar artigos de Marcos Ricardo Omena de Albuquerque Máximo e
   Nei Yoshihiro Soma (sem HTML do Lattes na base; hoje entram como vagas nulas).
3. Ampliar a identificação de egressos coautores (Lattes dos egressos).
4. Teto FWCI de 2025–2028 continua como cenário (3,0).

## Atualização (14h30) — só alunos do Programa e permanência pela lista de professores

- Novo filtro `src/discentes_programa.py`, aplicado nos dois modelos: só conta
  coautor que é aluno **regular** do Programa e artigo publicado a partir do
  ano de ingresso. Removido: William Ryu Gyotoku (aluno especial, ingresso 2026/1,
  artigo de 2025). Na base 2021–2024 nenhum registro foi removido.
- Nei Soma retirado do cadastro 2025–2028, a pedido.
- `docentes_modelo_2021_2024.csv` refeito a partir de `data/PROFESSORES-Completo.csv`
  (anos inferidos pelas datas de credenciamento; coluna `fonte` explica cada caso).
  78 vagas (21, 21, 18, 18). O cenário antigo (25 × 4) ficou em
  `dados_coletados/docentes_modelo_2021_2024_cenario_25x4.csv`.
- Sem cadastro na lista e fora do cálculo: Paulo Marcelo Tasinaffo, Bruna
  Charytitsch (egressa), Guilherme Chagas, Thiago Parente da Silveira.

| Indicador 2021–2024 | Ferramenta (25×4) | Ferramenta (lista nova) | Ficha oficial |
|---|---|---|---|
| 2.4.2 | 0,388 | **0,490** | 0,70 |
| 2.1.3 | 5,95 | 5,95 | 7,24 |

Anual 2.4.2 (lista nova): 2021 = 20,5; 2022 = 47,7; 2023 = 11,1; 2024 = 72,2.

2025–2026 sem o Nei e sem o William: NP = 36, IND 2.4.1 = 0,162.

## Comparação anual com a mesma régua (regra 2025–2028, item 2.4.1)

Saída em `dados_coletados/modelos_avaliacao/regra2025_sobre_2021_2024/`.

| Ano | 2021 | 2022 | 2023 | 2024 | 2025 | 2026* |
|---|---|---|---|---|---|---|
| Índice 0–100 | 26,9 | 33,7 | 18,8 | 58,5 | 14,8 | 9,1 |

*2026 incompleto. Cuidado: a base 2025+ tem 13 DOIs com aluno (2021–2024: 84) e
metade sem FWCI ainda; parte da queda é cobertura de dados, não desempenho.

Coleta de egressos: o app já cruza autores Scopus dos artigos dos docentes com
`ALUNOS-Completo.csv` (Ativo e Egresso). Lacunas: o cadastro começa em ingressos
de 2016 (egressos mais antigos não são reconhecidos) e alunos "Desligado"
são ignorados.

## Recoleta de coautoria 2021–2024 (Scopus + Lattes, incluindo desligados)

- A lista de alunos enviada (240 linhas) é um subconjunto de `ALUNOS-Completo.csv`
  (318); não traz ninguém anterior a 2016.
- Chave Scopus: busca e percentil OK; SciVal (FWCI) responde 403 fora da VPN.
  A chave não foi gravada em nenhum arquivo.
- Nenhum desligado apareceu como coautor. 6 artigos novos com egressos (Mauri e
  Mischel), Qualis pela planilha 2021–2024, sem FWCI. Acrescentados a
  `resultados_2021_2024/alunos_artigos_2021_2024_final.csv` (117 → 123 linhas).
- 2.4.2 (regra 2021–2024): **0,545** (antes 0,490; ficha oficial 0,70).
  Dois desses artigos são de periódicos de educação/secretariado, cuja aderência
  às Engenharias III pode ser recusada pela comissão.

## FWCI via SciVal (VPN ativa, 15h30)

Dos 13 DOIs sem FWCI: 3 com FWCI = 0,00; 4 ainda sem FWCI no SciVal (2025–2026,
recentes); 6 fora do Scopus (entram como nulos pela ficha). Importado com
`src/importar_fwci.py`.

- 2.4.1 2025–2026: **0,199** (antes 0,162). Anual: 2025 = 22,2; 2026 = 9,1.
- 2021–2024 sem mudança: 2.4.2 = 0,545; régua 2025 anual 26,9 / 33,7 / 18,8 / 58,5.
