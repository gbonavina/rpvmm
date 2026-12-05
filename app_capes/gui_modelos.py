"""Página desktop para selecionar e analisar as duas fichas CAPES."""

from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from app_capes.modelos_bridge import RAIZ, executar_modelo
from app_capes import ui_kit as ui
from app_capes.relatorio_21 import PESOS_21, formatar_relatorio_21, nota_estimada_21
from app_capes.ui_kit import COR, FONTE, dica
from src.catalogo_modelos import MODELOS, ler_resultado
from src.simulador_213 import VAGAS, carregar_candidatos, otimizar, pontuar, problemas, trocar


def _f(tam: int, negrito: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONTE, size=tam, weight="bold" if negrito else "normal")


class ModelosPageMixin:
    def _build_modelos_page(self) -> None:
        page = ctk.CTkScrollableFrame(self.container, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        self.pages["modelos"] = page

        # Cabeçalho: título + escolha da regra (quadriênio)
        topo = ctk.CTkFrame(page, fg_color="transparent")
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        dica(ctk.CTkLabel(topo, text="Nota CAPES estimada", font=_f(24, True), text_color=COR["texto"]),
             "Engenharias III. O item 2.1 é a nota estimada (0–10): 2.1.1 e 2.1.2 são informados, "
             "2.1.3 é calculado a partir das teses e artigos.").pack(side="left")
        self._rotulo_curto = {k: k[-9:].replace("_", "–") for k in MODELOS}
        self.modelo_por_rotulo = {self._rotulo_curto[k]: k for k in sorted(MODELOS, key=lambda k: k[-9:])}
        self.modelo_menu = ctk.CTkSegmentedButton(
            topo, values=list(self.modelo_por_rotulo), command=self._modelo_alterado,
            font=_f(13), height=32, selected_color=ui.BOTAO["primario"][0],
            selected_hover_color=ui.BOTAO["primario"][1])
        self.modelo_menu.pack(side="right")
        for rotulo, botao_seg in getattr(self.modelo_menu, "_buttons_dict", {}).items():
            v = MODELOS[self.modelo_por_rotulo[rotulo]]
            dica(botao_seg, f"{v['rotulo']} · {v['descricao_anual']}")
        self.modelo_menu.set(self._rotulo_curto["eng3_2025_2028"])

        # Cartões de resultado: um número principal e dois secundários.
        cartoes = ctk.CTkFrame(page, fg_color="transparent")
        cartoes.grid(row=1, column=0, sticky="ew")
        self.modelo_cartoes = {}
        self._dicas_cartoes = {}
        for i, (chave, titulo, peso) in enumerate((
            ("item21", "Item 2.1 estimado", 3),
            ("213", "2.1.3 · produção das teses", 2),
            ("docente", "Produção docente", 2),
        )):
            cartoes.grid_columnconfigure(i, weight=peso, uniform="cartao")
            card = ctk.CTkFrame(cartoes, corner_radius=10, fg_color=COR["superficie"])
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            rot = ctk.CTkLabel(card, text=titulo + "  ⓘ", font=_f(12), text_color=COR["suave"])
            rot.pack(anchor="w", padx=16, pady=(14, 0))
            linha_valor = ctk.CTkFrame(card, fg_color="transparent")
            linha_valor.pack(anchor="w", padx=16)
            valor = ctk.CTkLabel(linha_valor, text="—", font=_f(36 if chave == "item21" else 26, True),
                                 text_color=COR["texto"])
            valor.pack(side="left")
            ctk.CTkLabel(linha_valor, text="/ 100" if chave == "docente" else "/ 10", font=_f(14),
                         text_color=COR["suave"]).pack(side="left", padx=(6, 0), pady=(8, 0))
            if chave == "item21":
                self.modelo_barra = ctk.CTkProgressBar(card, height=6, progress_color=COR["destaque"],
                                                       fg_color=COR["superficie2"])
                self.modelo_barra.set(0)
                self.modelo_barra.pack(fill="x", padx=16, pady=(2, 6))
            detalhe = ctk.CTkLabel(card, text="", font=_f(12), justify="left", text_color=COR["suave"])
            detalhe.pack(anchor="w", padx=16, pady=(0, 14))
            self.modelo_cartoes[chave] = (valor, detalhe)
            self._dicas_cartoes[chave] = ui.Dica(rot, "")
        self._ultimo_modelo = None

        # Parâmetros: uma linha-resumo; os campos ficam recolhidos.
        param = ctk.CTkFrame(page, corner_radius=10, fg_color=COR["superficie"])
        param.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        param.grid_columnconfigure(1, weight=1)
        self._param_botao = ui.botao(param, "Parâmetros ▸", self._alternar_parametros, "fantasma",
                                     width=120, font=_f(13, True))
        self._param_botao.grid(row=0, column=0, padx=(8, 4), pady=8, sticky="w")
        self.modelo_status = ctk.CTkLabel(param, text="", font=_f(12), text_color=COR["suave"], anchor="w")
        self.modelo_status.grid(row=0, column=1, sticky="ew", padx=4)
        dica(ui.botao(param, "Abrir salvo", lambda: self._abrir_resultado_modelo(), "fantasma", width=100),
             "Recarrega o último resultado calculado para a regra selecionada.").grid(row=0, column=2, padx=4)
        self.modelo_executar = dica(ui.botao(param, "Calcular", self._executar_modelo_selecionado, "primario",
                                             width=110),
                                    "Roda o modelo da regra selecionada com os parâmetros abaixo.")
        self.modelo_executar.grid(row=0, column=3, padx=(4, 12), pady=8)

        self._param_corpo = ctk.CTkFrame(param, fg_color="transparent")
        self._param_corpo.grid_columnconfigure(1, weight=1)
        rot_csv = ctk.CTkLabel(self._param_corpo, text="Cadastro permanente  ⓘ", font=_f(12),
                               text_color=COR["suave"])
        rot_csv.grid(row=0, column=0, padx=(16, 8), pady=(0, 8), sticky="w")
        dica(rot_csv, "CSV com docente,anos de permanência real. Modelos vazios acompanham o pacote.")
        self.modelo_cadastro = ctk.CTkEntry(self._param_corpo, font=_f(12), height=30)
        self.modelo_cadastro.grid(row=0, column=1, padx=4, pady=(0, 8), sticky="ew")
        ui.botao(self._param_corpo, "Procurar", self._procurar_cadastro_modelo, "secundario",
                 width=90, height=30).grid(row=0, column=2, padx=(4, 12), pady=(0, 8))
        parametros = ctk.CTkFrame(self._param_corpo, fg_color="transparent")
        parametros.grid(row=1, column=0, columnspan=3, padx=12, pady=(0, 12), sticky="w")
        self.modelo_entradas = {}
        for i, (nome, legenda, valor, ajuda) in enumerate((
            ("fim", "Até o ano", "2026", "Último ano de dados usado (só na regra 2025–2028)."),
            ("sim_min", "Similaridade", "0,40", "Similaridade mínima tese–artigo para o par contar no 2.1.3."),
            ("fwci_max", "Teto FWCI", "3,0", "Cenário: FWCI acima deste valor é limitado (só na regra 2025–2028)."),
            ("n211", "Nota 2.1.1", "9,20", "Qualitativa; padrão = última avaliação do PPGPO."),
            ("n212", "Nota 2.1.2", "10,00", "Qualitativa; padrão = última avaliação do PPGPO."),
        )):
            dica(ctk.CTkLabel(parametros, text=legenda, font=_f(12), text_color=COR["suave"]), ajuda
                 ).grid(row=0, column=2 * i, padx=(4, 6))
            entrada = ctk.CTkEntry(parametros, width=70, height=30, font=_f(12))
            entrada.insert(0, valor)
            entrada.grid(row=0, column=2 * i + 1, padx=(0, 14))
            self.modelo_entradas[nome] = entrada
        for nome in ("n211", "n212"):
            self.modelo_entradas[nome].bind("<Return>", lambda _e: self._reexibir_modelo())
            self.modelo_entradas[nome].bind("<FocusOut>", lambda _e: self._reexibir_modelo())

        self.modelo_abas = ctk.CTkTabview(page, fg_color=COR["superficie"], corner_radius=10,
                                          segmented_button_selected_color=ui.BOTAO["primario"][0],
                                          segmented_button_selected_hover_color=ui.BOTAO["primario"][1])
        self.modelo_abas.grid(row=3, column=0, sticky="nsew", pady=(12, 12))
        aba_21 = self.modelo_abas.add("Composição")
        aba_sim = self.modelo_abas.add("Simulador 2.1.3")
        aba_anual = self.modelo_abas.add("Diagnóstico anual")
        self.modelo_composicao = ctk.CTkFrame(aba_21, fg_color="transparent")
        self.modelo_composicao.pack(fill="x", padx=8, pady=(4, 8))
        self._relatorio_botao = ui.botao(aba_21, "Ver relatório completo ▸", self._alternar_relatorio,
                                         "fantasma", width=190, height=28, font=_f(12))
        self._relatorio_botao.pack(anchor="w", padx=4)
        self.modelo_resumo = ctk.CTkTextbox(aba_21, height=300, font=_f(12), fg_color=COR["fundo"])
        self.modelo_anos = ctk.CTkFrame(aba_anual, fg_color="transparent")
        self.modelo_anos.pack(fill="both", expand=True, padx=8, pady=8)
        self.modelo_anos.grid_columnconfigure(1, weight=1)
        self._build_simulador(aba_sim)
        self._modelo_alterado(self.modelo_menu.get())

    def _alternar_parametros(self) -> None:
        if self._param_corpo.winfo_ismapped():
            self._param_corpo.grid_remove()
            self._param_botao.configure(text="Parâmetros ▸")
        else:
            self._param_corpo.grid(row=1, column=0, columnspan=4, sticky="ew")
            self._param_botao.configure(text="Parâmetros ▾")

    def _alternar_relatorio(self) -> None:
        if self.modelo_resumo.winfo_ismapped():
            self.modelo_resumo.pack_forget()
            self._relatorio_botao.configure(text="Ver relatório completo ▸")
        else:
            self.modelo_resumo.pack(fill="both", expand=True, padx=8, pady=(4, 8))
            self._relatorio_botao.configure(text="Ocultar relatório ▾")

    def _resumo_parametros(self) -> str:
        e = self.modelo_entradas
        partes = [f"Similaridade {e['sim_min'].get()}"]
        if self.modelo_por_rotulo[self.modelo_menu.get()] == "eng3_2025_2028":
            partes += [f"até {e['fim'].get()}", f"teto FWCI {e['fwci_max'].get()}"]
        partes += [f"2.1.1 = {e['n211'].get()}", f"2.1.2 = {e['n212'].get()}"]
        return "   ·   ".join(partes)

    def _modelo_alterado(self, _rotulo: str) -> None:
        ident = self.modelo_por_rotulo[self.modelo_menu.get()]
        self.modelo_cadastro.delete(0, "end")
        self.modelo_cadastro.insert(0, str(RAIZ / f"docentes_modelo_{ident[-9:]}.csv"))
        atual = ident == "eng3_2025_2028"
        self.modelo_entradas["fim"].configure(state="normal")
        self.modelo_entradas["fwci_max"].configure(state="normal" if atual else "disabled")
        self.modelo_entradas["fim"].delete(0, "end")
        self.modelo_entradas["fim"].insert(0, "2026" if atual else "2024")
        self.modelo_entradas["fim"].configure(state="normal" if atual else "disabled")
        self.modelo_status.configure(text=self._resumo_parametros())
        self.modelo_resumo.delete("1.0", "end")
        for widget in self.modelo_anos.winfo_children():
            widget.destroy()
        for widget in self.modelo_composicao.winfo_children():
            widget.destroy()
        self._limpar_cartoes()
        self._abrir_resultado_modelo(silencioso=True)

    def _limpar_cartoes(self) -> None:
        for chave in ("item21", "213", "docente"):
            self.modelo_cartoes[chave][0].configure(text="—")
            self.modelo_cartoes[chave][1].configure(text="Clique em Calcular")
        self.modelo_barra.set(0)

    def _reexibir_modelo(self) -> None:
        if self._ultimo_modelo:
            self._mostrar_resultado_modelo(*self._ultimo_modelo)

    def _procurar_cadastro_modelo(self) -> None:
        arquivo = filedialog.askopenfilename(initialdir=str(RAIZ), filetypes=[("CSV", "*.csv")])
        if arquivo:
            self.modelo_cadastro.delete(0, "end")
            self.modelo_cadastro.insert(0, arquivo)

    def _pasta_modelo(self, ident: str) -> Path:
        return Path(self.cfg.output_dir) / "modelos_avaliacao" / ident

    def _executar_modelo_selecionado(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showinfo("Em execução", "Aguarde a tarefa atual terminar.")
            return
        ident = self.modelo_por_rotulo[self.modelo_menu.get()]
        try:
            sim_min = float(self.modelo_entradas["sim_min"].get().replace(",", "."))
            fim = int(self.modelo_entradas["fim"].get()) if ident == "eng3_2025_2028" else 2024
            fwci_max = float(self.modelo_entradas["fwci_max"].get().replace(",", ".")) if ident == "eng3_2025_2028" else 1.5
        except ValueError:
            messagebox.showwarning("Parâmetros", "Informe anos e números válidos.")
            return
        cadastro = Path(self.modelo_cadastro.get().strip())
        saida = self._pasta_modelo(ident)
        self.modelo_executar.configure(state="disabled")
        self.modelo_status.configure(text="Calculando... aguarde o solucionador.")

        def tarefa():
            try:
                resumo, painel = executar_modelo(ident, cadastro, saida,
                                                 inicio=2025, fim=fim,
                                                 sim_min=sim_min, fwci_max=fwci_max)
                self.ui_queue.put(("modelos_done", (ident, resumo, painel)))
            except Exception as exc:
                self.ui_queue.put(("modelos_error", str(exc)))

        self.worker_thread = threading.Thread(target=tarefa, daemon=True)
        self.worker_thread.start()

    def _abrir_resultado_modelo(self, silencioso: bool = False) -> None:
        ident = self.modelo_por_rotulo[self.modelo_menu.get()]
        pasta = self._pasta_modelo(ident)
        try:
            import pandas as pd
            resumo = ler_resultado(pasta, ident)
            painel = pd.read_csv(pasta / "painel_anual.csv")
        except (OSError, ValueError, KeyError) as exc:
            if not silencioso:
                messagebox.showwarning("Resultado indisponível", str(exc))
            return
        self._mostrar_resultado_modelo(ident, resumo, painel)

    def _mostrar_resultado_modelo(self, ident, resumo, painel) -> None:
        self.modelo_executar.configure(state="normal")
        self._ultimo_modelo = (ident, resumo, painel)
        if self.modelo_por_rotulo[self.modelo_menu.get()] != ident:
            self.modelo_menu.set(self._rotulo_curto[ident])
            self._modelo_alterado(self.modelo_menu.get())
        self.modelo_status.configure(text=self._resumo_parametros())
        self.modelo_resumo.delete("1.0", "end")
        try:
            n211 = float(self.modelo_entradas["n211"].get().replace(",", "."))
            n212 = float(self.modelo_entradas["n212"].get().replace(",", "."))
        except ValueError:
            n211 = n212 = None
        self.modelo_resumo.insert("1.0", formatar_relatorio_21(resumo, n211, n212))
        br = lambda v, c=2: ui.num(v, c)  # noqa: E731
        historico = ident == "eng3_2021_2024"
        n213 = 10 * float(resumo["indicadores"]["2.1.3"])
        if n211 is not None:
            est = nota_estimada_21(resumo, n211, n212)
            nota = est["item_2_1"]
            self.modelo_cartoes["item21"][0].configure(text=br(nota))
            self.modelo_barra.set(max(0.0, min(1.0, nota / 10)))
            self.modelo_cartoes["item21"][1].configure(
                text="Oficial 2021–2024: 8,00 · Muito Bom" if historico else "Referência 2021–2024: 8,00")
            self._dicas_cartoes["item21"].texto = (
                f"0,2 × 2.1.1 ({br(n211)}) + 0,1 × 2.1.2 ({br(n212)}) + 0,7 × 2.1.3 ({br(n213)})\n"
                f"Regra {resumo['regras']}. Referência PPGPO (Quadrienal 2025): 7,89 = Bom; 8,00 = Muito Bom.")
            self._desenhar_composicao(est)
        contagens = resumo.get("contagens", {})
        self.modelo_cartoes["213"][0].configure(text=br(n213))
        self.modelo_cartoes["213"][1].configure(
            text=f"{contagens.get('indicacoes', '?')} de {contagens.get('vagas_indicacoes', 10)} indicações com artigo"
                 + ("  ·  oficial 7,24" if historico else ""))
        self._dicas_cartoes["213"].texto = ("Calculado pelo modelo: melhor lista de até 7 teses + 3 dissertações, "
                                            "cada uma com o artigo de maior pontuação ligado à tese.")
        item_doc = MODELOS[ident]["indicador_docente"]
        valor_doc = resumo["indicadores"].get(item_doc)
        if valor_doc is not None:
            self.modelo_cartoes["docente"][0].configure(text=br(100 * float(valor_doc), 1))
            self.modelo_cartoes["docente"][1].configure(
                text=f"Item {item_doc} · {resumo['periodo_dados'][0]}–{resumo['periodo_dados'][1]}")
            self._dicas_cartoes["docente"].texto = (f"Indicador do item {item_doc} no período. "
                                                    "O ano a ano está na aba Diagnóstico anual.")
        self._sim_carregar(ident, resumo)
        self.modelo_abas.set("Composição")
        for widget in self.modelo_anos.winfo_children():
            widget.destroy()
        ctk.CTkLabel(self.modelo_anos, text="Índice docente anual (0–100)", font=_f(13, True),
                     text_color=COR["texto"]).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        for i, (_, linha) in enumerate(painel.iterrows(), start=1):
            valor = max(0., min(100., float(linha["indice_docente_0_a_100"])))
            ctk.CTkLabel(self.modelo_anos, text=str(int(linha["ano"])), width=60, font=_f(12),
                         text_color=COR["suave"]).grid(row=i, column=0, padx=5, pady=5)
            barra = ctk.CTkProgressBar(self.modelo_anos, height=8, progress_color=COR["destaque"],
                                       fg_color=COR["superficie2"])
            barra.grid(row=i, column=1, sticky="ew", padx=8)
            barra.set(valor / 100)
            ctk.CTkLabel(self.modelo_anos, text=f"{br(valor, 1)}   ·   "
                         f"{int(linha['artigos_pontuados'])}/{int(linha['vagas'])} vagas", font=_f(12),
                         width=170, anchor="w").grid(row=i, column=2, padx=5)
        # Agregado do período: indicador quadrienal (lista única, vagas = soma dos
        # anos de permanência) e, à parte, a média simples dos índices anuais.
        item = MODELOS[ident]["indicador_docente"]
        peso_q2 = {"2.4.1": 0.30 * 0.50, "2.4.2": 0.40 * 0.40}[item]
        agregado = resumo.get("indicadores", {}).get(item)
        media_anual = float(painel["indice_docente_0_a_100"].mean()) if len(painel) else 0.0
        texto_agregado = f"Média dos anos: {br(media_anual, 1)}"
        ajuda = "Regras distintas geram índices distintos. Compare períodos com a mesma regra."
        if agregado is not None:
            texto_agregado = f"Período (item {item}): {br(100 * float(agregado), 1)}   ·   {texto_agregado}"
            ajuda = (f"Contribuição ao quesito 2: {br(peso_q2 * float(agregado), 4)} de {br(peso_q2)}.\n" + ajuda)
        dica(ctk.CTkLabel(self.modelo_anos, text=texto_agregado + "  ⓘ", font=_f(13, True), text_color=COR["texto"]),
             ajuda).grid(row=len(painel) + 1, column=0, columnspan=3, sticky="w", pady=(12, 0))
        if ("ano_em_andamento" in painel.columns and
                painel["ano_em_andamento"].astype(str).str.lower().eq("true").any()):
            ctk.CTkLabel(self.modelo_anos,
                         text="Ano corrente incompleto: compare com um corte equivalente do ano anterior.",
                         font=_f(12), text_color=COR["alerta"]).grid(
                             row=len(painel) + 4, column=0, columnspan=3, sticky="w", pady=(5, 0))

    def _desenhar_composicao(self, est: dict) -> None:
        """Tabela curta: subitem, origem, nota, peso e contribuição (mesmos números do relatório)."""
        tab = self.modelo_composicao
        for w in tab.winfo_children():
            w.destroy()
        for j, peso in enumerate((5, 2, 2, 2, 2)):
            tab.grid_columnconfigure(j, weight=peso, uniform="comp")
        for j, h in enumerate(("Subitem", "Origem", "Nota", "Peso", "Contribuição")):
            ctk.CTkLabel(tab, text=h, font=_f(12), text_color=COR["suave"], anchor="w" if j < 2 else "e"
                         ).grid(row=0, column=j, sticky="ew", padx=10, pady=(4, 6))
        linhas = (("2.1.1", "Qualidade das teses e dissertações", "informado"),
                  ("2.1.2", "Diversidade das bancas", "informado"),
                  ("2.1.3", "Produção associada às teses", "calculado"))
        def linha_sep(r):
            ctk.CTkFrame(tab, height=1, fg_color=COR["borda"]).grid(row=r, column=0, columnspan=5, sticky="ew")

        linha_sep(1)
        for i, (k, nome, origem) in enumerate(linhas, start=1):
            peso = PESOS_21[k]
            valores = (f"{k}  {nome}", origem, ui.num(est[k]), f"{int(round(peso * 100))}%",
                       ui.num(peso * est[k]))
            for j, v in enumerate(valores):
                cor_txt = COR["destaque"] if (j == 1 and origem == "calculado") else (
                    COR["suave"] if j == 1 else COR["texto"])
                ctk.CTkLabel(tab, text=v, font=_f(13, j == 4), text_color=cor_txt,
                             anchor="w" if j < 2 else "e", height=34
                             ).grid(row=2 * i, column=j, sticky="ew", padx=10)
            linha_sep(2 * i + 1)
        ctk.CTkLabel(tab, text="Item 2.1", font=_f(13, True), text_color=COR["texto"], anchor="w"
                     ).grid(row=9, column=0, sticky="ew", padx=10, pady=(8, 0))
        ctk.CTkLabel(tab, text=ui.num(est["item_2_1"]), font=_f(15, True), text_color=COR["destaque"], anchor="e"
                     ).grid(row=9, column=4, sticky="ew", padx=10, pady=(8, 0))

    # ------------------------------------------------------------------
    # Simulador do 2.1.3: ver e trocar os trabalhos indicados
    # ------------------------------------------------------------------
    def _build_simulador(self, aba) -> None:
        from tkinter import ttk
        self.sim_candidatos = None
        self.sim_selecao: list[int] = []
        self.sim_otimo: list[int] = []

        topo = ctk.CTkFrame(aba, fg_color="transparent")
        topo.pack(fill="x", padx=8, pady=(8, 2))
        self.sim_placar = ctk.CTkLabel(topo, text="Calcule ou abra um resultado para simular.",
                                       font=_f(15, True), text_color=COR["texto"], anchor="w", justify="left")
        self.sim_placar.pack(side="left")
        dica(ui.botao(topo, "Restaurar ótimo", self._sim_restaurar, "secundario", width=130),
             "Volta à lista ótima e ao limiar usados no cálculo do modelo.").pack(side="right")
        dica(ui.botao(topo, "Exportar", self._sim_exportar, "fantasma", width=90),
             "Salva a lista simulada em simulacao_2_1_3.csv na pasta do modelo.").pack(side="right", padx=8)
        self.sim_aviso = ctk.CTkLabel(aba, text="", anchor="w", justify="left", font=_f(12),
                                      text_color=COR["suave"])
        self.sim_aviso.pack(fill="x", padx=8)

        limiar = ctk.CTkFrame(aba, corner_radius=8, fg_color=COR["superficie2"])
        limiar.pack(fill="x", padx=8, pady=(10, 0))
        self.sim_limiar_rotulo = ctk.CTkLabel(limiar, text="Limiar de similaridade: 0,40", font=_f(13, True),
                                              text_color=COR["texto"], width=210, anchor="w")
        self.sim_limiar_rotulo.pack(side="left", padx=(14, 8), pady=8)
        dica(self.sim_limiar_rotulo, "Similaridade mínima tese–artigo. Abaixo dela o vínculo não é comprovado "
                                     "e a CAPES pode descartar a indicação. Mover o controle reotimiza a lista.")
        self.sim_limiar = ctk.CTkSlider(limiar, from_=0, to=1, number_of_steps=20,
                                        button_color=COR["destaque"], progress_color=COR["destaque"],
                                        command=self._sim_limiar_alterado)
        self.sim_limiar.set(0.40)
        self.sim_limiar.pack(side="left", fill="x", expand=True, padx=8)
        self.sim_limiar_info = ctk.CTkLabel(limiar, text="", font=_f(12), text_color=COR["suave"], anchor="w",
                                            justify="left", width=260)
        self.sim_limiar_info.pack(side="left", padx=(8, 14))

        colunas = ("titulado", "nivel", "orientador", "ano", "estrato", "fwci", "sim", "pontos", "artigo")
        larguras = (190, 90, 170, 55, 75, 60, 60, 70, 420)
        titulos = ("Titulado", "Nível", "Orientador", "Ano", "Veículo", "FWCI", "Simil.", "Pontos", "Artigo")

        def tabela(pai, altura):
            quadro = ctk.CTkFrame(pai, fg_color="transparent")
            arvore = ttk.Treeview(quadro, columns=colunas, show="headings", height=altura, style="Capes.Treeview")
            for c, t, w in zip(colunas, titulos, larguras):
                arvore.heading(c, text=t)
                arvore.column(c, width=w, minwidth=40, stretch=(c == "artigo"),
                              anchor="w" if c in ("titulado", "orientador", "artigo") else "center")
            barra = ttk.Scrollbar(quadro, orient="vertical", command=arvore.yview)
            arvore.configure(yscrollcommand=barra.set)
            arvore.pack(side="left", fill="both", expand=True)
            barra.pack(side="right", fill="y")
            arvore.tag_configure("indicado", foreground=ui.cor("destaque"))
            arvore.tag_configure("fraco", foreground="#7b8494")
            return quadro, arvore

        legenda = ("Pontos = 0,5 × veículo + 0,5 × FWCI (0–1). 2.1.3 = soma dos pontos ÷ 10 vagas; vaga vazia "
                   "vale zero. Trocar um titulado substitui o artigo dele.\nCinza: similaridade abaixo do limiar "
                   "(vínculo com a tese não comprovado), evento ou titulado sem artigo na base. Todos podem ser "
                   "indicados para reproduzir a lista enviada; o otimizador só usa os que pontuam pela regra. "
                   "Azul: já indicado.")

        def cabecalho(pai, titulo, ajuda):
            f = ctk.CTkFrame(pai, fg_color="transparent")
            dica(ctk.CTkLabel(f, text=titulo + "  ⓘ", font=_f(13, True), text_color=COR["texto"]),
                 legenda).pack(side="left")
            ctk.CTkLabel(f, text=ajuda, font=_f(12), text_color=COR["suave"]).pack(side="left", padx=10)
            return f

        cabecalho(aba, "Indicados", f"{VAGAS} vagas: até 7 teses e 3 dissertações · duplo clique remove"
                  ).pack(fill="x", padx=8, pady=(14, 4))
        quadro, self.sim_tab_sel = tabela(aba, 8)
        quadro.pack(fill="x", padx=8)
        self.sim_tab_sel.bind("<Double-1>", lambda _e: self._sim_remover())

        meio = cabecalho(aba, "Candidatos", "duplo clique indica")
        meio.pack(fill="x", padx=8, pady=(14, 4))
        ui.botao(meio, "Remover", self._sim_remover, "secundario", width=90, height=30).pack(side="right")
        ui.botao(meio, "Indicar", self._sim_indicar, "primario", width=90, height=30).pack(side="right", padx=8)
        self.sim_filtro = ctk.CTkEntry(meio, width=240, height=30, font=_f(12),
                                       placeholder_text="Filtrar por nome, orientador ou título")
        self.sim_filtro.pack(side="right", padx=8)
        self.sim_filtro.bind("<KeyRelease>", lambda _e: self._sim_render())
        quadro, self.sim_tab_cand = tabela(aba, 10)
        quadro.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.sim_tab_cand.bind("<Double-1>", lambda _e: self._sim_indicar())

    def _sim_carregar(self, ident, resumo) -> None:
        self._sim_ident = ident
        try:
            self.sim_candidatos = carregar_candidatos(self._pasta_modelo(ident))
        except (OSError, ValueError, KeyError) as exc:
            self.sim_candidatos = None
            self.sim_selecao = self.sim_otimo = []
            self.sim_placar.configure(text=str(exc))
            for arvore in (self.sim_tab_sel, self.sim_tab_cand):
                arvore.delete(*arvore.get_children())
            return
        self.sim_otimo = list(self.sim_candidatos.index[self.sim_candidatos["otimo"]])
        self.sim_selecao = list(self.sim_otimo)
        self._sim_limiar_modelo = self._limiar_do_modelo()
        self.sim_limiar.set(self._sim_limiar_modelo)
        self._sim_aplicar_limiar(self._sim_limiar_modelo, reotimizar=False)
        self._sim_render()

    def _limiar_do_modelo(self) -> float:
        try:
            return float(self.modelo_entradas["sim_min"].get().replace(",", "."))
        except ValueError:
            return 0.40

    def _sim_aplicar_limiar(self, valor: float, reotimizar: bool = True) -> None:
        c = self.sim_candidatos
        valor = round(float(valor), 2)
        sim = c["similaridade"].astype(float)
        c["elegivel"] = sim.ge(valor - 1e-9).fillna(False) & c["admissivel"]
        if reotimizar:
            self.sim_selecao = otimizar(c, valor)
        n_tit = c.loc[c["elegivel"], "titulado"].nunique()
        self.sim_limiar_rotulo.configure(text=f"Limiar de similaridade: {valor:.2f}".replace(".", ","))
        self.sim_limiar_info.configure(
            text=f"{int(c['elegivel'].sum())} pares · {n_tit} titulados   (modelo: {self._sim_limiar_modelo:.2f})"
                 .replace(".", ","))

    def _sim_limiar_alterado(self, valor) -> None:
        if self.sim_candidatos is None:
            return
        self._sim_aplicar_limiar(valor)
        self._sim_render()

    def _sim_notas(self, indices) -> tuple[float, float | None]:
        n213 = 10 * pontuar(self.sim_candidatos.loc[indices])["2.1.3"]
        try:
            n211 = float(self.modelo_entradas["n211"].get().replace(",", "."))
            n212 = float(self.modelo_entradas["n212"].get().replace(",", "."))
        except ValueError:
            return n213, None
        return n213, 0.2 * n211 + 0.1 * n212 + 0.7 * n213

    def _sim_render(self) -> None:
        c = self.sim_candidatos
        if c is None:
            return
        n213, item = self._sim_notas(self.sim_selecao)
        o213, oitem = self._sim_notas(self.sim_otimo)
        delta = n213 - o213
        br = lambda v: f"{v:.2f}".replace(".", ",")  # noqa: E731
        texto = f"2.1.3 simulado  {br(n213)}"
        texto += f"   ({'+' if delta >= 0 else ''}{br(delta)} vs. modelo {br(o213)})" if abs(delta) > 1e-9 else "   (= modelo)"
        if item is not None:
            texto += f"        Item 2.1  {br(item)}   (ótimo {br(oitem)})"
        self.sim_placar.configure(text=texto)
        sel = c.loc[self.sim_selecao]
        n_teses = int((sel["nivel"] == "tese").sum())
        aviso = (f"{len(sel)}/{VAGAS} vagas ({n_teses} teses, {len(sel) - n_teses} dissertações)  ·  "
                 f"{c.loc[c['elegivel'], 'titulado'].nunique()} titulados com artigo elegível")
        fracos = int((~sel["elegivel"]).sum())
        if fracos:
            aviso += f"  ·  {fracos} fora da regra ou abaixo do limiar (a CAPES pode descartar)"
        if c.loc[c["elegivel"], "titulado"].nunique() < VAGAS:
            aviso += "  ·  vagas sem candidato valem zero"
        self.sim_aviso.configure(text=aviso, text_color=COR["alerta"] if (fracos or len(sel) < VAGAS) else COR["suave"])

        def linha(i):
            r = c.loc[i]
            fwci = "-" if r["fwci"] != r["fwci"] else ui.num(r['fwci'])
            ano = "-" if r["ano"] != r["ano"] else int(r["ano"])
            nivel = "tese" if r["nivel"] == "tese" else "dissertação"
            sim = "-" if r["similaridade"] != r["similaridade"] else ui.num(r['similaridade'])
            return (r["titulado"], nivel, str(r["orientador"]).title(), ano, r["estrato"], fwci, sim,
                    ui.num(r['pontos'], 3), r["artigo"])

        self.sim_tab_sel.delete(*self.sim_tab_sel.get_children())
        for i in sorted(self.sim_selecao, key=lambda i: -c.loc[i, "pontos"]):
            self.sim_tab_sel.insert("", "end", iid=str(i), values=linha(i),
                                    tags=() if c.loc[i, "elegivel"] else ("fraco",))
        filtro = self.sim_filtro.get().strip().casefold()
        self.sim_tab_cand.delete(*self.sim_tab_cand.get_children())
        ordem = c.sort_values(["titulado", "pontos"], ascending=[True, False]).index
        for i in ordem:
            valores = linha(i)
            if filtro and filtro not in " ".join(map(str, valores)).casefold():
                continue
            tag = "indicado" if i in self.sim_selecao else ("" if c.loc[i, "elegivel"] else "fraco")
            self.sim_tab_cand.insert("", "end", iid=str(i), values=valores, tags=(tag,) if tag else ())

    def _sim_indicar(self) -> None:
        if self.sim_candidatos is None:
            return
        for iid in self.sim_tab_cand.selection():
            nova, msg = trocar(self.sim_selecao, self.sim_candidatos, int(iid))
            if msg:
                messagebox.showinfo("Simulador 2.1.3", msg)
                break
            self.sim_selecao = nova
        self._sim_render()

    def _sim_remover(self) -> None:
        escolha = {int(i) for i in self.sim_tab_sel.selection()}
        if escolha:
            self.sim_selecao = [i for i in self.sim_selecao if i not in escolha]
            self._sim_render()

    def _sim_restaurar(self) -> None:
        self.sim_limiar.set(self._sim_limiar_modelo)
        self._sim_aplicar_limiar(self._sim_limiar_modelo, reotimizar=False)
        self.sim_selecao = list(self.sim_otimo)
        self._sim_render()

    def _sim_exportar(self) -> None:
        if self.sim_candidatos is None:
            return
        destino = self._pasta_modelo(self._sim_ident) / "simulacao_2_1_3.csv"
        sel = self.sim_candidatos.loc[self.sim_selecao]
        sel.to_csv(destino, index=False, encoding="utf-8-sig")
        erros = problemas(sel)
        messagebox.showinfo("Simulador 2.1.3", f"Simulação salva em:\n{destino}" +
                            ("\n\nAtenção: " + "; ".join(erros) if erros else ""))
