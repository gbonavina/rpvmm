# Aplicativo Desktop PPG-PO CAPES — Guia Rápido

> **Atualização:** para os resultados pelas regras 2021–2024 ou 2025–2028,
> use a página **Modelos CAPES (2021/2025)** e a guia **Item 2.1**.
> A etapa de otimização descrita abaixo é o cálculo anterior e sua soma
> parcial não é uma nota CAPES. Veja `LEIA-ME-INTEGRACAO.md`.

Este aplicativo desktop unifica **todo o pipeline de coleta de dados, correlação semântica e otimização CAPES (Engenharias III)** do PPG-PO (UNIFESP/ITA), sem necessidade de servidor web, banco de dados externo ou edição de código.

---

## Como Abrir o Aplicativo

Basta dar **duplo-clique** no arquivo:

```text
Iniciar_Aplicativo_CAPES.bat
```

*(Na primeira execução em um computador novo, ele verifica e instala automaticamente qualquer biblioteca Python faltante e já abre a janela do programa).*

Se preferir abrir pelo terminal:
```powershell
python aplicativo_capes.py
```

---

## Passo a Passo para Qualquer Usuário (Zero Código)

> **Quer uma visão geral?** O app abre no **🧭 Painel Geral**, que se monta sozinho em cerca de meio minuto com os dados já coletados (não precisa de internet nem de VPN). Ele mostra, lado a lado, o quadriênio 2021–2024 e o atual 2025–2028 (parcial): uma conferência da coleta (✓ coletado, ! conferir, ✕ falta coletar), os números do corpo docente e do corpo discente com a variação entre os quadriênios (verde = melhorou, vermelho = piorou; totais comparados pela média por ano) e uma tabela ano a ano. Passe o mouse sobre um nome para ver o que ele mede. Use **🔄 Atualizar painel** depois de uma coleta nova e **📥 Exportar para Excel** para levar o painel para uma planilha. Os detalhes por docente continuam na aba `👥 Corpo Docente`.

1. **Configurar a API Key (`⚙️ API Key & Arquivos`):**
   * Abra a aba **⚙️ API Key & Arquivos** no menu lateral esquerdo.
   * Cole sua chave gratuita da Elsevier/Scopus (`X-ELS-APIKey`, obtida em [dev.elsevier.com](https://dev.elsevier.com/)).
   * Conecte-se ao Wi-Fi/VPN institucional da **UNIFESP** ou do **ITA** (ou preencha o campo opcional `InstToken`) para habilitar resumos completos e FWCI direto da API SciVal.
   * Clique em **🔌 Testar Conexão API Agora** para validar cada serviço em tempo real e depois em **💾 Salvar Configurações**.
   * Caso queira atualizar a planilha de alunos (`ALUNOS-Completo.csv`) ou a tabela do Qualis (`.xlsx` ou `.csv`), basta clicar em **Procurar...** na mesma tela.

2. **Executar a Coleta Automática (`🚀 Coleta Automática`):**
   * Escolha o intervalo de anos (ex.: botões rápidos **`2021–2024`** ou **`2025–2028`**, ou digite qualquer período).
   * Clique em **▶️ EXECUTAR PIPELINE COMPLETO** (ou rode apenas a etapa desejada individualmente):
     * **Passo 1 (Lattes):** Extrai artigos dos docentes no período e consolida orientandos elegíveis (excluindo pós-doutorandos). Possui também botão para abrir o navegador e baixar currículos Lattes novos com detecção automática de CAPTCHA.
     * **Passo 2 (Scopus + SciVal + CiteScore + Qualis):** Coleta citações, resumo, periódico, ISSN (com fallback automático na API pública do Crossref), **FWCI (`F1..F8`)**, **Percentil CiteScore (`P1..P8`)** e **Qualis (`A1..C`)**.
     * **Passo 3 (Discentes & Defesas):** Identifica coautorias com mestrandos, doutorandos e egressos do PPG-PO, posição de **1º autor**, **ano de defesa** e **orientador** (com opção de busca ampliada pelos Perfis Scopus).
     * **Passo 4 (Teses Sophia/ITA & Correlação Tese × Artigo):** Coleta teses/dissertações no acervo Sophia/ITA e calcula a similaridade semântica via IA (`all-MiniLM-L6-v2`) entre tese/defesa e artigo publicado.
     * **Passo 5 (Otimização CAPES):** Resolve o modelo matemático MILP (PuLP/CBC) para alocação ótima nos subitens `2.4.1`, `2.1.3` e `Índice D`.

3. **Consultar DOIs Avulsos (`🔎 Consulta Rápida DOI`):**
   * Cole um ou vários DOIs e clique em **🔍 Consultar DOIs Agora** para obter imediatamente todas as métricas CAPES e exportar para Excel.

4. **Visualizar, Filtrar e Exportar (`📊 Dados & Exportação`):**
   * Alterne entre todas as tabelas geradas, pesquise em tempo real por docente, discente, DOI, revista ou estrato, dê **duplo-clique** em qualquer linha para ler o resumo completo e abrir o link do DOI, ou clique em **📥 Exportar Tudo em Excel (.xlsx)** para gerar uma planilha consolidada com todas as abas.

5. **Avaliar o Corpo Docente (`👥 Corpo Docente`):**
   * Escolha o período (ex.: `2021` a `2024` para o quadriênio fechado, `2025` a `2028` para o atual) e clique em **▶️ Avaliar Corpo Docente**. Marque **Só anos até o ano atual** para um diagnóstico no meio do quadriênio.
   * Na primeira vez é criado `dados_coletados/corpo_docente.csv` com a lista do site do PPG-PO. Clique em **📝 Editar Cadastro** e revise:
     * `categoria`: `permanente`, `colaborador` ou `verificar` (só permanentes entram nos indicadores);
     * `anos_permanente`: anos como permanente no quadriênio (ex.: `2025;2026;2027;2028`); vazio = todos;
     * `linhas`: linhas de pesquisa do docente, separadas por `;`;
     * `scopus_ids`: um ou mais Scopus Author IDs separados por `;`;
     * `h_index`: índice h sem autocitações (preenchido pelo botão abaixo ou à mão, a partir do SciVal).
   * **🔎 Buscar Índice h** consulta o SciVal (h sem autocitações) e, se não houver acesso, o Scopus (h com autocitações; a coluna `fonte_h` diz qual foi usado). Precisa da API Key e da rede/VPN da UNIFESP ou do ITA.
   * O resultado mostra:
     * **Fichas por docente**: artigos com discentes/egressos e melhor faixa F, vagas do 2.4.1 preenchidas, índice h, orientações no PPG-PO (Lattes), ano e instituição do doutorado, pós-doutorado, bolsa PQ, corpo editorial e prêmios;
     * **Lista 2.4.1**: alocação ótima dos artigos às vagas dos docentes (cada artigo conta para um só docente);
     * **Indicadores & Alertas**: IBAD, IBPD, h2 (2.4.2), % com h acima do limiar (2.4.3), indicadores do item 1.1 e alertas;
     * **Orientação**: alunos ativos por docente (mestrado, doutorado e coorientação), alunos com prazo de defesa vencido, tempo médio até a defesa e docentes com carga alta ou sem orientandos (a partir do `ALUNOS-Completo.csv`);
     * **Linhas de Pesquisa**: permanentes, alunos ativos e alunos por docente em cada linha, com alerta para linhas frágeis (coluna `linhas` do cadastro);
     * **Colaboração**: quem publica com quem dentro do programa, docentes sem coautoria interna, sanduíches e coorientadores no exterior;
     * **Riscos & Recursos**: risco de saída (tempo de doutorado, idade estimada pelo ano da graduação, vínculo em outra instituição) e projetos, financiadores, patentes, software e produção técnica tirados do Lattes;
     * **Simulador de Expansão**: retire docentes ou inclua docentes hipotéticos (anos, índice h, artigos com discente por ano e faixas F/P) e compare os indicadores.
   * **Passe o mouse** sobre o título de qualquer coluna, cartão, campo ou botão para ver o que ele significa. O botão **❔ Glossário** explica os termos da ficha (IBAD, IBPD, h2, faixas F e P, vagas, sanduíche...).
   * O **limiar h** do 2.4.3 é o percentil 80 do h2 dos programas da área, que a CAPES só divulga na avaliação. Ajuste o valor quando tiver uma referência.
   * Os arquivos ficam em `dados_coletados/corpo_docente_<período>/` e podem ser exportados em **📥 Exportar Avaliação (.xlsx)**.
