"""Página '👥 Corpo Docente' do aplicativo (mixin de PPGPOCapesApp)."""

from __future__ import annotations

import datetime as dt
import os
import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

import customtkinter as ctk
import pandas as pd

from app_capes import corpo_docente as cd
from app_capes import ui_kit as ui
from app_capes.ui_kit import COR, FONTE, dica

ABAS = ("Resumo", "Fichas por docente", "Lista 2.4.1", "Orientação", "Linhas de Pesquisa",
        "Colaboração", "Riscos & Recursos", "Simulador de Expansão")

KPIS = [
    ("perm", "Permanentes", "Docentes permanentes no período. Só eles entram nos indicadores da CAPES.", "destaque"),
    ("ind241", "Item 2.4.1", "Nota do item 2.4.1 (média de IBAD e IBPD), de 0 a 1. Mede a qualidade dos artigos dos "
     "docentes escritos com alunos ou egressos.", "sucesso"),
    ("nulas", "Vagas vazias", "Vagas da lista do 2.4.1 (entre os 60% usados pela CAPES) sem artigo com aluno/egresso. "
     "Cada vaga vazia conta como zero.", "alerta"),
    ("h2", "h2 médio (2.4.2)", "Maior N tal que o programa tem N permanentes com índice h ≥ N, na média dos anos.", "info"),
    ("pct", "h acima do limiar (2.4.3)", "Percentual de permanentes com índice h acima do limiar da área.", "info"),
    ("ori", "Orientandos / permanente", "Alunos regulares ativos divididos pelo número de permanentes.", "destaque"),
]

# Indicadores do simulador: (descrição, maior é melhor?)
SIM_SENTIDO = {
    "Permanentes": None, "NP (vagas 2.4.1)": None, "Entradas nulas na amostra 60%": False,
    "IBAD": True, "IBPD": True, "IND 2.4.1": True, "h2 médio (2.4.2)": True,
}
SIM_NOMES = {"NP (vagas 2.4.1)": "Vagas na lista do 2.4.1", "Entradas nulas na amostra 60%": "Vagas vazias (amostra 60%)"}


class CorpoDocentePageMixin:
    """Constrói a aba de avaliação do corpo docente e o simulador de expansão."""

    # ------------------------------------------------------------------ layout
    def _build_docentes_page(self) -> None:
        self.cd_result: cd.Avaliacao | None = None
        self.cd_remover: list[str] = []
        self.cd_novos: list[cd.DocenteHipotetico] = []
        self.cd_thread: threading.Thread | None = None
        self.cd_limiar = 15.0

        page = ctk.CTkFrame(self.container, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(3, weight=1)
        self.pages["docentes"] = page

        # Cabeçalho
        head = ctk.CTkFrame(page, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="Corpo Docente", font=ctk.CTkFont(family=FONTE, size=24, weight="bold"),
                     text_color=COR["texto"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(head, text="Avaliação pela ficha de Engenharias III (itens 1.1 e 2.4) e outros ângulos para "
                                "decidir sobre a expansão do corpo docente",
                     font=ctk.CTkFont(family=FONTE, size=13), text_color=COR["suave"]).grid(row=1, column=0, sticky="w")
        dica(ui.botao(head, "❔  Glossário", self._cd_glossario, "secundario", width=130),
             "Explica os termos usados nesta aba: IBAD, IBPD, h2, faixas F e P, vagas, sanduíche etc."
             ).grid(row=0, column=1, rowspan=2, sticky="e")

        # Parâmetros e ações
        ctrl = ctk.CTkFrame(page, corner_radius=12, fg_color=COR["superficie"], border_width=1, border_color=COR["borda"])
        ctrl.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        rot = dict(font=ctk.CTkFont(family=FONTE, size=13), text_color=COR["texto"])

        linha1 = ctk.CTkFrame(ctrl, fg_color="transparent")
        linha1.pack(fill="x", padx=14, pady=(12, 6))
        dica(ctk.CTkLabel(linha1, text="Período", **rot), "Anos do quadriênio a avaliar (ex.: 2021 a 2024, ou 2025 a 2028).").pack(side="left")
        self.cd_ini_entry = ctk.CTkEntry(linha1, width=64, justify="center")
        self.cd_ini_entry.insert(0, str(self.cfg.ano_inicio))
        self.cd_ini_entry.pack(side="left", padx=(8, 4))
        ctk.CTkLabel(linha1, text="até", **rot).pack(side="left", padx=2)
        self.cd_fim_entry = ctk.CTkEntry(linha1, width=64, justify="center")
        self.cd_fim_entry.insert(0, str(self.cfg.ano_fim))
        self.cd_fim_entry.pack(side="left", padx=(4, 22))

        dica(ctk.CTkLabel(linha1, text="Limiar do índice h", **rot),
             "Percentil 80 do h2 dos programas da área, usado no item 2.4.3. A CAPES só divulga esse valor na "
             "avaliação; 15 é um valor provisório.").pack(side="left")
        self.cd_limiar_entry = ctk.CTkEntry(linha1, width=56, justify="center")
        self.cd_limiar_entry.insert(0, "15")
        self.cd_limiar_entry.pack(side="left", padx=(8, 22))
        dica(self.cd_limiar_entry, "Percentil 80 do h2 da área (provisório: 15).")

        self.cd_ate_hoje_var = tk.BooleanVar(value=False)
        dica(ctk.CTkCheckBox(linha1, text=f"Considerar só os anos até {dt.date.today().year}",
                             variable=self.cd_ate_hoje_var, font=ctk.CTkFont(family=FONTE, size=13)),
             "Use no meio do quadriênio: os anos que ainda não aconteceram deixam de contar como vagas vazias."
             ).pack(side="left")

        dica(ui.botao(linha1, "▶  Avaliar corpo docente", self._cd_avaliar, "sucesso", width=210, height=38),
             "Calcula todos os indicadores com os dados já coletados. Leva poucos segundos."
             ).pack(side="right")

        linha2 = ctk.CTkFrame(ctrl, fg_color="transparent")
        linha2.pack(fill="x", padx=14, pady=(0, 12))
        dica(ui.botao(linha2, "📝  Editar cadastro", self._cd_abrir_cadastro, "secundario", width=170,
                      font=ctk.CTkFont(family=FONTE, size=12)),
             "Abre a planilha do corpo docente para corrigir categoria (permanente/colaborador), anos como "
             "permanente, linhas de pesquisa, Scopus IDs e índice h.").pack(side="left", padx=(0, 6))
        dica(ui.botao(linha2, "🔎  Buscar índice h", self._cd_buscar_h, "info", width=170,
                      font=ctk.CTkFont(family=FONTE, size=12)),
             "Consulta o índice h de cada docente no SciVal/Scopus. Precisa da API Key e da rede/VPN da UNIFESP ou do ITA."
             ).pack(side="left", padx=6)
        dica(ui.botao(linha2, "📥  Exportar para Excel", self._cd_exportar, "primario", width=180,
                      font=ctk.CTkFont(family=FONTE, size=12)),
             "Salva todas as tabelas e indicadores desta aba em uma planilha .xlsx, com nomes de coluna em português."
             ).pack(side="left", padx=6)
        self.cd_status_lbl = ctk.CTkLabel(linha2, text="Pronto para avaliar.", font=ctk.CTkFont(family=FONTE, size=12),
                                          text_color=COR["suave"])
        self.cd_status_lbl.pack(side="left", padx=14)

        # Cartões de indicadores
        kpi = ctk.CTkFrame(page, fg_color="transparent")
        kpi.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        self.cd_kpis: dict[str, ctk.CTkLabel] = {}
        self.cd_kpi_sub: dict[str, ctk.CTkLabel] = {}
        for i, (k, titulo, texto, tom) in enumerate(KPIS):
            kpi.grid_columnconfigure(i, weight=1, uniform="kpi")
            card = ctk.CTkFrame(kpi, corner_radius=12, fg_color=COR["superficie"], border_width=1, border_color=COR["borda"])
            card.grid(row=0, column=i, padx=(0 if i == 0 else 5, 0 if i == len(KPIS) - 1 else 5), sticky="nsew")
            barra = ctk.CTkFrame(card, width=4, height=40, corner_radius=2, fg_color=COR[tom])
            barra.pack(side="left", fill="y", padx=(8, 0), pady=10)
            corpo = ctk.CTkFrame(card, fg_color="transparent")
            corpo.pack(side="left", fill="both", expand=True, padx=10, pady=8)
            t = ctk.CTkLabel(corpo, text=titulo, font=ctk.CTkFont(family=FONTE, size=12), text_color=COR["suave"], anchor="w")
            t.pack(anchor="w")
            v = ctk.CTkLabel(corpo, text="—", font=ctk.CTkFont(family=FONTE, size=24, weight="bold"),
                             text_color=COR["texto"], anchor="w")
            v.pack(anchor="w")
            s = ctk.CTkLabel(corpo, text=" ", font=ctk.CTkFont(family=FONTE, size=11), text_color=COR["suave"], anchor="w")
            s.pack(anchor="w")
            for w in (card, corpo, t, v, s):
                dica(w, texto)
            self.cd_kpis[k], self.cd_kpi_sub[k] = v, s

        # Abas
        tabs = self.cd_tabs = ctk.CTkTabview(page, corner_radius=12, fg_color=COR["superficie"],
                                             border_width=1, border_color=COR["borda"],
                                             segmented_button_selected_color=ui.BOTAO["primario"][0],
                                             segmented_button_selected_hover_color=ui.BOTAO["primario"][1])
        tabs.grid(row=3, column=0, sticky="nsew")
        tabs._segmented_button.configure(font=ctk.CTkFont(family=FONTE, size=13))  # noqa: SLF001
        for nome in ABAS:
            tabs.add(nome)

        self.cd_text = self._cd_caixa_texto(tabs.tab("Resumo"), altura=None)
        self.cd_text.pack(fill="both", expand=True, padx=4, pady=4)
        ui.escrever(self.cd_text, [
            "# Como começar",
            "- Escolha o período e clique em ▶ Avaliar corpo docente.",
            "- Na primeira vez, o app cria a planilha do corpo docente com a lista do site do PPG-PO. "
            "Em 📝 Editar cadastro, confira quem é permanente, os anos e as linhas de cada docente.",
            "- Passe o mouse sobre os títulos das colunas, cartões e botões para ver o que cada um significa.",
            "- O botão ❔ Glossário explica os termos da ficha da CAPES.",
        ])

        self.cd_tree_fichas = self._cd_make_tree(tabs.tab("Fichas por docente"))
        self.cd_tree_fichas.bind("<Double-1>", lambda _e: self._cd_inspecionar(self.cd_tree_fichas, self.cd_result.fichas if self.cd_result else None))
        self.cd_tree_lista = self._cd_make_tree(tabs.tab("Lista 2.4.1"))
        self.cd_tree_lista.bind("<Double-1>", lambda _e: self._cd_inspecionar(self.cd_tree_lista, self.cd_result.lista if self.cd_result else None))

        self.cd_extra_tabs: dict[str, dict] = {}
        for aba, opcoes in (
            ("Orientação", {"Carga por docente": "carga", "Alunos com prazo vencido": "atrasados"}),
            ("Linhas de Pesquisa", {"Linhas": "linhas"}),
            ("Colaboração", {"Por docente": "rede", "Pares de coautores": "pares"}),
            ("Riscos & Recursos", {"Risco de saída": "risco", "Projetos, financiadores e produção técnica": "recursos"}),
        ):
            self.cd_extra_tabs[aba] = self._cd_build_extra(tabs.tab(aba), opcoes)

        self._cd_build_simulador(tabs.tab("Simulador de Expansão"))

    # ------------------------------------------------------------- utilidades
    def _cd_caixa_texto(self, parent, altura: int | None = 150) -> ctk.CTkTextbox:
        kw = {"height": altura} if altura else {}
        return ctk.CTkTextbox(parent, corner_radius=10, fg_color=COR["superficie2"], border_width=0,
                              wrap="word", font=ctk.CTkFont(family=FONTE, size=12), **kw)

    def _cd_make_tree(self, parent) -> ttk.Treeview:
        box = ctk.CTkFrame(parent, corner_radius=10, fg_color=COR["superficie"])
        box.pack(fill="both", expand=True)
        box.grid_columnconfigure(0, weight=1)
        box.grid_rowconfigure(0, weight=1)
        tree = ttk.Treeview(box, style="Capes.Treeview", show="headings")
        vsb = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew", padx=(2, 0), pady=(2, 0))
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        ui.DicaCabecalho(tree)
        return tree

    def _cd_popular(self, tree: ttk.Treeview, df: pd.DataFrame) -> None:
        """Preenche a tabela com nomes de coluna em português e cores por situação."""
        self._populate_treeview(tree, df)
        if df.empty:
            return
        largos = {"docente": 280, "instituicao_doutorado": 330, "pos_doutorado": 300, "artigo": 400, "doi": 210,
                  "docente_a": 270, "docente_b": 270, "aluno": 250, "orientador": 250, "linha": 210,
                  "docentes": 600, "nomes_parceiros": 480, "motivos": 540, "financiadores": 380,
                  "coorientadores_no_exterior": 300, "sanduiches_paises": 200}
        for col in tree["columns"]:
            nome = ui.rotulo(col)
            tree.heading(col, text=nome)
            w = largos.get(col, max(90, min(230, 8 * len(nome) + 24)))
            tree.column(col, width=w, minwidth=60, stretch=False, anchor="w" if col in largos else "center")
        for iid in tree.get_children():
            i = int(iid)
            if i >= len(df):
                continue
            row = df.iloc[i]
            tag = None
            if row.get("risco_saida") == "alto" or row.get("carga") == "alta":
                tag = "risco_alto"
            elif row.get("risco_saida") == "médio" or row.get("carga") == "sem orientandos":
                tag = "risco_medio"
            if tag:
                tree.item(iid, tags=(tag,))

    def _cd_inspecionar(self, tree: ttk.Treeview, df: pd.DataFrame | None) -> None:
        if df is None:
            return
        sel = tree.focus()
        if sel and sel.isdigit() and int(sel) < len(df):
            linha = df.iloc[int(sel)]
            self._open_record_inspector(linha.rename(index=lambda c: c if c == "doi" else ui.rotulo(c)))

    def _cd_glossario(self) -> None:
        win = ctk.CTkToplevel(self)
        win.title("Glossário — Corpo Docente")
        win.geometry("760x620")
        win.transient(self)
        box = self._cd_caixa_texto(win, altura=None)
        box.pack(fill="both", expand=True, padx=16, pady=16)
        linhas = []
        for termo, texto in ui.GLOSSARIO:
            linhas += [f"# {termo}", texto]
        ui.escrever(box, linhas)
        ui.botao(win, "Fechar", win.destroy, "secundario", width=110).pack(pady=(0, 14))

    # ------------------------------------------------------ abas de ângulos
    def _cd_build_extra(self, parent, opcoes: dict[str, str]) -> dict:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)
        txt = self._cd_caixa_texto(parent, altura=165)
        txt.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 8))
        ui.escrever(txt, ["~ Clique em ▶ Avaliar corpo docente para ver esta análise."])
        info = {"texto": txt, "opcoes": opcoes, "atual": next(iter(opcoes.values()))}
        if len(opcoes) > 1:
            seg = ctk.CTkSegmentedButton(parent, values=list(opcoes), font=ctk.CTkFont(family=FONTE, size=12),
                                         selected_color=ui.BOTAO["primario"][0],
                                         selected_hover_color=ui.BOTAO["primario"][1],
                                         command=lambda v, i=info: self._cd_trocar_tabela(i, v))
            seg.set(next(iter(opcoes)))
            seg.grid(row=1, column=0, sticky="w", padx=4, pady=(0, 8))
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=2, column=0, sticky="nsew", padx=4, pady=(0, 4))
        info["tree"] = self._cd_make_tree(box)
        info["tree"].bind("<Double-1>", lambda _e, i=info: self._cd_inspecionar(
            i["tree"], self.cd_result.extras.get(i["atual"]) if self.cd_result else None))
        return info

    def _cd_trocar_tabela(self, info: dict, rotulo: str) -> None:
        info["atual"] = info["opcoes"][rotulo]
        self._cd_preencher_extra(info)

    def _cd_preencher_extra(self, info: dict) -> None:
        if self.cd_result is None:
            return
        self._cd_popular(info["tree"], self.cd_result.extras.get(info["atual"], pd.DataFrame()))

    # -------------------------------------------------------------- simulador
    def _cd_build_simulador(self, parent) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)
        rot = dict(font=ctk.CTkFont(family=FONTE, size=13), text_color=COR["texto"])
        titulo = dict(font=ctk.CTkFont(family=FONTE, size=14, weight="bold"), text_color=COR["destaque"])

        f_rem = ctk.CTkFrame(parent, corner_radius=10, fg_color=COR["superficie2"])
        f_rem.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 8))
        dica(ctk.CTkLabel(f_rem, text="Retirar um docente", **titulo),
             "Veja o efeito de um docente atual deixar o programa (aposentadoria, mudança para colaborador etc.)."
             ).grid(row=0, column=0, padx=14, pady=10, sticky="w")
        self.cd_rem_menu = ctk.CTkOptionMenu(f_rem, values=["(avalie primeiro)"], width=380,
                                             font=ctk.CTkFont(family=FONTE, size=13),
                                             fg_color=ui.BOTAO["secundario"][0], button_color=ui.BOTAO["secundario"][1])
        self.cd_rem_menu.grid(row=0, column=1, padx=10, pady=10, sticky="w")
        dica(ui.botao(f_rem, "➖  Retirar no cenário", self._cd_add_remocao, "secundario", width=180),
             "Inclui a saída deste docente no cenário. Os artigos dele saem da lista do 2.4.1 e as vagas dele deixam de existir."
             ).grid(row=0, column=2, padx=6, pady=10, sticky="w")

        f_new = ctk.CTkFrame(parent, corner_radius=10, fg_color=COR["superficie2"])
        f_new.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 8))
        ctk.CTkLabel(f_new, text="Incluir um docente novo (hipotético)", **titulo).grid(row=0, column=0, padx=14, pady=(10, 0), sticky="w")
        ctk.CTkLabel(f_new, text="Descreva o perfil esperado de quem entraria. Passe o mouse sobre cada campo para ver o que ele significa.",
                     font=ctk.CTkFont(family=FONTE, size=12), text_color=COR["suave"]).grid(row=1, column=0, padx=14, sticky="w")
        self.cd_new_fields: dict[str, ctk.CTkEntry] = {}
        campos = [
            ("nome", "Nome", "Novo docente", 150, "Só para identificar o docente no cenário."),
            ("anos", "Anos como permanente", "4", 50, "Quantos anos do quadriênio ele seria permanente (1 a 4). Conta a partir do último ano."),
            ("h", "Índice h", "10", 50, "Índice h esperado do docente (Scopus, sem autocitação). Influencia os itens 2.4.2 e 2.4.3."),
            ("artigos", "Artigos com aluno por ano", "1", 50, "Quantos artigos por ano ele publicaria com alunos ou egressos do "
             "programa. São esses artigos que ocupam as vagas do item 2.4.1."),
            ("dout", "Ano de término do doutorado", "", 70, "Ano em que o docente concluiu o doutorado. Quem tem menos de 3 anos de "
             "doutorado e h abaixo do limiar não conta no item 2.4.3. Pode deixar vazio."),
            ("f", "Faixa FWCI esperada", "3", 50, "Faixa de impacto esperada desses artigos: 1 = melhor (FWCI ≥ 1,0) até 8 = pior."),
            ("p", "Faixa do periódico esperada", "3", 50, "Faixa esperada dos periódicos onde publicaria: 1 = melhor (percentil ≥ 95) até 8 = pior."),
        ]
        rot = dict(font=ctk.CTkFont(family=FONTE, size=12), text_color=COR["texto"])
        grade = ctk.CTkFrame(f_new, fg_color="transparent")
        grade.grid(row=2, column=0, sticky="w", padx=8, pady=(4, 10))
        for i, (k, nome, padrao, w, texto) in enumerate(campos):
            r, c = divmod(i, 4)
            dica(ctk.CTkLabel(grade, text=nome, **rot), texto).grid(row=r, column=2 * c, padx=(8, 6), pady=3, sticky="e")
            e = ctk.CTkEntry(grade, width=w, justify="center")
            e.insert(0, padrao)
            e.grid(row=r, column=2 * c + 1, padx=(0, 10), pady=3, sticky="w")
            dica(e, texto)
            self.cd_new_fields[k] = e
        dica(ui.botao(grade, "➕  Incluir no cenário", self._cd_add_novo, "primario", width=180),
             "Adiciona este docente hipotético ao cenário. Você pode incluir vários.").grid(row=1, column=6, columnspan=2, padx=8, sticky="w")

        f_run = ctk.CTkFrame(parent, fg_color="transparent")
        f_run.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 8))
        dica(ui.botao(f_run, "⚡  Simular cenário", self._cd_simular, "sucesso", width=170, height=38),
             "Compara os indicadores atuais com os do cenário montado acima.").pack(side="left")
        ui.botao(f_run, "🧹  Limpar", self._cd_limpar, "secundario", width=110, height=38).pack(side="left", padx=8)
        self.cd_cenario_lbl = ctk.CTkLabel(f_run, text="Cenário vazio.", justify="left",
                                           font=ctk.CTkFont(family=FONTE, size=12), text_color=COR["suave"])
        self.cd_cenario_lbl.pack(side="left", padx=12)

        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=3, column=0, sticky="nsew", padx=4, pady=(0, 4))
        self.cd_sim_tree = self._cd_make_tree(box)
        self.cd_sim_tree["columns"] = ("indicador", "atual", "cenario", "diferenca", "efeito")
        for col, nome, w, anc in (("indicador", "Indicador", 330, "w"), ("atual", "Atual", 120, "center"),
                                  ("cenario", "Cenário", 120, "center"), ("diferenca", "Diferença", 120, "center"),
                                  ("efeito", "Efeito", 140, "center")):
            self.cd_sim_tree.heading(col, text=nome)
            self.cd_sim_tree.column(col, width=w, anchor=anc, stretch=col == "indicador")
        ui.tags_tabela(self.cd_sim_tree)

    # --------------------------------------------------------------- execução
    def _cd_periodo(self) -> bool:
        try:
            ini, fim = int(self.cd_ini_entry.get()), int(self.cd_fim_entry.get())
            limiar = float(self.cd_limiar_entry.get().replace(",", "."))
            if ini > fim or limiar < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Parâmetros inválidos", "Verifique o período e o limiar do índice h.")
            return False
        self.cfg.ano_inicio, self.cfg.ano_fim = ini, fim
        self.cd_limiar = limiar
        self.cfg.save()
        self._update_sidebar_badges()
        return True

    def _cd_run(self, nome: str, fn) -> None:
        if self.cd_thread and self.cd_thread.is_alive():
            messagebox.showinfo("Em execução", "Aguarde a tarefa atual do Corpo Docente terminar.")
            return
        self.cd_status_lbl.configure(text=f"⏳  {nome}...", text_color=COR["info"])

        def wrapper():
            try:
                self.ui_queue.put(("cd_done", fn()))
            except Exception as exc:  # noqa: BLE001
                self.ui_queue.put(("cd_error", str(exc)))

        self.cd_thread = threading.Thread(target=wrapper, daemon=True)
        self.cd_thread.start()

    def _cd_log(self, msg: str) -> None:
        self.ui_queue.put(("cd_log", msg))

    def _cd_avaliar(self) -> None:
        if not self._cd_periodo():
            return
        ate = dt.date.today().year if self.cd_ate_hoje_var.get() else None
        limiar = self.cd_limiar
        self._cd_run("Avaliando", lambda: cd.avaliar_corpo_docente(self.cfg, limiar, self._cd_log, ate_ano=ate))

    def _cd_buscar_h(self) -> None:
        if not self.cfg.scopus_api_key.strip():
            messagebox.showwarning("Sem API Key", "Configure a chave da Elsevier na aba ⚙️ API Key & Arquivos.")
            return
        if not self._cd_periodo():
            return

        def job():
            self._cd_log("Buscando índice h (conecte-se à rede/VPN da UNIFESP ou do ITA)...")
            cd.atualizar_indices_h(self.cfg, self._cd_log, self.stop_event)
            ate = dt.date.today().year if self.cd_ate_hoje_var.get() else None
            return cd.avaliar_corpo_docente(self.cfg, self.cd_limiar, self._cd_log, ate_ano=ate)

        self._cd_run("Buscando índice h", job)

    def _cd_on_event(self, kind: str, payload) -> None:
        if kind == "cd_log":
            self.cd_status_lbl.configure(text=str(payload)[:110], text_color=COR["suave"])
            try:
                self.log_box.insert("end", str(payload) + "\n")
            except Exception:  # noqa: BLE001
                pass
        elif kind == "cd_error":
            self.cd_status_lbl.configure(text="❌  Erro na avaliação", text_color=COR["perigo"])
            messagebox.showerror("Erro na avaliação do corpo docente", str(payload))
        elif kind == "cd_done" and isinstance(payload, cd.Avaliacao):
            self.cd_result = payload
            self.cd_status_lbl.configure(text=f"✅  Avaliação concluída ({payload.indicadores['periodo']})",
                                         text_color=COR["sucesso"])
            self._cd_render()

    # ---------------------------------------------------------------- render
    def _cd_render(self) -> None:
        av = self.cd_result
        if av is None:
            return
        ind = av.indicadores
        carga = av.extras.get("indicadores", {}).get("carga", {})
        ori = carga.get("ativos_por_permanente", ind["orientandos_andamento_por_permanente"])
        valores = {
            "perm": (f"{ind['permanentes']}", f"{ind['docentes_cadastrados']} no cadastro"),
            "ind241": (f"{ind['IND_2.4.1']:.3f}", f"IBAD {ind['IBAD']:.2f} · IBPD {ind['IBPD']:.2f}"),
            "nulas": (f"{ind['nulas_amostra']} de {ind['NP60']}", f"{ind['preenchidas']} vagas preenchidas"),
            "h2": (f"{ind['h2_medio']:.1f}", "sem índice h no cadastro" if ind["h2_medio"] == 0 else "média dos anos"),
            "pct": (f"{ind['pct_h_acima_medio']:.0f}%", f"limiar h ≥ {ind['limiar_h']:g}"),
            "ori": (f"{ori:.1f}", f"{carga.get('alunos_ativos', '—')} alunos ativos"),
        }
        for k, (v, s) in valores.items():
            self.cd_kpis[k].configure(text=v)
            self.cd_kpi_sub[k].configure(text=s)

        self._cd_popular(self.cd_tree_fichas, av.fichas)
        self._cd_popular(self.cd_tree_lista, av.lista)
        for info in self.cd_extra_tabs.values():
            self._cd_preencher_extra(info)
        self._cd_textos_extras()

        nomes = av.fichas.loc[av.fichas["anos_permanente"] > 0, "docente"].tolist()
        self.cd_rem_menu.configure(values=nomes or ["(nenhum permanente)"])
        if nomes:
            self.cd_rem_menu.set(nomes[0])

        anos = lambda d: " · ".join(f"{a}: {v:.0f}" for a, v in d.items()) or "—"  # noqa: E731
        alertas_ficha = [a for a in av.alertas if not a.startswith("Linha '")]
        ui.escrever(self.cd_text, [
            f"# Período {ind['periodo']}",
            f"{ind['docentes_cadastrados']} docentes no cadastro: {ind['permanentes']} permanentes e "
            f"{ind['colaboradores']} colaboradores.",
            "# Item 2.4.1 · Publicações com alunos e egressos",
            f"- A lista tem {ind['NP']} vagas (uma por ano de cada permanente). A CAPES usa os 60% melhores: {ind['NP60']} vagas.",
            f"- {ind['preenchidas']} vagas preenchidas; {ind['nulas_amostra']} vagas vazias entre as {ind['NP60']} usadas.",
            f"- IBAD (impacto dos artigos) = {ind['IBAD']:.3f} · IBPD (qualidade dos periódicos) = {ind['IBPD']:.3f} · "
            f"nota do item = {ind['IND_2.4.1']:.3f}",
            "# Item 2.4.2 · Índice h2",
            f"- Por ano: {anos(ind['h2_por_ano'])} · média = {ind['h2_medio']:.2f}",
            "# Item 2.4.3 · Docentes acima do limiar de índice h",
            f"- Limiar usado: h ≥ {ind['limiar_h']:g} (provisório até a CAPES divulgar o da área).",
            f"- Por ano: {anos(ind['pct_h_acima_por_ano'])} · média = {ind['pct_h_acima_medio']:.1f}%",
            "# Item 1.1 · Adequação do corpo docente",
            f"- Em início de carreira (menos de 10 anos de doutorado): {ind['pct_inicio_carreira']:.0f}%",
            f"- Doutorado no exterior: {ind['pct_doutorado_exterior']:.0f}% · {ind['instituicoes_doutorado_distintas']} "
            f"instituições de doutorado diferentes (mais comum: {ind['maior_concentracao_doutorado']})",
            f"- Bolsistas de produtividade do CNPq: {ind['pct_bolsa_pq']:.0f}%",
            "# Pontos de atenção",
            *[f"! {a}" for a in alertas_ficha],
            "~ Dedicação (DE / 15h semanais) e internacionalização (2.4.4) são avaliadas de forma qualitativa. "
            "As colunas 'Corpos editoriais' e 'Prêmios no período' das fichas ajudam a reunir evidências.",
        ])

    # -------------------------------------------------------------- simulador
    def _cd_texto_cenario(self) -> None:
        partes = []
        if self.cd_remover:
            partes.append("Saem: " + ", ".join(self.cd_remover))
        if self.cd_novos:
            partes.append("Entram: " + ", ".join(
                f"{n.nome} (h {n.h:g}, {n.artigos_por_ano} artigo(s)/ano em F{n.faixa_f})" if n.h is not None
                else f"{n.nome} ({n.artigos_por_ano} artigo(s)/ano em F{n.faixa_f})" for n in self.cd_novos))
        self.cd_cenario_lbl.configure(text="\n".join(partes) or "Cenário vazio.")

    def _cd_add_remocao(self) -> None:
        nome = self.cd_rem_menu.get()
        if self.cd_result is not None and nome in self.cd_result.fichas["docente"].values and nome not in self.cd_remover:
            self.cd_remover.append(nome)
            self._cd_texto_cenario()

    def _cd_add_novo(self) -> None:
        f = {k: e.get().strip().replace(",", ".") for k, e in self.cd_new_fields.items()}
        try:
            novo = cd.DocenteHipotetico(
                nome=f["nome"] or f"Novo docente {len(self.cd_novos) + 1}",
                anos=max(1, min(int(f["anos"] or 4), 4)),
                h=float(f["h"]) if f["h"] else None,
                artigos_por_ano=max(0, int(f["artigos"] or 0)),
                faixa_f=max(1, min(int(f["f"] or 3), 8)),
                faixa_p=max(1, min(int(f["p"] or 3), 8)),
                ano_doutorado=int(f["dout"]) if f["dout"] else None,
            )
        except ValueError:
            messagebox.showwarning("Valores inválidos", "Use números inteiros nos campos do docente hipotético.")
            return
        self.cd_novos.append(novo)
        self._cd_texto_cenario()

    def _cd_limpar(self) -> None:
        self.cd_remover, self.cd_novos = [], []
        self._cd_texto_cenario()
        self.cd_sim_tree.delete(*self.cd_sim_tree.get_children())

    def _cd_simular(self) -> None:
        if self.cd_result is None:
            messagebox.showinfo("Avalie primeiro", "Clique em ▶ Avaliar corpo docente antes de simular.")
            return
        tab = cd.simular(self.cd_result, self.cfg, self.cd_limiar, self.cd_remover, self.cd_novos)
        tree = self.cd_sim_tree
        tree.delete(*tree.get_children())
        for i, r in tab.iterrows():
            nome = r["indicador"]
            sentido = SIM_SENTIDO.get(nome, True)
            dif = r["diferença"]
            if sentido is None or abs(dif) < 1e-9:
                efeito, tag = "—", ("impar" if i % 2 else "par")
            elif (dif > 0) == sentido:
                efeito, tag = "▲ melhora", "bom"
            else:
                efeito, tag = "▼ piora", "risco_alto"
            fmt = (lambda v: f"{v:.0f}") if nome in ("Permanentes", "NP (vagas 2.4.1)", "Entradas nulas na amostra 60%") else (lambda v: f"{v:.3f}")
            sinal = "+" if dif > 0 else ""
            tree.insert("", "end", values=(SIM_NOMES.get(nome, nome), fmt(r["atual"]), fmt(r["cenário"]),
                                           sinal + fmt(dif), efeito), tags=(tag,))

    # --------------------------------------------------------------- arquivos
    def _cd_abrir_cadastro(self) -> None:
        p = cd.criar_cadastro(self.cfg, self._cd_log)
        try:
            os.startfile(str(p))  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            webbrowser.open(Path(p).resolve().as_uri())
        messagebox.showinfo("Cadastro do corpo docente",
                            f"Edite e salve o arquivo (mantendo o formato CSV):\n{p}\n\n"
                            "Depois clique em ▶ Avaliar corpo docente novamente.")

    def _cd_exportar(self) -> None:
        if self.cd_result is None:
            messagebox.showinfo("Avalie primeiro", "Clique em ▶ Avaliar corpo docente antes de exportar.")
            return
        dest = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=f"Corpo_Docente_PPGPO_{self.cfg.ano_inicio}_{self.cfg.ano_fim}.xlsx",
            filetypes=[("Planilha Excel (.xlsx)", "*.xlsx")],
        )
        if not dest:
            return
        av = self.cd_result
        pt = lambda df: df.rename(columns=ui.rotulo)  # noqa: E731
        ind = {k: (str(v) if isinstance(v, dict) else v) for k, v in av.indicadores.items()}
        with pd.ExcelWriter(dest, engine="openpyxl") as w:
            pd.DataFrame(list(ind.items()), columns=["Indicador", "Valor"]).to_excel(w, sheet_name="Indicadores", index=False)
            pt(av.fichas).to_excel(w, sheet_name="Fichas por docente", index=False)
            pt(av.lista).to_excel(w, sheet_name="Lista 2.4.1", index=False)
            pd.DataFrame({"Ponto de atenção": av.alertas}).to_excel(w, sheet_name="Pontos de atenção", index=False)
            abas = {"carga": "Orientação", "atrasados": "Prazo vencido", "linhas": "Linhas de pesquisa",
                    "rede": "Colaboração", "pares": "Pares de coautores", "risco": "Risco de saída",
                    "recursos": "Projetos e produção técnica"}
            for chave, aba in abas.items():
                df = av.extras.get(chave)
                if df is not None and not df.empty:
                    pt(df).to_excel(w, sheet_name=aba, index=False)
            pd.DataFrame([(ui.rotulo(c), d) for c, (_, d) in ui.COLUNAS.items()],
                         columns=["Coluna", "Significado"]).drop_duplicates("Coluna").to_excel(w, sheet_name="Legenda", index=False)
            for ws in w.book.worksheets:  # largura das colunas
                for col in ws.columns:
                    larg = max((len(str(c.value)) for c in col if c.value is not None), default=8)
                    ws.column_dimensions[col[0].column_letter].width = min(max(10, larg + 2), 70)
        messagebox.showinfo("Exportado", f"Avaliação exportada para:\n{dest}")

    # ------------------------------------------------------ textos dos extras
    def _cd_textos_extras(self) -> None:
        av = self.cd_result
        ei = av.extras.get("indicadores", {}) if av else {}
        c, r, rec, ri = ei.get("carga", {}), ei.get("rede", {}), ei.get("recursos", {}), ei.get("risco", {})
        lista = lambda xs: ", ".join(xs) if xs else "nenhum"  # noqa: E731
        mes = lambda v: f"{v:.0f} meses" if v else "sem dados"  # noqa: E731
        linhas_df = av.extras.get("linhas", pd.DataFrame())
        textos = {
            "Orientação": [
                "# Carga de orientação",
                f"- {c.get('alunos_ativos', 0)} alunos regulares ativos ({c.get('ativos_mestrado', 0)} no mestrado, "
                f"{c.get('ativos_doutorado', 0)} no doutorado): {c.get('ativos_por_permanente', 0):.1f} por permanente.",
                f"- Tempo médio até a defesa: mestrado {mes(c.get('meses_medio_mestrado'))}, doutorado "
                f"{mes(c.get('meses_medio_doutorado'))} (referência: 24 e 48 meses). {c.get('titulados_periodo', 0)} titulados no período.",
                (f"! {c.get('pct_ativos_com_prazo_vencido', 0):.0f}% dos alunos ativos estão com o prazo de defesa vencido."
                 if c.get("pct_ativos_com_prazo_vencido") else "+ Nenhum aluno ativo com prazo de defesa vencido."),
                f"! Carga alta: {lista(c.get('docentes_carga_alta'))}" if c.get("docentes_carga_alta") else "+ Nenhum docente com carga alta.",
                f"! Permanentes sem orientandos ativos: {lista(c.get('permanentes_sem_orientandos'))}"
                if c.get("permanentes_sem_orientandos") else "+ Todos os permanentes têm orientandos.",
            ] if c else ["! Cadastro de alunos não encontrado (configure ALUNOS-Completo.csv na aba ⚙️)."],
            "Linhas de Pesquisa": [
                "# Cobertura das linhas de pesquisa",
                *[f"- {x['linha']}: {x['permanentes']} permanentes ({x['exclusivos_da_linha']} só nesta linha), "
                  f"cerca de {x['alunos_ativos_estimados']:.0f} alunos ativos, {x['alunos_por_docente']} alunos por docente."
                  for _, x in linhas_df.iterrows()],
                *[f"! {a}" for a in av.alertas if a.startswith("Linha '") or "coluna 'linhas'" in a],
                "~ Alunos sem linha no cadastro de alunos são divididos entre as linhas do orientador.",
            ],
            "Colaboração": [
                "# Rede de colaboração",
                f"- {r.get('pares_de_coautores', 0)} pares de docentes publicaram juntos no período "
                f"({r.get('densidade_rede_pct', 0):.1f}% dos pares possíveis); {r.get('pares_entre_linhas', 0)} desses pares são entre linhas diferentes.",
                f"! Permanentes sem nenhum artigo com outro docente do programa: {lista(r.get('permanentes_sem_coautoria_interna'))}"
                if r.get("permanentes_sem_coautoria_interna") else "+ Todos os permanentes têm coautoria interna.",
                f"- Internacional: {r.get('alunos_com_sanduiche', 0)} alunos fizeram sanduíche "
                f"({', '.join(r.get('paises_sanduiche', [])) or '—'}). Coorientadores no exterior aparecem na tabela por docente.",
            ],
            "Riscos & Recursos": [
                "# Risco de saída (estimativa)",
                f"! Alto: {lista(ri.get('alto'))}" if ri.get("alto") else "+ Nenhum docente com risco alto.",
                f"- Médio: {lista(ri.get('medio'))}",
                "# Captação de recursos e produção técnica (Lattes, só permanentes)",
                f"- {rec.get('projetos_periodo', 0)} projetos de pesquisa ativos no período; {rec.get('permanentes_coordenando_projeto', 0)} "
                f"permanentes coordenam projeto e {rec.get('permanentes_com_projeto_financiado', 0)} têm projeto financiado "
                f"({rec.get('projetos_com_empresa', 0)} com empresa).",
                f"- Financiadores: {', '.join(rec.get('financiadores', [])) or '—'}",
                f"- {rec.get('patentes_periodo', 0)} patentes, {rec.get('software_registrado_periodo', 0)} softwares registrados e "
                f"{rec.get('producao_tecnica_periodo', 0)} itens de produção técnica no período.",
            ],
        }
        for aba, linhas in textos.items():
            ui.escrever(self.cd_extra_tabs[aba]["texto"], linhas)
