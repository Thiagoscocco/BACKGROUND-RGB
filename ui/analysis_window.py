from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.backends.backend_pdf import PdfPages

from analysis.charts import composition_chart, parcel_pages
from analysis.data import load_parcels, save_analysis_tables, summarize_parcels


class AnalysisWindow(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("BackgroundRGB • Análise de dados")
        self.minsize(820, 600)
        self.geometry("1050x760")
        self.transient(parent)
        self.folder = None
        self.parcels = None
        self.summary = None
        self.figures = {}

        controls = ttk.Frame(self, padding=14)
        controls.pack(fill="x")
        folder_row = ttk.Frame(controls)
        folder_row.pack(fill="x")
        ttk.Button(folder_row, text="Selecionar pasta de dados", command=self._select_folder).pack(side="left")
        self.folder_var = tk.StringVar(value="Nenhuma pasta selecionada")
        ttk.Label(folder_row, textvariable=self.folder_var, anchor="w").pack(
            side="left", fill="x", expand=True, padx=(12, 0)
        )

        choices = ttk.Frame(controls)
        choices.pack(fill="x", pady=(12, 0))
        self.composition_var = tk.BooleanVar(value=True)
        self.parcels_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            choices, text="Composição média por talhão", variable=self.composition_var
        ).pack(side="left", padx=(0, 18))
        ttk.Checkbutton(
            choices, text="Painéis A4 por talhão", variable=self.parcels_var
        ).pack(side="left")

        action_row = ttk.Frame(controls)
        action_row.pack(fill="x", pady=(12, 0))
        ttk.Button(action_row, text="Gerar gráficos", command=self._generate).pack(side="left")
        self.save_button = ttk.Button(
            action_row, text="Salvar análise", command=self._save, state="disabled"
        )
        self.save_button.pack(side="left", padx=(8, 0))
        self.status_var = tk.StringVar(value="Selecione uma pasta com arquivos CSV ou XLSX dos talhões.")
        ttk.Label(action_row, textvariable=self.status_var).pack(side="left", padx=(16, 0))

        self.preview_tabs = ttk.Notebook(self)
        self.preview_tabs.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        empty = ttk.Frame(self.preview_tabs, padding=24)
        ttk.Label(empty, text="Os gráficos aparecerão aqui após o processamento.").pack(anchor="center")
        self.preview_tabs.add(empty, text="Visualização")

    def _select_folder(self):
        selected = filedialog.askdirectory(parent=self, title="Selecione a pasta com CSVs ou XLSX dos talhões")
        if not selected:
            return
        self.folder = Path(selected)
        self.folder_var.set(str(self.folder))
        self.parcels = None
        self.summary = None
        self.figures.clear()
        self.save_button.config(state="disabled")
        self.status_var.set("Escolha os gráficos e clique em Gerar gráficos.")
        self._clear_previews()

    def _clear_previews(self):
        for tab_id in self.preview_tabs.tabs():
            widget = self.nametowidget(tab_id)
            self.preview_tabs.forget(tab_id)
            widget.destroy()

    def _add_preview(self, title, figure):
        tab = ttk.Frame(self.preview_tabs)
        self.preview_tabs.add(tab, text=title)
        scroll_canvas = tk.Canvas(tab, highlightthickness=0)
        scrollbar_y = ttk.Scrollbar(tab, orient="vertical", command=scroll_canvas.yview)
        scrollbar_x = ttk.Scrollbar(tab, orient="horizontal", command=scroll_canvas.xview)
        scroll_canvas.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        scrollbar_y.pack(side="right", fill="y")
        scrollbar_x.pack(side="bottom", fill="x")
        scroll_canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(scroll_canvas)
        scroll_canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas = FigureCanvasTkAgg(figure, master=inner)
        canvas.draw()
        canvas.get_tk_widget().pack()
        inner.bind(
            "<Configure>",
            lambda _event: scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all"))
        )

    def _generate(self):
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

    def _save(self):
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
