"""Página 'Painel geral': panorama de tudo o que o app coleta, separado por quadriênio.

Os cálculos ficam em painel_geral.py; aqui só a interface. A página abre sozinha ao iniciar o
app e se atualiza no botão 🔄 (os cálculos rodam em segundo plano para a janela não travar).
"""

from __future__ import annotations

import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk
import pandas as pd

from app_capes import painel_geral as pg
from app_capes import ui_kit as ui
from app_capes.ui_kit import COR, FONTE, dica

# símbolo, rótulo e cor de cada situação da coleta
SITUACAO = {
    "ok": ("✓", "Coletado", "sucesso"),
    "alerta": ("!", "Conferir", "alerta"),
    "falta": ("✕", "Falta coletar", "perigo"),
}

# cartões do topo: (seção, nome da linha no painel, título curto)
DESTAQUES = [
    ("docente", "Permanentes", "Docentes permanentes"),
    ("docente", "Artigos publicados", "Artigos dos docentes"),
    ("discente", "Artigos com alunos/egressos", "Artigos com alunos"),
    ("docente", "FWCI médio", "FWCI médio dos docentes"),
    ("discente", "Ingressantes no mestrado", "Ingressantes · mestrado"),
    ("discente", "Ingressantes no doutorado", "Ingressantes · doutorado"),
    ("discente", "Mestres titulados", "Titulados · mestrado"),
    ("discente", "Doutores titulados", "Titulados · doutorado"),
]

COLUNAS_ANO = [
    ("ano", "Ano", "Ano civil."),
    ("quadriênio", "Quadriênio", "Quadriênio de avaliação da CAPES ao qual o ano pertence."),
    ("artigos_docentes", "Artigos dos docentes", "Artigos únicos (por DOI) publicados pelos docentes no ano."),
    ("artigos_com_alunos", "Artigos com alunos", "Artigos únicos com coautoria de alunos ou egressos no ano."),
    ("ingressos", "Ingressos", "Alunos regulares (mestrado + doutorado) que entraram no ano."),
    ("defesas", "Defesas", "Defesas de mestrado + doutorado no ano (cadastro de alunos)."),
    ("sophia", "Teses/dissertações (Sophia)", "Teses e dissertações do ano depositadas na biblioteca do ITA."),
]


def _f(tam: int, negrito: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONTE, size=tam, weight="bold" if negrito else "normal")


class PainelGeralMixin:
    """Constrói a página 🧭 Painel Geral."""

    # ------------------------------------------------------------------ layout
    def _build_painel_page(self) -> None:
        page = ctk.CTkScrollableFrame(self.container, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        self.pages["painel"] = page
        self.pg_resultado: pg.Painel | None = None
        self.pg_rodando = False

        topo = ctk.CTkFrame(page, fg_color="transparent")
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        dica(ctk.CTkLabel(topo, text="Painel geral", font=_f(24, True), text_color=COR["texto"]),
             "Panorama do que o aplicativo coletou, do corpo docente e do corpo discente, lado a lado por quadriênio."
             ).pack(side="left")
        self.pg_btn = dica(ui.botao(topo, "Atualizar", self._pg_atualizar, "primario", width=110),
                           "Lê de novo todos os dados já coletados e recalcula o painel. Leva cerca de meio minuto "
                           "e não precisa de internet nem de VPN.")
        self.pg_btn.pack(side="right")
        dica(ui.botao(topo, "Exportar Excel", self._pg_exportar, "secundario", width=130),
             "Salva o painel (conferência da coleta, corpo docente, corpo discente e ano a ano) em uma planilha .xlsx."
             ).pack(side="right", padx=8)
        self.pg_status = ctk.CTkLabel(topo, text="", font=_f(12), text_color=COR["suave"], anchor="e")
        self.pg_status.pack(side="right", padx=12)

        self.pg_avisos = ctk.CTkFrame(page, corner_radius=12, fg_color=("#fff8e6", "#2a2312"), border_width=1,
                                      border_color=COR["alerta"])
        self.pg_avisos.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        self.pg_avisos.grid_remove()

        self.pg_destaques = ctk.CTkFrame(page, fg_color="transparent")
        self.pg_destaques.grid(row=4, column=0, sticky="ew", pady=(0, 14))

        self.pg_corpo = ctk.CTkFrame(page, fg_color="transparent")
        self.pg_corpo.grid(row=5, column=0, sticky="ew")
        self.pg_corpo.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.pg_corpo, text="Montando o painel com os dados já coletados…", font=_f(15),
                     text_color=COR["suave"]).grid(row=0, column=0, sticky="w", pady=20)

        self.after(400, self._pg_atualizar)

    # ------------------------------------------------------------------ ações
    def _pg_atualizar(self) -> None:
        if self.pg_rodando:
            return
        self.pg_rodando = True
        self.pg_btn.configure(state="disabled")
        self.pg_status.configure(text="Carregando… (cerca de meio minuto)",
                                 text_color=COR["suave"])
        limiar = float(getattr(self, "cd_limiar", 15.0))

        def job() -> None:
            try:
                res = pg.montar_painel(self.cfg, limiar, log=lambda m: self.ui_queue.put(("pg_log", m)))
                self.ui_queue.put(("pg_done", res))
            except Exception as exc:  # noqa: BLE001
                self.ui_queue.put(("pg_error", f"{type(exc).__name__}: {exc}"))

        threading.Thread(target=job, daemon=True).start()

    def _pg_evento(self, kind: str, payload) -> None:
        if kind == "pg_log":
            self.pg_status.configure(text=str(payload)[:70], text_color=COR["suave"])
            return
        self.pg_rodando = False
        self.pg_btn.configure(state="normal")
        if kind == "pg_error":
            self.pg_status.configure(text="Não foi possível montar o painel", text_color=COR["perigo"])
            dica(self.pg_status, str(payload))
            return
        if kind == "pg_done":
            self.pg_resultado = payload
            try:
                self._pg_render(payload)
            except Exception as exc:  # noqa: BLE001
                self.pg_status.configure(text=f"Erro ao desenhar o painel: {exc}", text_color=COR["perigo"])
                return
            hora = pd.Timestamp.now().strftime("%H:%M")
            self.pg_status.configure(text=f"Atualizado às {hora}", text_color=COR["suave"])

    def _pg_exportar(self) -> None:
        r = self.pg_resultado
        if r is None:
            messagebox.showinfo("Painel ainda carregando", "Espere o painel terminar de carregar e tente de novo.")
            return
        dest = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Painel_Geral_PPGPO.xlsx",
                                            filetypes=[("Planilha Excel (.xlsx)", "*.xlsx")])
        if not dest:
            return
        rot = [q.rotulo_longo for q in r.quadrienios]
        coleta = pd.DataFrame([{"Fonte de dados": c.fonte,
                                **{f"{q} – situação": SITUACAO[s][1] for q, s in zip(rot, c.status)},
                                **{f"{q} – detalhe": t for q, t in zip(rot, c.textos)}} for c in r.coleta])
        try:
            with pd.ExcelWriter(dest, engine="openpyxl") as xw:
                coleta.to_excel(xw, sheet_name="Conferência da coleta", index=False)
                for s in r.secoes:
                    df = pd.DataFrame([{"Indicador": l.nome, **dict(zip(rot, l.valores)),
                                        "Variação": pg.variacao(l, r.quadrienios)[0], "O que mede": l.ajuda}
                                       for l in s.linhas])
                    df.to_excel(xw, sheet_name=s.titulo.split(maxsplit=1)[-1][:31], index=False)
                r.por_ano.rename(columns={k: t for k, t, _ in COLUNAS_ANO}).to_excel(
                    xw, sheet_name="Ano a ano", index=False)
        except PermissionError:
            messagebox.showerror("Arquivo aberto", "Feche a planilha no Excel e tente de novo.")
            return
        messagebox.showinfo("Exportado", f"Painel salvo em:\n{dest}")

    # ------------------------------------------------------------------ desenho
    def _pg_render(self, r: pg.Painel) -> None:
        # avisos
        for w in self.pg_avisos.winfo_children():
            w.destroy()
        # Avisos ficam dentro de "Detalhes > Coleta" para não poluir o topo.
        self.pg_avisos.grid_remove()

        self._pg_destaques(r)

        for w in self.pg_corpo.winfo_children():
            w.destroy()
        rot = [q.rotulo_longo for q in r.quadrienios]

        # Resumo de uma linha da coleta + detalhes recolhidos, uma tabela por vez.
        cont = {k: sum(st.count(k) for st in (c.status for c in r.coleta)) for k in SITUACAO}
        barra = ctk.CTkFrame(self.pg_corpo, corner_radius=10, fg_color=COR["superficie"])
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(barra, text="Coleta", font=_f(13, True), text_color=COR["texto"]
                     ).pack(side="left", padx=(16, 14), pady=10)
        for chave, rot_selo in (("ok", "coletadas"), ("alerta", "a conferir"), ("falta", "faltam")):
            if not cont[chave] and chave != "ok":
                continue
            selo = ctk.CTkFrame(barra, fg_color=COR["superficie2"], corner_radius=12)
            selo.pack(side="left", padx=(0, 8), pady=10)
            ctk.CTkLabel(selo, text="●", font=_f(11), text_color=COR[SITUACAO[chave][2]]
                         ).pack(side="left", padx=(10, 4))
            ctk.CTkLabel(selo, text=f"{cont[chave]} {rot_selo}", font=_f(12), text_color=COR["texto"]
                         ).pack(side="left", padx=(0, 10), pady=3)
        self.pg_detalhes = ctk.CTkFrame(self.pg_corpo, fg_color="transparent")
        self.pg_detalhes.grid_columnconfigure(0, weight=1)
        abas = {}

        def mostrar(nome: str) -> None:
            for k, f in abas.items():
                if k == nome:
                    f.grid(row=1, column=0, sticky="ew")
                else:
                    f.grid_remove()

        def alternar() -> None:
            if self.pg_detalhes.winfo_ismapped():
                self.pg_detalhes.grid_remove()
                botao.configure(text="Detalhes ▾")
            else:
                self.pg_detalhes.grid(row=1, column=0, sticky="ew")
                botao.configure(text="Ocultar ▴")

        botao = ui.botao(barra, "Detalhes ▾", alternar, "fantasma", width=110, height=30)
        botao.pack(side="right", padx=10, pady=8)

        def nova_aba(nome: str) -> ctk.CTkFrame:
            f = ctk.CTkFrame(self.pg_detalhes, fg_color="transparent")
            f.grid_columnconfigure(0, weight=1)
            abas[nome] = f
            return f

        def card_em(pai, titulo: str, ajuda: str) -> ctk.CTkFrame:
            antigo = self.pg_corpo
            self.pg_corpo = pai
            try:
                return self._pg_card(0, titulo, ajuda)
            finally:
                self.pg_corpo = antigo

        # Conferência da coleta
        card = card_em(nova_aba("Coleta"), "Conferência da coleta por quadriênio",
                       "✓ coletado · ! conferir · ✕ falta coletar. Passe o mouse sobre a fonte para ver o que ela é.")
        for aviso in r.avisos:
            ctk.CTkLabel(card, text="⚠  " + aviso, font=_f(12), text_color=COR["alerta"], anchor="w",
                         justify="left", wraplength=1000).pack(fill="x", padx=16, pady=(0, 4))
        tab = self._pg_grade(card, ["Fonte de dados", *rot], [3, 4, 4])
        for i, c in enumerate(r.coleta, start=1):
            fundo = COR["superficie"] if i % 2 else COR["superficie2"]
            nome = self._pg_cel(tab, i, 0, c.fonte, fundo, negrito=True)
            dica(nome, c.ajuda)
            for j, (s, t) in enumerate(zip(c.status, c.textos), start=1):
                simb, _rot, tom = SITUACAO[s]
                cel = ctk.CTkFrame(tab, fg_color=fundo, corner_radius=0)
                cel.grid(row=i, column=j, sticky="nsew")
                ctk.CTkLabel(cel, text=simb, width=22, height=22, corner_radius=11, fg_color=COR[tom],
                             text_color="#ffffff", font=_f(12, True)).pack(side="left", padx=(10, 6), pady=6, anchor="n")
                lbl = ctk.CTkLabel(cel, text=t, font=_f(12), text_color=COR["texto"], anchor="w", justify="left",
                                   wraplength=380)
                lbl.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=6)
                cel.bind("<Configure>", lambda e, l=lbl: l.configure(wraplength=max(160, e.width - 50)))

        # Corpo docente e discente
        for s in r.secoes:
            card = card_em(nova_aba(s.titulo.split(maxsplit=1)[-1]), s.titulo.split(maxsplit=1)[-1], "")
            tab = self._pg_grade(card, ["Indicador", *rot, "Variação"], [4, 2, 2, 2])
            for i, l in enumerate(s.linhas, start=1):
                fundo = COR["superficie"] if i % 2 else COR["superficie2"]
                nome = self._pg_cel(tab, i, 0, l.nome, fundo)
                dica(nome, l.ajuda + (" Total no período; a variação compara o ritmo por ano." if l.total else ""))
                for j, v in enumerate(l.valores, start=1):
                    self._pg_cel(tab, i, j, v, fundo, negrito=True, centro=True)
                txt, tom = pg.variacao(l, r.quadrienios)
                cel = self._pg_cel(tab, i, len(l.valores) + 1, txt, fundo, centro=True, cor=tom)
                if txt:
                    dica(cel, f"Comparação de {r.quadrienios[-1].rotulo} com {r.quadrienios[0].rotulo}"
                              + (", pela média anual (o quadriênio atual ainda não terminou)." if l.total else ".")
                              + (" Verde = melhorou; vermelho = piorou." if l.melhor else " Só informativo."))

        # Ano a ano
        card = card_em(nova_aba("Ano a ano"), "Ano a ano",
                             "Os mesmos dados distribuídos por ano, para ver em que ano cada quadriênio ganhou ou "
                             "perdeu ritmo. Artigos sem ano no arquivo não aparecem aqui.")
        tab = self._pg_grade(card, [t for _, t, _ in COLUNAS_ANO], [1, 2, 2, 2, 2, 2, 2], dicas=[d for *_, d in COLUNAS_ANO])
        atual = r.quadrienios[-1]
        for i, (_, row) in enumerate(r.por_ano.iterrows(), start=1):
            fundo = COR["superficie"] if row["quadriênio"] == r.quadrienios[0].rotulo else COR["superficie2"]
            for j, (k, *_x) in enumerate(COLUNAS_ANO):
                v = row[k]
                if k in ("ano", "quadriênio"):
                    txt = str(v)
                elif pd.isna(v):
                    txt = "ainda não chegou" if int(row["ano"]) > (atual.ate or atual.fim) else "—"
                else:
                    txt = str(int(v))
                self._pg_cel(tab, i, j, txt, fundo, negrito=(k == "ano"), centro=(j > 1),
                             cor="suave" if txt == "ainda não chegou" else None)

        seletor = ctk.CTkSegmentedButton(self.pg_detalhes, values=list(abas), command=mostrar)
        seletor.grid(row=0, column=0, sticky="w", pady=(0, 8))
        seletor.set(next(iter(abas)))
        mostrar(next(iter(abas)))

    def _pg_destaques(self, r: pg.Painel) -> None:
        for w in self.pg_destaques.winfo_children():
            w.destroy()
        linhas = {(s.chave, l.nome): l for s in r.secoes for l in s.linhas}
        qs = r.quadrienios
        cols = 4
        for c in range(cols):
            self.pg_destaques.grid_columnconfigure(c, weight=1, uniform="pgd")
        for i, (sec, nome, titulo) in enumerate(DESTAQUES):
            l = linhas.get((sec, nome))
            if l is None:
                continue
            txt, tom = pg.variacao(l, qs)
            card = ctk.CTkFrame(self.pg_destaques, corner_radius=10, fg_color=COR["superficie"])
            card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=5, pady=5)
            cab = ctk.CTkFrame(card, fg_color="transparent")
            cab.pack(fill="x", padx=16, pady=(12, 0))
            ctk.CTkLabel(cab, text=titulo, font=_f(12), text_color=COR["suave"], anchor="w").pack(side="left")
            if txt and txt.strip() not in ("=", "–", "—"):
                ctk.CTkLabel(cab, text=txt, font=_f(11, True), text_color=COR[tom], anchor="e").pack(side="right")
            vals = ctk.CTkFrame(card, fg_color="transparent")
            vals.pack(fill="x", padx=16, pady=(2, 12))
            for k, (q, v) in enumerate(zip(qs, l.valores)):
                bloco = ctk.CTkFrame(vals, fg_color="transparent")
                bloco.pack(side="left", padx=(0, 28))
                ctk.CTkLabel(bloco, text=v, font=_f(26 if k == 0 else 20, True), height=36,
                             text_color=COR["texto"] if k == 0 else COR["suave"], anchor="sw").pack(anchor="w")
                ctk.CTkLabel(bloco, text=q.rotulo + ("*" if q.ate else ""), font=_f(11),
                             text_color=COR["suave"], anchor="w").pack(anchor="w")
            parcial = any(q.ate for q in qs)
            for w in (card, vals, cab):
                dica(w, l.ajuda + ("\n\n* quadriênio em andamento (parcial)." if parcial else "")
                     + (f"\nVariação por ano: {txt}." if txt else ""))

    # ------------------------------------------------------------------ peças
    def _pg_card(self, linha: int, titulo: str, ajuda: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(self.pg_corpo, corner_radius=10, fg_color=COR["superficie"])
        card.grid(row=linha, column=0, sticky="ew", pady=(0, 14))
        t = ctk.CTkLabel(card, text=titulo + ("  ⓘ" if ajuda else ""), font=_f(15, True), text_color=COR["texto"],
                         anchor="w")
        t.pack(fill="x", padx=16, pady=(12, 8))
        if ajuda:
            dica(t, ajuda)
        return card

    def _pg_grade(self, card: ctk.CTkFrame, cabecalhos: list[str], pesos: list[int],
                  dicas: list[str] | None = None) -> ctk.CTkFrame:
        tab = ctk.CTkFrame(card, fg_color="transparent")
        tab.pack(fill="x", padx=12, pady=(0, 12))
        for j, peso in enumerate(pesos):
            tab.grid_columnconfigure(j, weight=peso, uniform="c" if len(pesos) > 4 else "")
        for j, h in enumerate(cabecalhos):
            lbl = ctk.CTkLabel(tab, text=h, font=_f(12, True), text_color=COR["suave"], fg_color=COR["superficie2"],
                               corner_radius=0, anchor="w" if j == 0 else "center", height=32, padx=10)
            lbl.grid(row=0, column=j, sticky="nsew")
            if dicas:
                dica(lbl, dicas[j])
        return tab

    def _pg_cel(self, tab, i: int, j: int, texto: str, fundo, negrito: bool = False, centro: bool = False,
                cor: str | None = None) -> ctk.CTkLabel:
        lbl = ctk.CTkLabel(tab, text=texto, font=_f(13, negrito), fg_color=fundo, corner_radius=0,
                           text_color=COR[cor] if cor else COR["texto"], anchor="center" if centro else "w",
                           height=30, padx=10)
        lbl.grid(row=i, column=j, sticky="nsew")
        return lbl
