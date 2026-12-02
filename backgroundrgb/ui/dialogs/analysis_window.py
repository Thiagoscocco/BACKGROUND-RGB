import csv
import io
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image, ImageTk

from backgroundrgb.analysis.charts import composition_chart, parcel_pages, temporal_chart
from backgroundrgb.analysis.database_views import spatial_groups, temporal_series, temporal_table
from backgroundrgb.analysis.loader import load_parcels
from backgroundrgb.analysis.report import save_analysis_tables
from backgroundrgb.analysis.statistics import summarize_parcels
from backgroundrgb.config import APP_NAME
from backgroundrgb.storage import results_db
from backgroundrgb.ui.theme import THEME_PALETTES
from backgroundrgb.ui.window_utils import center_on_screen

SIDEBAR_WIDTH = 360
PREVIEW_MARGIN = 12
PREVIEW_MAX_ZOOM = 1.4
HINT_WRAP = 300
HINT_COLORS = {"light": "#5f6673", "dark": "#9aa3b2"}
LISTBOX_COLORS = {
    "light": {"background": "#ffffff", "foreground": "#1c1c1c"},
    "dark": {"background": "#2b2f38", "foreground": "#e6e6e6"},
}
EMPTY_STEPS = {
    "drive": "1. Escolha o experimento\n2. Defina o tipo de análise\n3. Selecione as leituras\n"
             "4. Clique em Gerar gráficos",
    "folder": "1. Selecione a pasta com os arquivos CSV/XLSX\n2. Marque os gráficos desejados\n"
              "3. Clique em Gerar gráficos",
}


def _br_date(iso):
    if not iso:
        return "sem data"
    year, month, day = iso[:10].split("-")
    return f"{day}/{month}/{year}"


class AnalysisWindow(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title(f"{APP_NAME} • Análise de dados")
        self.minsize(960, 600)
        center_on_screen(self, 1280, 860)
        self.transient(parent)
        self.controls = getattr(parent, "controls", None)
        current_palette = getattr(parent, "_current_palette", None)
        self._palette = current_palette() if callable(current_palette) else THEME_PALETTES["light"]
        self._section_wrappers = []
        self._scroll_canvases = set()

        # modo pasta de CSV/XLSX
        self.folder = None
        self.parcels = None
        self.summary = None
        self.figures = {}
        # modo banco de dados
        self.db_result = None
        self._experiments = []
        self._leituras = []
        self._talhoes = []

        self.source_var = tk.StringVar(value="drive")
        self.status_var = tk.StringVar(value="")
        self._build_header()

        body = ttk.Frame(self, padding=(12, 10, 12, 12))
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)
        self.preview_tabs = ttk.Notebook(body)
        self.preview_tabs.pack(side="left", fill="both", expand=True)

        self.bind("<MouseWheel>", self._on_mousewheel)
        self.apply_theme(self._palette)
        self._on_source_change()
        self.after(100, self._initial_sync)

    # ------------------------------------------------------------------
    # Montagem da interface
    # ------------------------------------------------------------------
    def _build_header(self):
        self.header_wrapper = tk.Frame(self, highlightthickness=1)
        self.header_wrapper.pack(fill="x", padx=12, pady=(12, 0))
        header = ttk.Frame(self.header_wrapper, padding=(12, 8))
        header.pack(fill="x")
        source = ttk.Frame(header)
        source.pack(side="right")
        ttk.Label(source, text="Fonte dos dados", style="ImageHeaderStatus.TLabel").pack(side="left", padx=(0, 8))
        for text, value in (("Banco de dados do Drive", "drive"), ("Pasta de CSV/XLSX", "folder")):
            ttk.Radiobutton(source, text=text, value=value, variable=self.source_var,
                            command=self._on_source_change, style="Toggle.TButton").pack(side="left", padx=(4, 0))
        titles = ttk.Frame(header)
        titles.pack(side="left", fill="x", expand=True)
        ttk.Label(titles, text="Análise de dados", style="ImageHeaderName.TLabel").pack(anchor="w")
        ttk.Label(titles, textvariable=self.status_var, style="ImageHeaderStatus.TLabel").pack(anchor="w")

    def _build_sidebar(self, body):
        sidebar = ttk.Frame(body)
        sidebar.pack(side="right", fill="y", padx=(12, 0))

        actions = ttk.Frame(sidebar, padding=(0, 10, 0, 0))
        actions.pack(side="bottom", fill="x")
        ttk.Button(actions, text="Gerar gráficos", command=self._generate,
                   style="Bold.TButton").pack(fill="x")
        secondary = ttk.Frame(actions)
        secondary.pack(fill="x", pady=(6, 0))
        self.save_button = ttk.Button(secondary, text="Salvar análise", command=self._save, state="disabled")
        self.save_button.pack(side="left", fill="x", expand=True)
        self.export_button = ttk.Button(secondary, text="Exportar CSV", command=self._export_csv)

        self.sidebar_canvas = tk.Canvas(sidebar, width=SIDEBAR_WIDTH, highlightthickness=0)
        self.sidebar_scrollbar = ttk.Scrollbar(sidebar, orient="vertical", command=self.sidebar_canvas.yview)
        self.sidebar_canvas.configure(yscrollcommand=self.sidebar_scrollbar.set)
        self.sidebar_canvas.pack(side="left", fill="both", expand=True)
        self.sidebar_inner = ttk.Frame(self.sidebar_canvas, padding=(0, 0, 8, 0))
        inner_window = self.sidebar_canvas.create_window((0, 0), window=self.sidebar_inner, anchor="nw")

        def _on_canvas_resize(event):
            self.sidebar_canvas.itemconfigure(inner_window, width=event.width)
            self._update_sidebar_scroll()

        self.sidebar_inner.bind("<Configure>", self._update_sidebar_scroll)
        self.sidebar_canvas.bind("<Configure>", _on_canvas_resize)
        self._scroll_canvases.add(self.sidebar_canvas)

        self._build_drive_panel()
        self._build_folder_panel()

    def _update_sidebar_scroll(self, _event=None):
        # a barra de rolagem só aparece quando as seções não cabem na altura da janela
        canvas = self.sidebar_canvas
        canvas.configure(scrollregion=canvas.bbox("all"))
        needed = self.sidebar_inner.winfo_reqheight() > canvas.winfo_height() > 1
        if needed and not self.sidebar_scrollbar.winfo_manager():
            self.sidebar_scrollbar.pack(side="right", fill="y", before=canvas)
        elif not needed and self.sidebar_scrollbar.winfo_manager():
            self.sidebar_scrollbar.pack_forget()
            canvas.yview_moveto(0)

    def _section(self, parent, title):
        wrapper = tk.Frame(parent, highlightthickness=1)
        wrapper.pack(fill="x", pady=(0, 10))
        self._section_wrappers.append(wrapper)
        frame = ttk.LabelFrame(wrapper, text=title, padding=12, style="ToolSection.TLabelframe")
        frame.pack(fill="x", padx=2, pady=6)
        return frame

    @staticmethod
    def _hint(parent, **kwargs):
        return ttk.Label(parent, style="AnalysisHint.TLabel", wraplength=HINT_WRAP, justify="left", **kwargs)

    @staticmethod
    def _caption(parent, text, first=False):
        ttk.Label(parent, text=text, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0 if first else 10, 2))

    def _build_drive_panel(self):
        panel = ttk.Frame(self.sidebar_inner)
        self.drive_panel = panel

        experiment = self._section(panel, "1 · Experimento")
        self.experiment_var = tk.StringVar()
        self.experiment_combo = ttk.Combobox(experiment, textvariable=self.experiment_var, state="readonly",
                                             postcommand=self._reload_experiments)
        self.experiment_combo.pack(fill="x")
        self.experiment_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_experiment_change())
        buttons = ttk.Frame(experiment)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Atualizar do Drive", command=self._sync_button).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(buttons, text="Gerenciar dados", command=self._open_manager).pack(
            side="left", fill="x", expand=True, padx=(6, 0)
        )
        self.db_status_var = tk.StringVar(value="")
        self._hint(experiment, textvariable=self.db_status_var).pack(anchor="w", pady=(8, 0))

        analysis = self._section(panel, "2 · Tipo de análise")
        self._caption(analysis, "Visualização", first=True)
        self.view_var = tk.StringVar(value="temporal")
        ttk.Radiobutton(analysis, text="Variação temporal (várias leituras)", value="temporal",
                        variable=self.view_var, command=self._sync_view_widgets).pack(anchor="w", pady=1)
        ttk.Radiobutton(analysis, text="Leitura única (comparação no mesmo dia)", value="spatial",
                        variable=self.view_var, command=self._sync_view_widgets).pack(anchor="w", pady=1)
        self._caption(analysis, "Comparar")
        self.by_var = tk.StringVar(value="talhoes")
        ttk.Radiobutton(analysis, text="Entre talhões", value="talhoes",
                        variable=self.by_var, command=self._sync_view_widgets).pack(anchor="w", pady=1)
        ttk.Radiobutton(analysis, text="Parcelas de um talhão", value="parcelas",
                        variable=self.by_var, command=self._sync_view_widgets).pack(anchor="w", pady=1)
        self.talhao_var = tk.StringVar()
        self.talhao_combo = ttk.Combobox(analysis, textvariable=self.talhao_var, state="disabled")
        self.talhao_combo.pack(fill="x", padx=(28, 0), pady=(4, 0))

        # leituras: várias (temporal) ou uma (leitura única)
        self.leituras_section = self._section(panel, "3 · Leituras")
        self.temporal_frame = ttk.Frame(self.leituras_section)
        self.leituras_list = tk.Listbox(self.temporal_frame, selectmode="extended", height=6,
                                        exportselection=False, relief="flat", highlightthickness=1)
        self.leituras_list.pack(fill="x")
        leituras_buttons = ttk.Frame(self.temporal_frame)
        leituras_buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(leituras_buttons, text="Todas",
                   command=lambda: self.leituras_list.selection_set(0, "end")).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(leituras_buttons, text="Nenhuma",
                   command=lambda: self.leituras_list.selection_clear(0, "end")).pack(
            side="left", fill="x", expand=True, padx=(6, 0)
        )
        self._hint(self.temporal_frame, text="Ctrl ou Shift + clique para escolher várias.").pack(
            anchor="w", pady=(6, 0)
        )

        self.spatial_frame = ttk.Frame(self.leituras_section)
        self.leitura_var = tk.StringVar()
        self.leitura_combo = ttk.Combobox(self.spatial_frame, textvariable=self.leitura_var, state="readonly")
        self.leitura_combo.pack(fill="x")
        self._caption(self.spatial_frame, "Gráficos")
        self.db_composition_var = tk.BooleanVar(value=True)
        self.db_pages_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.spatial_frame, text="Composição média",
                        variable=self.db_composition_var).pack(anchor="w", pady=1)
        ttk.Checkbutton(self.spatial_frame, text="Painéis A4",
                        variable=self.db_pages_var).pack(anchor="w", pady=1)
        self._sync_view_widgets()

    def _build_folder_panel(self):
        panel = ttk.Frame(self.sidebar_inner)
        self.folder_panel = panel

        folder = self._section(panel, "1 · Pasta de dados")
        ttk.Button(folder, text="Selecionar pasta de dados", command=self._select_folder).pack(fill="x")
        self.folder_var = tk.StringVar(value="Nenhuma pasta selecionada")
        ttk.Label(folder, textvariable=self.folder_var, wraplength=HINT_WRAP, justify="left").pack(
            anchor="w", pady=(8, 0)
        )
        self._hint(folder, text="Um arquivo CSV ou XLSX por talhão, todos do mesmo dia.").pack(
            anchor="w", pady=(6, 0)
        )

        charts = self._section(panel, "2 · Gráficos")
        self.composition_var = tk.BooleanVar(value=True)
        self.parcels_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(charts, text="Composição média por talhão",
                        variable=self.composition_var).pack(anchor="w", pady=1)
        ttk.Checkbutton(charts, text="Painéis A4 por talhão", variable=self.parcels_var).pack(anchor="w", pady=1)

    def apply_theme(self, palette):
        self._palette = palette
        mode = "dark" if palette is THEME_PALETTES["dark"] else "light"
        controls = palette["controls"]
        self.configure(background=palette["root_bg"])
        self.header_wrapper.configure(
            background=palette["view_modes_bg"],
            highlightbackground=palette["view_modes_border"],
            highlightcolor=palette["view_modes_border"]
        )
        for wrapper in self._section_wrappers:
            wrapper.configure(
                background=controls["section_wrapper_bg"],
                highlightbackground=controls["section_border"],
                highlightcolor=controls["section_border"]
            )
        for canvas in self._scroll_canvases:
            canvas.configure(background=palette["scroll_bg"])
        listbox = LISTBOX_COLORS[mode]
        self.leituras_list.configure(
            background=listbox["background"],
            foreground=listbox["foreground"],
            highlightbackground=controls["section_border"],
            highlightcolor=controls["section_border"]
        )
        ttk.Style(self).configure("AnalysisHint.TLabel", foreground=HINT_COLORS[mode], font=("Segoe UI", 9))

    def _on_mousewheel(self, event):
        widget = event.widget
        if not isinstance(widget, tk.Misc) or isinstance(widget, (tk.Listbox, ttk.Combobox)):
            return
        while widget is not None and widget not in self._scroll_canvases:
            widget = widget.master
        if widget is None:
            return
        first, last = widget.yview()
        if first <= 0 and last >= 1:
            return
        widget.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _on_source_change(self):
        if self.source_var.get() == "drive":
            self.folder_panel.pack_forget()
            self.drive_panel.pack(fill="x")
            self.export_button.pack(side="left", fill="x", expand=True, padx=(6, 0), after=self.save_button)
            message = "Escolha o experimento e a visualização, depois clique em Gerar gráficos."
        else:
            self.drive_panel.pack_forget()
            self.folder_panel.pack(fill="x")
            self.export_button.pack_forget()
            message = "Selecione uma pasta com arquivos CSV ou XLSX dos talhões."
        self._clear_results()
        self.status_var.set(message)
        self.sidebar_canvas.yview_moveto(0)

    def _sync_view_widgets(self):
        self.talhao_combo.configure(state="readonly" if self.by_var.get() == "parcelas" else "disabled")
        if self.view_var.get() == "temporal":
            self.leituras_section.configure(text="3 · Leituras")
            self.spatial_frame.pack_forget()
            self.temporal_frame.pack(fill="x")
        else:
            self.leituras_section.configure(text="3 · Leitura e gráficos")
            self.temporal_frame.pack_forget()
            self.spatial_frame.pack(fill="x")

    # ------------------------------------------------------------------
    # Pré-visualização
    # ------------------------------------------------------------------
    def _clear_previews(self):
        for tab_id in self.preview_tabs.tabs():
            widget = self.nametowidget(tab_id)
            self.preview_tabs.forget(tab_id)
            widget.destroy()
        self._scroll_canvases = {self.sidebar_canvas}

    def _show_empty_preview(self):
        self._clear_previews()
        empty = ttk.Frame(self.preview_tabs, padding=24)
        box = ttk.Frame(empty)
        box.place(relx=0.5, rely=0.42, anchor="center")
        ttk.Label(box, text="Nenhum gráfico gerado", font=("Bahnschrift SemiBold", 14)).pack()
        ttk.Label(box, text=EMPTY_STEPS[self.source_var.get()], style="AnalysisHint.TLabel",
                  justify="left").pack(pady=(10, 0))
        self.preview_tabs.add(empty, text="Visualização")

    def _clear_results(self):
        self.parcels = None
        self.summary = None
        self.figures = {}
        self.db_result = None
        self.save_button.config(state="disabled")
        self._show_empty_preview()

    def _add_preview(self, title, figure):
        tab = ttk.Frame(self.preview_tabs)
        self.preview_tabs.add(tab, text=title)
        scroll_canvas = tk.Canvas(tab, highlightthickness=0, background=self._palette["scroll_bg"])
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=scroll_canvas.yview)
        scroll_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        scroll_canvas.pack(side="left", fill="both", expand=True)
        self._scroll_canvases.add(scroll_canvas)
        image_id = scroll_canvas.create_image(0, PREVIEW_MARGIN, anchor="n")
        state = {"width": None, "job": None, "photo": None}

        def render():
            # a figura é renderizada como imagem na largura da aba; a figura em si não é alterada
            state["job"] = None
            view_w = scroll_canvas.winfo_width()
            target_w = view_w - 2 * PREVIEW_MARGIN
            if target_w < 50:
                return
            if target_w != state["width"]:
                state["width"] = target_w
                dpi = min(target_w / figure.get_figwidth(), figure.dpi * PREVIEW_MAX_ZOOM)
                buffer = io.BytesIO()
                figure.savefig(buffer, format="png", dpi=dpi, facecolor=figure.get_facecolor())
                buffer.seek(0)
                with Image.open(buffer) as rendered:
                    state["photo"] = ImageTk.PhotoImage(rendered, master=scroll_canvas)
                scroll_canvas.itemconfigure(image_id, image=state["photo"])
            scroll_canvas.coords(image_id, view_w // 2, PREVIEW_MARGIN)
            scroll_canvas.configure(scrollregion=(0, 0, view_w, state["photo"].height() + 2 * PREVIEW_MARGIN))

        def schedule(_event=None):
            if state["job"] is not None:
                scroll_canvas.after_cancel(state["job"])
            state["job"] = scroll_canvas.after(120, render)

        scroll_canvas.bind("<Configure>", schedule)

    def _generate(self):
        if self.source_var.get() == "drive":
            self._generate_from_database()
        else:
            self._generate_from_folder()

    def _save(self):
        if self.source_var.get() == "drive":
            self._save_database_analysis()
        else:
            self._save_folder_analysis()

    # ------------------------------------------------------------------
    # Banco de dados do Drive
    # ------------------------------------------------------------------
    def _drive_client(self):
        return getattr(self.controls, "drive_client", None)

    def _initial_sync(self):
        client = self._drive_client()
        if client is not None:
            self._sync_from_drive(client)
        else:
            self._reload_experiments()
            self.db_status_var.set(
                "Google Drive não conectado: mostrando a cópia local do banco. "
                "Use \"Atualizar do Drive\" para conectar e sincronizar."
            )

    def _sync_button(self):
        if self.controls is None:
            return
        self.db_status_var.set("Conectando ao Google Drive…")
        self.controls.connect_drive_interactive(on_connected=self._sync_from_drive)

    def _sync_from_drive(self, client):
        from backgroundrgb.integrations.google_drive import DriveSourceError
        from backgroundrgb.integrations.results_sync import ResultsSync

        if not self.winfo_exists():
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            warning = ResultsSync(client).sync()
        except (DriveSourceError, OSError) as exc:
            self.db_status_var.set(f"Não foi possível sincronizar com o Drive; usando a cópia local. ({exc})")
        else:
            self.db_status_var.set(
                f"Sincronizado com o Drive às {datetime.now().strftime('%H:%M')} ({client.email})."
            )
            if warning:
                messagebox.showwarning("Banco de dados", warning, parent=self)
        finally:
            self.config(cursor="")
        self._reload_experiments()
        if self.controls is not None:
            self.controls._refresh_drive_parcel_labels()

    def _open_manager(self):
        from backgroundrgb.ui.dialogs.results_manager import ResultsManager

        ResultsManager(self, get_client=self._drive_client, on_changed=self._after_data_change)

    def _after_data_change(self):
        self._clear_results()
        self._reload_experiments()
        if self.controls is not None:
            self.controls._refresh_drive_parcel_labels()

    def _reload_experiments(self):
        current = self._selected_experiment()
        self._experiments = results_db.list_experiments()
        labels = [f"{e['codigo']} — {e['nome']}" for e in self._experiments]
        self.experiment_combo.configure(values=labels)
        codes = [e["codigo"] for e in self._experiments]
        if current in codes:
            self.experiment_combo.current(codes.index(current))
        elif codes:
            self.experiment_combo.current(0)
            self._on_experiment_change()
        else:
            self.experiment_var.set("")
            self._on_experiment_change()
        total = len(results_db.processamentos_overview())
        if not self.db_status_var.get():
            self.db_status_var.set(f"{total} parcela(s) salva(s) no banco.")

    def _selected_experiment(self):
        index = self.experiment_combo.current()
        if 0 <= index < len(self._experiments):
            return self._experiments[index]["codigo"]
        return None

    def _experiment_name(self, code):
        return next((e["nome"] for e in self._experiments if e["codigo"] == code), "")

    def _on_experiment_change(self):
        experiment = self._selected_experiment()
        self._leituras = results_db.list_leituras(experiment) if experiment else []
        self._talhoes = results_db.list_talhoes(experiment) if experiment else []
        labels = [f"{l['codigo']} · {_br_date(l['data'])}" for l in self._leituras]
        self.leituras_list.delete(0, "end")
        for label in labels:
            self.leituras_list.insert("end", label)
        self.leituras_list.selection_set(0, "end")
        self.leitura_combo.configure(values=labels)
        if labels:
            self.leitura_combo.current(len(labels) - 1)
        else:
            self.leitura_var.set("")
        talhao_labels = [f"{t['codigo']} {t['nome']}" for t in self._talhoes]
        self.talhao_combo.configure(values=talhao_labels)
        if talhao_labels:
            self.talhao_combo.current(0)
        else:
            self.talhao_var.set("")

    def _selected_talhao(self):
        index = self.talhao_combo.current()
        if 0 <= index < len(self._talhoes):
            return self._talhoes[index]
        return None

    def _current_selection(self):
        experiment = self._selected_experiment()
        if experiment is None:
            return None, ("Nenhum dado salvo no banco. Processe parcelas do Drive e use "
                          "\"Salvar Processamento › Salvar no banco de dados do Drive\".")
        talhao = None
        if self.by_var.get() == "parcelas":
            talhao = self._selected_talhao()
            if talhao is None:
                return None, "Escolha o talhão."
        if self.view_var.get() == "temporal":
            leituras = [self._leituras[i]["codigo"] for i in self.leituras_list.curselection()]
            if not leituras:
                return None, "Selecione ao menos uma leitura."
        else:
            index = self.leitura_combo.current()
            if not 0 <= index < len(self._leituras):
                return None, "Escolha a leitura."
            leituras = [self._leituras[index]["codigo"]]
        return {
            "experimento": experiment,
            "experimento_nome": self._experiment_name(experiment),
            "leituras": leituras,
            "talhao": talhao,
            "view": self.view_var.get(),
            "by": self.by_var.get(),
        }, None

    def _generate_from_database(self):
        selection, problem = self._current_selection()
        if selection is None:
            messagebox.showwarning("Análise de dados", problem, parent=self)
            return
        if selection["view"] == "spatial" and not (self.db_composition_var.get() or self.db_pages_var.get()):
            messagebox.showwarning("Análise de dados", "Selecione ao menos um gráfico.", parent=self)
            return
        talhao = selection["talhao"]
        rows = results_db.image_rows(
            selection["experimento"], selection["leituras"], talhao["codigo"] if talhao else None
        )
        if not rows:
            messagebox.showwarning("Análise de dados", "Não há dados salvos para essa seleção.", parent=self)
            return
        by = selection["by"]
        entity = "talhão" if by == "talhoes" else "parcela"
        label_key = "Talhão" if by == "talhoes" else "Parcela"
        subtitle = f"Experimento {selection['experimento']} {selection['experimento_nome']}".strip()
        if talhao:
            subtitle += f"  •  {talhao['codigo']} {talhao['nome']}"

        figures = {}
        result = {"selection": selection, "rows": rows}
        if selection["view"] == "temporal":
            series = temporal_series(rows, by)
            note = ("Faixa: ± desvio padrão entre as parcelas do talhão" if by == "talhoes"
                    else "Faixa: ± desvio padrão entre as imagens da parcela")
            title = "Variação temporal por talhão" if by == "talhoes" else "Variação temporal das parcelas"
            figures["temporal"] = [temporal_chart(series, title, subtitle, note)]
            result["table"] = temporal_table(series, label_key)
        else:
            leitura = next(l for l in self._leituras if l["codigo"] == selection["leituras"][0])
            subtitle += f"  •  {leitura['codigo']} ({_br_date(leitura['data'])})"
            groups = spatial_groups(rows, by)
            count_label = "Parcelas" if by == "talhoes" else "Fotos"
            summary = summarize_parcels(groups, group_label=label_key, count_label=count_label)
            footnote = ("Média das parcelas de cada talhão (%)" if by == "talhoes"
                        else "Média das imagens de cada parcela (%)")
            if self.db_composition_var.get():
                figures["composition"] = [composition_chart(summary, label_key, entity, subtitle)]
            if self.db_pages_var.get():
                figures["pages"] = parcel_pages(summary, label_key, entity, subtitle, footnote)
            result["summary"] = summary
        result["figures"] = figures

        self._clear_previews()
        if "temporal" in figures:
            self._add_preview("Variação temporal", figures["temporal"][0])
        if "composition" in figures:
            self._add_preview("Composição média", figures["composition"][0])
        for number, figure in enumerate(figures.get("pages", []), start=1):
            self._add_preview(f"Painéis A4 {number}", figure)
        self.db_result = result
        self.save_button.config(state="normal")
        parcels = {(r["leitura_codigo"], r["talhao_codigo"], r["parcela_codigo"]) for r in rows}
        self.status_var.set(
            f"{len(selection['leituras'])} leitura(s) • {len(parcels)} parcela(s) • {len(rows)} imagem(ns)"
        )

    def _analysis_prefix(self, selection):
        parts = [selection["experimento"]]
        parts.append("temporal" if selection["view"] == "temporal" else selection["leituras"][0])
        parts.append(selection["talhao"]["codigo"] if selection["talhao"] else "talhoes")
        return "_".join(parts)

    def _save_database_analysis(self):
        result = self.db_result
        if not result:
            return
        selected = filedialog.askdirectory(parent=self, title="Escolha a pasta para salvar a análise")
        if not selected:
            return
        destination = Path(selected)
        prefix = self._analysis_prefix(result["selection"])
        figures = result["figures"]
        paths = {"dados": destination / f"{prefix}_dados.csv", "resumo": destination / f"{prefix}_resumo.csv"}
        if "temporal" in figures:
            paths["temporal"] = destination / f"{prefix}_variacao_temporal.png"
        if "composition" in figures:
            paths["composition"] = destination / f"{prefix}_composicao_media.png"
        if "pages" in figures:
            paths["pages_pdf"] = destination / f"{prefix}_paineis_a4.pdf"
        if any(path.exists() for path in paths.values()) and not messagebox.askyesno(
            "Salvar análise", "Já existe uma análise com esse nome nessa pasta. Deseja substituí-la?", parent=self
        ):
            return
        try:
            results_db.export_rows_csv(result["rows"], paths["dados"])
            table = result.get("table") or result.get("summary") or []
            if table:
                with open(paths["resumo"], "w", newline="", encoding="utf-8-sig") as file:
                    writer = csv.DictWriter(file, fieldnames=list(table[0]), delimiter=";")
                    writer.writeheader()
                    writer.writerows(table)
            if "temporal" in figures:
                figures["temporal"][0].savefig(paths["temporal"], dpi=180, bbox_inches="tight")
            if "composition" in figures:
                figures["composition"][0].savefig(paths["composition"], dpi=180, bbox_inches="tight")
            if "pages" in figures:
                with PdfPages(paths["pages_pdf"]) as pdf:
                    for number, figure in enumerate(figures["pages"], start=1):
                        pdf.savefig(figure)
                        figure.savefig(destination / f"{prefix}_paineis_a4_{number:02d}.png", dpi=200)
        except OSError as exc:
            messagebox.showerror("Salvar análise", f"Não foi possível salvar a análise.\n{exc}", parent=self)
            return
        messagebox.showinfo("Salvar análise", f"Análise salva em:\n{destination}", parent=self)

    def _export_csv(self):
        selection, problem = self._current_selection()
        if selection is None:
            messagebox.showwarning("Exportar CSV", problem, parent=self)
            return
        talhao = selection["talhao"]
        rows = results_db.image_rows(
            selection["experimento"], selection["leituras"], talhao["codigo"] if talhao else None
        )
        if not rows:
            messagebox.showwarning("Exportar CSV", "Não há dados salvos para essa seleção.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Exportar dados em CSV",
            defaultextension=".csv",
            initialfile=f"{self._analysis_prefix(selection)}_dados.csv",
            filetypes=[("CSV", "*.csv")],
        )
        if not path:
            return
        try:
            results_db.export_rows_csv(rows, path)
        except OSError as exc:
            messagebox.showerror("Exportar CSV", f"Não foi possível exportar.\n{exc}", parent=self)
            return
        messagebox.showinfo("Exportar CSV", f"{len(rows)} linha(s) exportada(s) para:\n{path}", parent=self)

    # ------------------------------------------------------------------
    # Pasta de CSV/XLSX (modo anterior)
    # ------------------------------------------------------------------
    def _select_folder(self):
        selected = filedialog.askdirectory(parent=self, title="Selecione a pasta com CSVs ou XLSX dos talhões")
        if not selected:
            return
        self.folder = Path(selected)
        self.folder_var.set(str(self.folder))
        self._clear_results()
        self.status_var.set("Escolha os gráficos e clique em Gerar gráficos.")

    def _generate_from_folder(self):
        if self.folder is None:
            messagebox.showwarning("Análise de dados", "Selecione uma pasta com CSVs ou XLSX.", parent=self)
            return
        if not self.composition_var.get() and not self.parcels_var.get():
            messagebox.showwarning("Análise de dados", "Selecione ao menos um gráfico.", parent=self)
            return
        try:
            parcels = load_parcels(self.folder)
            summary = summarize_parcels(parcels)
            figures = {}
            if self.composition_var.get():
                figures["composition"] = [composition_chart(summary)]
            if self.parcels_var.get():
                figures["parcels"] = parcel_pages(summary)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Análise de dados", str(exc), parent=self)
            return
        self._clear_previews()
        if "composition" in figures:
            self._add_preview("Composição média", figures["composition"][0])
        for number, figure in enumerate(figures.get("parcels", []), start=1):
            self._add_preview(f"Painéis A4 {number}", figure)
        self.parcels = parcels
        self.summary = summary
        self.figures = figures
        self.save_button.config(state="normal")
        count = sum(len(records) for records in parcels.values())
        self.status_var.set(f"{len(parcels)} talhão(ões) • {count} imagem(ns)")

    def _save_folder_analysis(self):
        if not self.figures:
            return
        selected = filedialog.askdirectory(parent=self, title="Escolha a pasta para salvar a análise")
        if not selected:
            return
        destination = Path(selected)
        paths = [destination / "dados_consolidados.csv", destination / "resumo_por_talhao.csv"]
        if "composition" in self.figures:
            paths.append(destination / "composicao_media_por_talhao.png")
        if "parcels" in self.figures:
            paths.append(destination / "talhoes_a4.pdf")
            paths.extend(
                destination / f"talhoes_a4_{number:02d}.png"
                for number in range(1, len(self.figures["parcels"]) + 1)
            )
        if any(path.exists() for path in paths) and not messagebox.askyesno(
            "Salvar análise", "Há arquivos de análise nessa pasta. Deseja substituí-los?", parent=self
        ):
            return
        try:
            save_analysis_tables(self.parcels, self.summary, destination)
            if "composition" in self.figures:
                self.figures["composition"][0].savefig(
                    destination / "composicao_media_por_talhao.png", dpi=180, bbox_inches="tight"
                )
            if "parcels" in self.figures:
                with PdfPages(destination / "talhoes_a4.pdf") as pdf:
                    for number, figure in enumerate(self.figures["parcels"], start=1):
                        pdf.savefig(figure)
                        figure.savefig(destination / f"talhoes_a4_{number:02d}.png", dpi=200)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Salvar análise", f"Não foi possível salvar a análise.\n{exc}", parent=self)
            return
        messagebox.showinfo("Salvar análise", f"Análise salva em:\n{destination}", parent=self)
