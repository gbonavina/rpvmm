"""Elementos visuais compartilhados: paleta, estilo das tabelas, dicas (tooltips) e glossário."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

# ==============================================================================
# Paleta (claro, escuro)
# ==============================================================================

COR = {
    "fundo": ("#f6f7f9", "#14161b"),
    "lateral": ("#eceef2", "#101216"),
    "superficie": ("#ffffff", "#1b1e25"),
    "superficie2": ("#e6e9ef", "#242833"),
    "borda": ("#dde1e8", "#2a2f3a"),
    "texto": ("#1f2430", "#e6e9ef"),
    "suave": ("#6b7385", "#8d96a6"),
    "destaque": ("#2563eb", "#6ea2ff"),
    "destaque_hover": ("#1d4ed8", "#3b82f6"),
    "sucesso": ("#15803d", "#4ade80"),
    "alerta": ("#b45309", "#fbbf24"),
    "perigo": ("#b91c1c", "#f87171"),
    "info": ("#6b7385", "#8d96a6"),
}
# Um só azul de destaque; verde/vermelho ficam para significado (bom/ruim), não para botões.
BOTAO = {
    "primario": ("#2563eb", "#1d4ed8"),
    "sucesso": ("#2563eb", "#1d4ed8"),
    "secundario": (("#e6e9ef", "#2a2f3a"), ("#d9dde5", "#343a47")),
    "info": (("#e6e9ef", "#2a2f3a"), ("#d9dde5", "#343a47")),
    "fantasma": ("transparent", ("#e6e9ef", "#242833")),
}
FONTE = "Segoe UI"


def modo_escuro() -> bool:
    return ctk.get_appearance_mode().lower() == "dark"


def cor(nome: str) -> str:
    claro, escuro = COR[nome]
    return escuro if modo_escuro() else claro


def botao(parent, texto: str, comando, tipo: str = "primario", **kw) -> ctk.CTkButton:
    """Botão padrão. 'primario' (azul cheio) deve ser um só por tela; o resto é 'secundario' ou 'fantasma'."""
    fg, hover = BOTAO[tipo]
    cor_txt = "#ffffff" if tipo in ("primario", "sucesso") else (COR["texto"] if tipo != "fantasma" else COR["destaque"])
    return ctk.CTkButton(parent, text=texto, command=comando, fg_color=fg, hover_color=hover,
                         text_color=kw.pop("text_color", cor_txt),
                         corner_radius=6, height=kw.pop("height", 32),
                         font=kw.pop("font", ctk.CTkFont(family=FONTE, size=13, weight="bold")), **kw)


def num(valor, casas: int = 2) -> str:
    """Número no formato brasileiro (vírgula decimal). Só apresentação."""
    try:
        return f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return str(valor)


# ==============================================================================
# Tabelas (ttk.Treeview)
# ==============================================================================

def estilo_tabelas(root: tk.Misc) -> None:
    escuro = modo_escuro()
    fundo = "#1a1d24" if escuro else "#ffffff"
    texto = "#e7eaf0" if escuro else "#1f2430"
    cab = "#262b36" if escuro else "#eef0f4"
    cab_txt = "#f3f4f6" if escuro else "#1f2430"
    sel = "#2563eb"
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Capes.Treeview", background=fundo, foreground=texto, fieldbackground=fundo,
                    rowheight=30, borderwidth=0, font=(FONTE, 10))
    style.configure("Capes.Treeview.Heading", background=cab, foreground=cab_txt, relief="flat",
                    font=(FONTE, 10, "bold"), padding=(8, 8))
    style.map("Capes.Treeview", background=[("selected", sel)], foreground=[("selected", "#ffffff")])
    style.map("Capes.Treeview.Heading", background=[("active", "#323846" if escuro else "#e2e5ec")])
    style.configure("Vertical.TScrollbar", background=cab, troughcolor=fundo, borderwidth=0, arrowcolor=texto)
    style.configure("Horizontal.TScrollbar", background=cab, troughcolor=fundo, borderwidth=0, arrowcolor=texto)


def tags_tabela(tree: ttk.Treeview) -> None:
    escuro = modo_escuro()
    tree.tag_configure("par", background="#1a1d24" if escuro else "#ffffff")
    tree.tag_configure("impar", background="#20242c" if escuro else "#f6f7fa")
    tree.tag_configure("risco_alto", background="#3b1d22" if escuro else "#fde8e8")
    tree.tag_configure("risco_medio", background="#3a2f17" if escuro else "#fef6e0")
    tree.tag_configure("bom", background="#16301f" if escuro else "#e7f6ec")


# ==============================================================================
# Dicas (tooltips)
# ==============================================================================

class _Balao:
    def __init__(self, master: tk.Misc) -> None:
        self.master = master
        self.win: tk.Toplevel | None = None

    def mostrar(self, texto: str, x: int, y: int) -> None:
        self.esconder()
        if not texto:
            return
        w = tk.Toplevel(self.master)
        w.wm_overrideredirect(True)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        escuro = modo_escuro()
        quadro = tk.Frame(w, background="#2563eb", padx=1, pady=1)
        quadro.pack()
        tk.Label(quadro, text=texto, justify="left", wraplength=380, padx=10, pady=7,
                 background="#0f1117" if escuro else "#ffffff",
                 foreground="#e7eaf0" if escuro else "#1f2430", font=(FONTE, 10)).pack()
        w.update_idletasks()
        larg, alt = w.winfo_reqwidth(), w.winfo_reqheight()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        x = min(x + 14, sw - larg - 8)
        y = y + 18 if y + 18 + alt < sh else y - alt - 10
        w.wm_geometry(f"+{x}+{y}")
        self.win = w

    def esconder(self) -> None:
        if self.win is not None:
            self.win.destroy()
            self.win = None


class Dica:
    """Mostra um texto explicativo ao parar o mouse sobre um widget."""

    def __init__(self, widget: tk.Misc, texto: str, atraso_ms: int = 450) -> None:
        self.widget, self.texto, self.atraso = widget, texto, atraso_ms
        self.balao = _Balao(widget)
        self._job = None
        for w in _alvos(widget):
            w.bind("<Enter>", self._entrar, add="+")
            w.bind("<Leave>", self._sair, add="+")
            w.bind("<ButtonPress>", self._sair, add="+")

    def _entrar(self, _e=None) -> None:
        self._cancelar()
        self._job = self.widget.after(self.atraso, self._mostrar)

    def _mostrar(self) -> None:
        x, y = self.widget.winfo_pointerx(), self.widget.winfo_pointery()
        self.balao.mostrar(self.texto, x, y)

    def _sair(self, _e=None) -> None:
        self._cancelar()
        self.balao.esconder()

    def _cancelar(self) -> None:
        if self._job:
            self.widget.after_cancel(self._job)
            self._job = None


def _alvos(widget: tk.Misc) -> list[tk.Misc]:
    """Widgets do CustomTkinter são compostos; liga a dica também aos filhos internos."""
    alvos = [widget]
    for attr in ("_canvas", "_text_label", "_entry", "_image_label", "_label"):
        filho = getattr(widget, attr, None)
        if filho is not None:
            alvos.append(filho)
    return alvos


def dica(widget: tk.Misc, texto: str) -> tk.Misc:
    Dica(widget, texto)
    return widget


class DicaCabecalho:
    """Dica sobre o cabeçalho de cada coluna de um Treeview (descrição vinda de COLUNAS)."""

    def __init__(self, tree: ttk.Treeview) -> None:
        self.tree = tree
        self.balao = _Balao(tree)
        self._col: str | None = None
        self._job = None
        tree.bind("<Motion>", self._mover, add="+")
        tree.bind("<Leave>", self._sair, add="+")
        tree.bind("<ButtonPress>", self._sair, add="+")

    def _mover(self, e) -> None:
        col = None
        if self.tree.identify_region(e.x, e.y) == "heading":
            ident = self.tree.identify_column(e.x)
            cols = list(self.tree["columns"])
            try:
                col = cols[int(ident.lstrip("#")) - 1]
            except (ValueError, IndexError):
                col = None
        if col == self._col:
            return
        self._sair()
        self._col = col
        if col and descricao(col):
            self._job = self.tree.after(350, lambda c=col: self.balao.mostrar(
                f"{rotulo(c)}\n\n{descricao(c)}", self.tree.winfo_pointerx(), self.tree.winfo_pointery()))

    def _sair(self, _e=None) -> None:
        if self._job:
            self.tree.after_cancel(self._job)
            self._job = None
        self._col = None
        self.balao.esconder()


# ==============================================================================
# Nomes amigáveis e significado das colunas
# ==============================================================================

COLUNAS: dict[str, tuple[str, str]] = {
    # identificação
    "docente": ("Docente", "Nome do docente, como está no cadastro do corpo docente."),
    "instituicao": ("Instituição", "Instituição do vínculo principal do docente (ITA, UNIFESP ou outra)."),
    "categoria": ("Categoria", "Categoria no programa: permanente, colaborador ou 'verificar' (ainda não confirmado). Só permanentes entram nos indicadores da CAPES."),
    "anos_permanente": ("Anos como permanente", "Quantos anos do período o docente foi (ou será) permanente. Cada ano abre uma vaga na lista do item 2.4.1."),
    "dedicacao": ("Dedicação", "Regime de dedicação ao programa (ex.: DE, 40h, 15h semanais). Preenchido à mão no cadastro."),
    # produção
    "artigos_lattes": ("Artigos no período (Lattes)", "Artigos em periódicos do docente no período, segundo a coleta do Lattes."),
    "fwci_medio": ("FWCI médio", "Média do FWCI (impacto de citações normalizado pela área; 1,0 = média mundial) dos artigos do docente no período."),
    "artigos_com_discente": ("Artigos com aluno/egresso", "Artigos do período em que há aluno ou egresso do PPG-PO como coautor. São os que contam no item 2.4.1."),
    "com_discente_F1_F2": ("Com aluno em F1–F2", "Artigos com aluno/egresso nas duas melhores faixas de FWCI (F1 e F2)."),
    "com_discente_sem_FWCI": ("Com aluno, sem FWCI", "Artigos com aluno/egresso que ainda não têm FWCI. Eles não entram na lista do 2.4.1 até a coleta do SciVal preencher o valor."),
    "vagas_2_4_1": ("Vagas no 2.4.1", "Vagas do docente na lista do item 2.4.1: uma por ano como permanente."),
    "vagas_preenchidas": ("Vagas preenchidas", "Quantas vagas do docente foram ocupadas por artigos com aluno/egresso. Cada artigo conta para um único docente, mesmo com vários coautores do programa."),
    "melhor_F": ("Melhor faixa FWCI", "Melhor faixa de FWCI entre os artigos com aluno/egresso. F1 é a melhor (FWCI ≥ 1,0) e F8 a pior."),
    "h_index": ("Índice h", "Índice h do docente no Scopus, de preferência sem autocitações (como a CAPES usa no SciVal)."),
    "h_acima_limiar": ("h acima do limiar?", "Se o índice h é maior ou igual ao limiar informado (percentil 80 do h2 da área), usado no item 2.4.3."),
    "fonte_h": ("Origem do índice h", "De onde veio o índice h: SciVal sem autocitação (o critério da CAPES) ou Scopus com autocitação (aproximação)."),
    # orientações (Lattes)
    "mestrado_concl": ("Mestrados concluídos", "Orientações de mestrado no PPG-PO concluídas no período, segundo o Lattes."),
    "doutorado_concl": ("Doutorados concluídos", "Orientações de doutorado no PPG-PO concluídas no período, segundo o Lattes."),
    "mestrado_andam": ("Mestrados em andamento", "Orientações de mestrado no PPG-PO em andamento, segundo o Lattes."),
    "doutorado_andam": ("Doutorados em andamento", "Orientações de doutorado no PPG-PO em andamento, segundo o Lattes."),
    # formação
    "ano_doutorado": ("Ano de término do doutorado", "Ano em que o docente concluiu o doutorado (Lattes)."),
    "anos_de_doutorado": ("Anos desde o doutorado", "Anos entre o término do doutorado e o fim do período avaliado."),
    "inicio_carreira": ("Início de carreira?", "'sim' quando o doutorado terminou há menos de 10 anos. A ficha valoriza a presença de docentes em início de carreira (item 1.1)."),
    "instituicao_doutorado": ("Instituição do doutorado", "Onde o docente fez o doutorado. Mostra a diversidade de formação do corpo docente (item 1.1)."),
    "doutorado_exterior": ("Doutorado no exterior?", "'sim' quando o doutorado foi feito fora do Brasil."),
    "pos_doutorado": ("Pós-doutorado", "Estágios de pós-doutorado registrados no Lattes (período e instituição)."),
    "bolsa_pq": ("Bolsa PQ (nível)", "Nível da bolsa de produtividade em pesquisa do CNPq (SR, 1A–1D, 2, C), se houver."),
    "corpo_editorial": ("Corpos editoriais", "Quantos periódicos o docente integra como membro de corpo editorial. Evidência para internacionalização (2.4.4)."),
    "premios_periodo": ("Prêmios no período", "Prêmios e títulos recebidos no período, segundo o Lattes."),
    "lattes_atualizado": ("Lattes atualizado em", "Data da última atualização do currículo Lattes salvo."),
    # lista 2.4.1
    "doi": ("DOI", "Identificador do artigo. Dê um duplo-clique na linha para abrir."),
    "artigo": ("Artigo", "Título do artigo."),
    "ano": ("Ano", "Ano de publicação."),
    "faixa_F": ("Faixa FWCI (F)", "Faixa do artigo pelo FWCI: F1 (≥ 1,0) é a melhor, F8 a pior. Base do indicador IBAD."),
    "faixa_P": ("Faixa do periódico (P)", "Faixa do periódico pelo percentil CiteScore/JIF: P1 (≥ 95) é a melhor, P8 a pior. Base do indicador IBPD."),
    "na_amostra_60": ("Entra nos 60%?", "Se o artigo está entre os 60% melhores da lista, que são os únicos que a CAPES usa no cálculo."),
    # orientação (cadastro de alunos)
    "ativos_mestrado": ("Mestrandos ativos", "Alunos regulares de mestrado ativos orientados pelo docente (cadastro de alunos)."),
    "ativos_doutorado": ("Doutorandos ativos", "Alunos regulares de doutorado ativos orientados pelo docente (cadastro de alunos)."),
    "coorientacoes_ativas": ("Coorientações ativas", "Alunos ativos em que o docente é coorientador."),
    "ativos_total": ("Orientandos ativos", "Total de alunos ativos que o docente orienta."),
    "com_prazo_vencido": ("Com prazo vencido", "Orientandos ativos cujo prazo de defesa já passou."),
    "prazo_em_6_meses": ("Prazo nos próximos 6 meses", "Orientandos ativos que precisam defender nos próximos 6 meses."),
    "titulados_periodo": ("Titulados no período", "Orientandos que defenderam no período avaliado."),
    "meses_medio_mestrado": ("Meses até defender (mestrado)", "Tempo médio, em meses, entre a admissão e a defesa dos mestres titulados no período. Referência: 24 meses."),
    "meses_medio_doutorado": ("Meses até defender (doutorado)", "Tempo médio, em meses, entre a admissão e a defesa dos doutores titulados no período. Referência: 48 meses."),
    "sanduiches": ("Sanduíches", "Orientandos que fizeram doutorado ou mestrado sanduíche no exterior (estágio de pesquisa fora do país)."),
    "carga": ("Situação da carga", "'alta' quando o docente tem bem mais orientandos que a média; 'sem orientandos' quando não orienta ninguém ativo."),
    "aluno": ("Aluno", "Nome do aluno."),
    "nivel": ("Nível", "M = mestrado, D = doutorado."),
    "orientador": ("Orientador", "Orientador principal, como está no cadastro de alunos."),
    "inicio": ("Início", "Data de admissão regular no programa."),
    "prazo": ("Prazo de defesa", "Data-limite de defesa (já considerando extensões registradas)."),
    # linhas
    "linha": ("Linha de pesquisa", "Linha de pesquisa do programa."),
    "permanentes": ("Permanentes na linha", "Docentes permanentes que atuam na linha (um docente pode estar em mais de uma)."),
    "exclusivos_da_linha": ("Só nesta linha", "Permanentes que atuam apenas nesta linha. Se poucos, a linha depende de docentes compartilhados."),
    "alunos_ativos_estimados": ("Alunos ativos (estim.)", "Alunos ativos da linha. Quando o cadastro de alunos não informa a linha, o aluno é dividido entre as linhas do orientador."),
    "alunos_por_docente": ("Alunos por docente", "Alunos ativos divididos pelos permanentes da linha. Valores altos indicam necessidade de mais docentes."),
    "h_mediano": ("h mediano", "Índice h mediano dos permanentes da linha."),
    "docentes": ("Docentes", "Permanentes que atuam na linha."),
    # colaboração
    "docente_a": ("Docente A", "Primeiro docente do par."),
    "docente_b": ("Docente B", "Segundo docente do par."),
    "artigos_juntos": ("Artigos juntos", "Artigos do período em que os dois docentes são coautores."),
    "linhas_diferentes": ("Entre linhas?", "'sim' quando os dois docentes são de linhas de pesquisa diferentes."),
    "artigos_periodo": ("Artigos no período", "Artigos do docente no período."),
    "artigos_com_outro_docente": ("Com outro docente", "Artigos com pelo menos outro docente do programa como coautor."),
    "pct_em_coautoria_interna": ("% em coautoria interna", "Percentual dos artigos do docente escritos com outro docente do programa."),
    "parceiros_internos": ("Parceiros no programa", "Com quantos docentes do programa o docente publicou no período."),
    "nomes_parceiros": ("Quem são os parceiros", "Docentes do programa com quem publicou."),
    "coorientadores_no_exterior": ("Coorientadores no exterior", "Pesquisadores do exterior que coorientaram alunos do docente (cadastro de alunos)."),
    "sanduiches_paises": ("Países dos sanduíches", "Países onde os orientandos fizeram sanduíche."),
    # risco
    "idade_estimada": ("Idade estimada", "Estimativa: ano atual − ano de conclusão da graduação + 23. Serve só como alerta; confira com o docente."),
    "risco_saida": ("Risco de saída", "Estimativa de risco de o docente deixar o programa nos próximos anos: alto, médio ou baixo."),
    "motivos": ("Motivos", "O que levou ao nível de risco: tempo de doutorado, idade estimada (aposentadoria compulsória aos 75), vínculo em outra instituição, categoria ou ausência de orientandos."),
    # recursos
    "projetos_periodo": ("Projetos de pesquisa", "Projetos de pesquisa do Lattes ativos em algum momento do período."),
    "projetos_coordenados": ("Projetos que coordena", "Desses projetos, quantos o docente coordena."),
    "projetos_financiados": ("Projetos financiados", "Projetos com financiador registrado (FAPESP, CNPq, CAPES, empresas etc.)."),
    "financiadores": ("Financiadores", "Agências e empresas que financiaram os projetos."),
    "projetos_com_empresa": ("Projetos com empresa", "Projetos financiados por empresas (identificação aproximada pelo nome do financiador)."),
    "patentes_periodo": ("Patentes", "Patentes depositadas ou concedidas no período (Lattes)."),
    "software_registrado_periodo": ("Software registrado", "Programas de computador com registro no INPI no período."),
    "software_sem_registro_periodo": ("Software sem registro", "Softwares desenvolvidos no período sem registro formal."),
    "producao_tecnica_periodo": ("Produção técnica", "Itens de produção técnica no período: software, produtos, processos, trabalhos técnicos, assessorias e outros."),
}

GLOSSARIO: list[tuple[str, str]] = [
    ("Permanente", "Docente que atua de forma contínua no programa. Só os permanentes entram nos indicadores do quesito 2.4."),
    ("Item 2.4.1 (Publicações)", "Lista com uma vaga por ano de cada permanente, preenchida com os melhores artigos em coautoria com alunos ou egressos. A CAPES usa só os 60% melhores da lista."),
    ("NP", "Número total de vagas da lista do 2.4.1 (soma dos anos como permanente de todos os docentes)."),
    ("Vaga nula", "Vaga da lista sem artigo com aluno/egresso. Conta como zero e puxa o indicador para baixo."),
    ("FWCI e faixas F1–F8", "FWCI é o número de citações do artigo dividido pela média mundial da área (1,0 = média). F1 (FWCI ≥ 1,0) é a melhor faixa, F8 a pior."),
    ("Faixas P1–P8", "Faixa do periódico pelo percentil CiteScore ou JIF. P1 (≥ 95) é a melhor, P8 a pior."),
    ("IBAD", "Indicador do 2.4.1 baseado no FWCI dos artigos (faixas F). Vai de 0 a 1."),
    ("IBPD", "Indicador do 2.4.1 baseado na qualidade dos periódicos (faixas P). Vai de 0 a 1."),
    ("IND 2.4.1", "Média de IBAD e IBPD. É o valor do item 2.4.1."),
    ("Índice h", "Um docente tem índice h = N quando tem N artigos com pelo menos N citações cada. A CAPES usa o valor do SciVal sem autocitações."),
    ("h2 (item 2.4.2)", "Maior número N tal que o programa tem N permanentes com índice h ≥ N. É calculado para cada ano e depois feita a média."),
    ("Item 2.4.3", "Percentual de permanentes com índice h acima do percentil 80 do h2 dos programas da área (o 'limiar h'). Docentes com menos de 3 anos de doutorado abaixo do limiar não contam."),
    ("Limiar h", "Percentil 80 do h2 da área, que a CAPES só divulga na avaliação. O valor 15 é provisório; ajuste quando tiver uma referência."),
    ("Item 2.4.4", "Internacionalização do corpo docente. É qualitativo: corpos editoriais, prêmios, palestras, projetos e orientações no exterior."),
    ("Item 1.1", "Adequação do corpo docente: dedicação, docentes em início de carreira, diversidade de formação e política de capacitação."),
    ("Sanduíche", "Período em que o aluno faz parte do mestrado ou doutorado em uma instituição no exterior."),
    ("Egresso", "Ex-aluno do programa que já defendeu."),
    ("Risco de saída", "Estimativa feita pelo app a partir do tempo de doutorado, da idade estimada, do vínculo e da carga de orientação. Não é dado oficial."),
]


def rotulo(col: str) -> str:
    return COLUNAS.get(col, (col.replace("_", " ").capitalize(), ""))[0]


def descricao(col: str) -> str:
    return COLUNAS.get(col, ("", ""))[1]


# ==============================================================================
# Texto formatado
# ==============================================================================

def escrever(box: ctk.CTkTextbox, linhas: list[str]) -> None:
    """Escreve em um CTkTextbox com marcações simples:
    '# ' título de seção, '! ' alerta, '+ ' item positivo, '- ' item de lista; demais linhas normais.
    """
    t = box._textbox  # noqa: SLF001
    t.configure(state="normal")
    t.delete("1.0", "end")
    t.tag_configure("titulo", font=(FONTE, 13, "bold"), foreground=cor("destaque"), spacing1=10, spacing3=4)
    t.tag_configure("normal", font=(FONTE, 11), foreground=cor("texto"), lmargin1=12, lmargin2=12, spacing1=2)
    t.tag_configure("lista", font=(FONTE, 11), foreground=cor("texto"), lmargin1=12, lmargin2=26, spacing1=2)
    t.tag_configure("alerta", font=(FONTE, 11), foreground=cor("alerta"), lmargin1=12, lmargin2=26, spacing1=2)
    t.tag_configure("bom", font=(FONTE, 11), foreground=cor("sucesso"), lmargin1=12, lmargin2=26, spacing1=2)
    t.tag_configure("nota", font=(FONTE, 10, "italic"), foreground=cor("suave"), lmargin1=12, lmargin2=12, spacing1=6)
    for linha in linhas:
        if linha.startswith("# "):
            t.insert("end", linha[2:] + "\n", "titulo")
        elif linha.startswith("! "):
            t.insert("end", "⚠  " + linha[2:] + "\n", "alerta")
        elif linha.startswith("+ "):
            t.insert("end", "✓  " + linha[2:] + "\n", "bom")
        elif linha.startswith("- "):
            t.insert("end", "•  " + linha[2:] + "\n", "lista")
        elif linha.startswith("~ "):
            t.insert("end", linha[2:] + "\n", "nota")
        else:
            t.insert("end", linha + "\n", "normal")
    t.configure(state="disabled")
