# App RPVM com escolha das regras CAPES

Esta pasta já contém o aplicativo desktop CustomTkinter mesclado com os dados
da cópia original, os dois modelos isolados, testes, cadastros de permanência
em branco e o iniciador com SciPy.

## Aplicar sem perder os dados

Extraia o ZIP e execute `Iniciar_Aplicativo_CAPES.bat` dentro da pasta
`rpvmm_main_mesclado`. Os dados já estão nas posições esperadas. O iniciador instala as dependências
ausentes de `requirements_app.txt`, inclusive SciPy para o modelo histórico.

Na barra lateral, abra **Modelos CAPES (2021/2025)**:

1. Selecione **Regras 2025–2028** ou **Regras 2021–2024**.
2. Edite o CSV de permanência correspondente (`docente,anos`), removendo
   quem não era permanente e preenchendo todos os anos de vínculo. Inclua
   permanentes sem artigos. Na aba, escolha o CSV preenchido.
3. Informe a similaridade mínima e, para a regra vigente, o teto FWCI de
   **cenário** e o ano final (2025–2028). Clique **Calcular regra selecionada**.
4. Na guia **Item 2.1**, consulte o 2.1.3 e veja 2.1.1 e 2.1.2 marcados
   como pendentes quando não são avaliáveis. A guia **Diagnóstico anual**
   mantém separadamente as barras docentes 0–100. Os resultados ficam em
   `dados_coletados/modelos_avaliacao/eng3_2025_2028/` ou
   `dados_coletados/modelos_avaliacao/eng3_2021_2024/`.

O painel inicial aponta para a página **Modelos CAPES** em vez de exibir
a soma parcial do quesito 2 como nota. A página **Otimizador anterior**
continua disponível, claramente identificada como legado. A página nova executa somente os
scripts corrigidos e mantém saídas separadas. A opção **Abrir resultado salvo**
verifica o `modelo_id` antes de mostrar um cálculo anterior.

O índice anual mede apenas a produção docente sob a regra escolhida. As
escalas são 0–100, mas os **dois métodos não têm a mesma fórmula**. A
comparação direta entre quadrienios exige reaplicar uma única ficha aos dois
conjuntos de dados. As produções faltantes, a permanência, a prova de
associação e a avaliação qualitativa ainda exigem conferência.

### Escalas de avaliação

Na avaliação de Engenharias III de **2021-2024**, o item 2.1 foi calculado
em escala 0-10, com pesos de 20% para 2.1.1, 10% para 2.1.2 e 70% para
2.1.3. O modelo histórico apresenta uma **estimativa** do 2.1.3 em 0-10,
mas os outros subitens não foram avaliados integralmente; portanto não
calcula o item 2.1 completo nem seu conceito.

Na ficha de **2025-2028**, o indicador bibliométrico 2.1.3 é `IND =
0,5 IBV + 0,5 IBA`, com componentes normalizados em 0-1. A conversão
`IND × 10` na tela é somente visual: a ficha não a estabelece como nota
CAPES do item 2.1. O conceito é determinado no processo de avaliação,
e a nota final atribuída ao programa tem escala **1-7**. O índice anual
0-100 é um diagnóstico próprio do aplicativo, não uma nota da CAPES.

### Diagnóstico do número antigo

Em `dados_coletados/otimizacao_2021_2024_percentil/resumo.csv`, o valor
`0,2154` é uma soma ponderada parcial, **não uma nota do quesito 2**.
O 2.1.3 desse arquivo é `0,4436` na escala interna do **otimizador
anterior**. Ele não representa a nota histórica de 2.1.3 em 0-10; a
conversão aritmética `4,436/10` não corrige a diferença entre as fórmulas.
O cálculo antigo presumiu 100 vagas docentes, mas alocou
25 artigos; 35 das 60 posições da amostra ficaram vazias. O 2.3.2 aparece
como zero porque a base não forneceu pares elegíveis. Esses resultados
não permitem concluir que a avaliação real do programa seja baixa.

## Verificação

```powershell
python -m unittest discover -s testes -v
python src/auditar_validacao_capes.py
```

O segundo comando gera `dados_coletados/auditoria_validacao/RELATORIO_VALIDACAO.md`
e `verificacao_publicacoes_2025.csv`. A regra histórica agora atribui 0,10
aos eventos e ao Qualis C no 2.1.3; periódicos com Qualis ausente continuam
pendentes de verificação e publicações de 2025 requerem prova de disponibilização
online em 2024. A ficha de reconsideração do PPGPO indica 2.1.3 = 7,24,
2.1 = 8,00 e nota final 4; esses números ainda não foram reproduzidos pelo app.

Treze testes automatizados passaram. A ponte do app executou o modelo histórico
com os CSVs da pasta original e um cadastro de teste, produzindo o JSON e
quatro linhas anuais, sem produzir uma nota real.
Neste ambiente, `customtkinter` e `pulp` não estão instalados; por isso a
abertura da janela e o solver CBC do modelo vigente precisam ser validados
na máquina com as dependências do aplicativo. A sintaxe dos arquivos Python
foi verificada.
