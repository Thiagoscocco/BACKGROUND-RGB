import os
import re
import json
import csv
import tempfile
import queue
import threading
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk
from tkinter import messagebox
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from openpyxl import Workbook
from processing.indices import compute_all_indices
from processing.realtime_adjust import adjust_segmentation, create_overlay
from utils.metrics import calculate_percentages
from utils.metrics import calculate_percentages_with_discard
from directed_classification import DirectedClassificationEngine

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIMARY_LOGO_PATH = os.path.join(BASE_DIR, "assets", "logo_thiago.png")
SUPPORTED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
SUPPORTED_IMAGE_FILETYPES = [("Imagens", "*.jpg *.jpeg *.png *.JPG *.JPEG *.PNG")]

REFERENCE_MAX_WIDTH = 1024
REFERENCE_MAX_HEIGHT = 768

DEFAULT_CONTROLS_PALETTE = {
    "frame_bg": "#f5f5f5",
    "section_wrapper_bg": "#f4f4f6",
    "section_border": "#cfcfd6",
    "section_frame_bg": "#fdfefe",
    "section_label_fg": "#1f2633"
}

class ControlsFrame(tk.Frame):
    def __init__(self, parent, canvas_view, image_name_callback=None, calibration_status_callback=None, theme_palette=None, batch_progress_callback=None):
        super().__init__(parent, padx=10, pady=10)
        self.canvas_view = canvas_view
        self.image_name_callback = image_name_callback
        self.calibration_status_callback = calibration_status_callback
        self.batch_progress_callback = batch_progress_callback
        self.img_original = None
        self.indices = None
        self.seg_map = None
        self.base_seg_map = None
        self.canvas_view.on_crop_callback = self._on_canvas_crop
        self.canvas_view.on_discard_change = self.update_metrics_display
        self._theme_palette = (theme_palette or DEFAULT_CONTROLS_PALETTE).copy()
        self._section_wrapper_bg = self._theme_palette["section_wrapper_bg"]
        self._section_border_color = self._theme_palette["section_border"]
        self._section_wrappers = []
        self._collapsible_sections = []
        self.configure(bg=self._theme_palette["frame_bg"])
        self.directed_engine = DirectedClassificationEngine()
        self.directed_counts = {"straw": 0, "soil": 0}
        self.directed_status_var = tk.StringVar(value="Calibração pendente")
        self.profile_status_var = tk.StringVar(value="")
        self._applying_sensitivity = False
        self.plant_adjustment_var = tk.StringVar(value="0.50")
        self.straw_adjustment_var = tk.StringVar(value="0.75")
        self.cleanup_adjustment_var = tk.StringVar(value="1.00")
        self.batch_mode_var = tk.BooleanVar(value=False)
        self.batch_folder_path = ""
        self.batch_folder_var = tk.StringVar(value="Nenhuma pasta selecionada")
        self.batch_info_var = tk.StringVar(value="Nenhuma pasta selecionada")
        self.batch_images = []
        self.batch_display_names = {}
        self.drive_parcels = []
        self.active_drive_parcel_index = None
        self.processed_batch_results = []
        self.processed_batch_details = {}
        self._batch_results_signature = None
        self.batch_index = -1
        self.batch_next_index = 0
        self._batch_completed = False
        self._batch_fully_processed = False
        self.current_image_path = None
        self._image_is_cropped = False
        self.batch_calibration_selections = {}
        self._directed_committed = {"straw": 0, "soil": 0}
        self.ignore_straw_var = tk.BooleanVar(value=False)
        self.save_with_footer_var = tk.BooleanVar(value=False)
        self.discard_tool_var = tk.StringVar(value="rectangle")
        self.brush_size_var = tk.StringVar(value="40 px")

        self.style = ttk.Style()
        self.style.configure(
            "ToolSection.TLabelframe",
            background=self._theme_palette["section_frame_bg"],
            borderwidth=0,
            relief="flat"
        )
        self.style.configure(
            "ToolSection.TLabelframe.Label",
            font=("Bahnschrift SemiBold", 11),
            foreground=self._theme_palette["section_label_fg"]
        )
        self.style.configure("Bold.TButton", font=("Segoe UI", 10, "bold"))
        self.style.configure("SectionToggle.TButton", padding=(0, 0))

        # --- Controles de processamento e arquivos ---
        classification_frame = self._create_section_frame("Classificação de Imagem")

        self.btn_process = ttk.Button(
            classification_frame,
            text="Processar",
            command=self.generate_indices,
            width=20,
            style="Bold.TButton",
            state="disabled"
        )
        self.btn_process.pack(fill="x", pady=(0, 12))

        self.btn_process_all = ttk.Button(
            classification_frame,
            text="Processar Lote",
            command=self.process_all_batch_images,
            width=20,
            state="disabled"
        )
        self.btn_process_all.pack(fill="x", pady=(0, 8))

        files_frame = self._create_section_frame("Imagens e resultados")
        self.btn_load_image = ttk.Button(
            files_frame,
            text="Carregar Imagem",
            command=self.upload_image,
            width=20
        )
        self.btn_load_image.pack(fill="x", pady=3)
        self.btn_load_batch = ttk.Button(
            files_frame,
            text="Carregar Lote",
            command=self._on_load_batch_button,
            width=20
        )
        self.btn_load_batch.pack(fill="x", pady=3)
        self.btn_load_drive_batch = ttk.Button(
            files_frame,
            text="Carregar do Google Drive",
            command=self._on_load_drive_batch_button,
            width=20
        )
        self.btn_load_drive_batch.pack(fill="x", pady=3)
        self.drive_parcel_frame = ttk.Frame(files_frame)
        ttk.Label(self.drive_parcel_frame, text="Parcela selecionada no Drive").pack(anchor="w")
        self.drive_parcel_var = tk.StringVar(value="")
        self.drive_parcel_combo = ttk.Combobox(
            self.drive_parcel_frame,
            textvariable=self.drive_parcel_var,
            state="readonly"
        )
        self.drive_parcel_combo.pack(fill="x", pady=(2, 0))
        self.drive_parcel_combo.bind("<<ComboboxSelected>>", self._on_drive_parcel_selected)
        self.drive_parcel_frame.pack_forget()
        self.btn_save_processing = ttk.Button(
            files_frame,
            text="Salvar Processamento",
            command=self.open_export_options,
            width=20
        )
        self.btn_save_processing.pack(fill="x", pady=3)
        batch_navigation_frame = ttk.Frame(files_frame)
        batch_navigation_frame.pack(fill="x", pady=(6, 3))
        batch_navigation_frame.columnconfigure(0, weight=1, uniform="batch_navigation")
        batch_navigation_frame.columnconfigure(1, weight=1, uniform="batch_navigation")
        self.btn_prev_batch = ttk.Button(
            batch_navigation_frame,
            text="Anterior",
            command=self.load_previous_batch_image,
            width=20,
            state="disabled"
        )
        self.btn_prev_batch.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_next_batch = ttk.Button(
            batch_navigation_frame,
            text="Próxima",
            command=self.load_next_batch_image,
            width=20,
            state="disabled"
        )
        self.btn_next_batch.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        metrics_frame = self._create_section_frame("Percentuais")
        metrics_tabs = ttk.Notebook(metrics_frame)
        metrics_tabs.pack(fill="x")
        image_metrics_tab = ttk.Frame(metrics_tabs, padding=(4, 8, 4, 4))
        batch_metrics_tab = ttk.Frame(metrics_tabs, padding=(4, 8, 4, 4))
        metrics_tabs.add(image_metrics_tab, text="Imagem")
        metrics_tabs.add(batch_metrics_tab, text="Média do lote")
        self.metric_vars = {
            "planta": tk.StringVar(value="0%"),
            "palha": tk.StringVar(value="0%"),
            "solo": tk.StringVar(value="0%"),
            "descarte": tk.StringVar(value="0%")
        }
        self.planta_row = self._create_metric_row(image_metrics_tab, "Planta", "#2f9e44", self.metric_vars["planta"])
        self.palha_row = self._create_metric_row(image_metrics_tab, "Palha", "#c9a227", self.metric_vars["palha"])
        self.solo_row = self._create_metric_row(image_metrics_tab, "Solo", "#8a5a44", self.metric_vars["solo"])
        self.descarte_row = self._create_metric_row(
            image_metrics_tab,
            "Descarte",
            "#b02a37",
            self.metric_vars["descarte"]
        )
        self.descarte_row.pack_forget()
        self.batch_mean_vars = {
            key: tk.StringVar(value="0%") for key in ("planta", "palha", "solo")
        }
        self.batch_mean_status_var = tk.StringVar(value="Processe o lote para ver a média.")
        ttk.Label(batch_metrics_tab, textvariable=self.batch_mean_status_var).pack(anchor="w", pady=(0, 4))
        self._create_metric_row(batch_metrics_tab, "Planta", "#2f9e44", self.batch_mean_vars["planta"])
        self.batch_mean_palha_row = self._create_metric_row(
            batch_metrics_tab, "Palha", "#c9a227", self.batch_mean_vars["palha"]
        )
        self.batch_mean_solo_row = self._create_metric_row(
            batch_metrics_tab, "Solo", "#8a5a44", self.batch_mean_vars["solo"]
        )
        self._update_palha_metric_visibility()
        self.view_mode = tk.StringVar(value="Overlay")
        metrics_tabs.bind("<<NotebookTabChanged>>", lambda _event: self._update_batch_mean_display())

        directed_frame = self._create_section_frame(
            "Calibração das classes",
            collapsible=True,
            start_collapsed=True
        )

        ttk.Label(
            directed_frame,
            textvariable=self.directed_status_var,
            wraplength=260,
            justify="left"
        ).pack(fill="x", pady=(0, 8))

        straw_row = ttk.Frame(directed_frame)
        straw_row.pack(fill="x", pady=2)
        self.btn_select_straw = ttk.Button(
            straw_row,
            text="Selecionar palhada",
            command=lambda: self._start_directed_selection("straw"),
            width=18
        )
        self.btn_select_straw.pack(side="left", expand=True, fill="x")
        self.btn_finish_straw = ttk.Button(
            straw_row,
            text="Feito",
            command=lambda: self._finish_directed_selection("straw"),
            width=8
        )

        soil_row = ttk.Frame(directed_frame)
        soil_row.pack(fill="x", pady=2)
        self.btn_select_soil = ttk.Button(
            soil_row,
            text="Selecionar solo",
            command=lambda: self._start_directed_selection("soil"),
            width=18
        )
        self.btn_select_soil.pack(side="left", expand=True, fill="x")
        self.btn_finish_soil = ttk.Button(
            soil_row,
            text="Feito",
            command=lambda: self._finish_directed_selection("soil"),
            width=8
        )

        self.btn_reset_directed = ttk.Button(
            directed_frame,
            text="Resetar classificações",
            command=self._reset_directed_samples
        )
        self.btn_reset_directed.pack(fill="x", pady=(4, 10))

        plant_row = ttk.Frame(directed_frame)
        plant_row.pack(fill="x")
        ttk.Label(plant_row, text="Ajuste fino da planta").pack(side="left")
        ttk.Label(plant_row, textvariable=self.plant_adjustment_var).pack(side="right")
        self.slider_planta = ttk.Scale(
            directed_frame, from_=0, to=1, value=0.5, orient="horizontal",
            command=self._on_sensitivity_change
        )
        self.slider_planta.pack(fill="x")

        straw_adjustment_row = ttk.Frame(directed_frame)
        straw_adjustment_row.pack(fill="x", pady=(8, 0))
        ttk.Label(straw_adjustment_row, text="Ajuste fino da palhada").pack(side="left")
        ttk.Label(straw_adjustment_row, textvariable=self.straw_adjustment_var).pack(side="right")
        self.slider_palha = ttk.Scale(
            directed_frame, from_=0, to=1.5, value=0.75, orient="horizontal",
            command=self._on_sensitivity_change
        )
        self.slider_palha.pack(fill="x")

        cleanup_row = ttk.Frame(directed_frame)
        ttk.Label(cleanup_row, text="Limpeza do mapa").pack(side="left")
        ttk.Label(cleanup_row, textvariable=self.cleanup_adjustment_var).pack(side="right")
        self.slider_limpeza = ttk.Scale(
            directed_frame, from_=1, to=3, value=1, orient="horizontal",
            command=self._on_cleanup_change
        )
        # Controle temporariamente oculto; o valor continua disponível ao processamento.

        profile_buttons = ttk.Frame(directed_frame)
        profile_buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(
            profile_buttons, text="Salvar", command=self._save_calibration_profile
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(
            profile_buttons, text="Carregar", command=self._load_calibration_profile
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))
        ttk.Label(
            directed_frame,
            textvariable=self.profile_status_var,
            wraplength=260,
            justify="left"
        ).pack(fill="x", pady=(4, 0))

        invert_frame = self._create_section_frame("Inversão de Classificação")
        self.invert_class_var = tk.BooleanVar(value=False)

        ttk.Checkbutton(
            invert_frame,
            text="Inverter classificação",
            variable=self.invert_class_var,
            command=self._on_invert_toggle,
            style="Switch.TCheckbutton"
        ).pack(anchor="w")
        # Quadro mantido para uso futuro, porém oculto conforme orientação.
        invert_frame.master.pack_forget()

        options_frame = self._create_section_frame(
            "Opções de Imagem",
            collapsible=True,
            start_collapsed=True
        )

        self.reduce_quality_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            options_frame,
            text="Reduzir qualidade da imagem",
            variable=self.reduce_quality_var,
            style="Switch.TCheckbutton"
        ).pack(anchor="w", pady=(0, 6))
        ttk.Checkbutton(
            options_frame,
            text="Desconsiderar palha",
            variable=self.ignore_straw_var,
            command=self._on_ignore_straw_toggle,
            style="Switch.TCheckbutton"
        ).pack(anchor="w", pady=(0, 6))
        self.btn_remove_batch_image = ttk.Button(
            options_frame,
            text="Remover esta imagem do lote",
            command=self.remove_current_batch_image,
            state="disabled"
        )
        self.btn_remove_batch_image.pack(fill="x", pady=(4, 0))

        self._update_batch_controls_state()

        crop_frame = self._create_section_frame(
            "Ferramenta de Corte",
            collapsible=True,
            start_collapsed=True
        )
        ttk.Button(
            crop_frame,
            text="Recortar area",
            command=self.canvas_view.apply_crop,
            width=20
        ).pack(fill="x", pady=3)

        self.crop_mode_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            crop_frame,
            text="Ativar modo corte",
            variable=self.crop_mode_var,
            command=self._toggle_crop_mode,
            style="Switch.TCheckbutton"
        ).pack(anchor="w", pady=(4, 0))

        edit_frame = self._create_section_frame(
            "Ferramenta de Descarte",
            collapsible=True,
            start_collapsed=True
        )
        tools_row = ttk.Frame(edit_frame)
        tools_row.pack(fill="x", pady=(0, 8))
        tools_row.columnconfigure((0, 1), weight=1, uniform="tools")

        ttk.Button(
            tools_row,
            text="Corrigir",
            width=14,
            command=self.apply_correction
        ).grid(row=0, column=0, padx=4, sticky="ew")

        ttk.Button(
            tools_row,
            text="Desfazer anterior",
            width=18,
            command=self.undo_discard
        ).grid(row=0, column=1, padx=4, sticky="ew")

        self.show_discard_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            edit_frame,
            text="Ativar modo Descarte",
            variable=self.show_discard_var,
            command=self.toggle_show_discard,
            style="Switch.TCheckbutton"
        ).pack(anchor="w", pady=(0, 6))

        discard_modes = ttk.Frame(edit_frame)
        discard_modes.pack(fill="x")
        ttk.Radiobutton(
            discard_modes,
            text="Retângulo",
            value="rectangle",
            variable=self.discard_tool_var,
            command=self._on_discard_tool_change
        ).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(
            discard_modes,
            text="Borracha",
            value="brush",
            variable=self.discard_tool_var,
            command=self._on_discard_tool_change
        ).pack(side="left")

        brush_size_row = ttk.Frame(edit_frame)
        brush_size_row.pack(fill="x", pady=(6, 0))
        ttk.Label(brush_size_row, text="Tamanho da borracha").pack(side="left")
        ttk.Label(brush_size_row, textvariable=self.brush_size_var).pack(side="right")
        self.slider_brush_size = ttk.Scale(
            edit_frame,
            from_=5,
            to=200,
            value=40,
            orient="horizontal",
            command=self._on_brush_size_change
        )
        self.slider_brush_size.pack(fill="x")
        self._sync_discard_controls()

        # garante que as cores iniciais estejam aplicadas
        self.apply_theme(self._theme_palette)
        self._apply_slider_snapshot({"planta": 0.5, "palha": 0.75, "limpeza": 1.0})
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()

    def _create_section_frame(self, title, pady=(0, 12), collapsible=False, start_collapsed=False):
        side_padding = 2
        wrapper = tk.Frame(
            self,
            background=self._section_wrapper_bg,
            highlightthickness=1,
            highlightbackground=self._section_border_color
        )
        wrapper.pack(fill="x", pady=pady)
        self._section_wrappers.append(wrapper)
        if not collapsible:
            frame = ttk.LabelFrame(
                wrapper,
                text=title,
                padding=12,
                style="ToolSection.TLabelframe"
            )
            frame.pack(fill="x", padx=side_padding, pady=6, expand=True)
            return frame

        header = tk.Frame(
            wrapper,
            background=self._section_wrapper_bg,
            padx=6,
            pady=6
        )
        header.pack(fill="x", padx=side_padding, pady=(6, 0))
        header.columnconfigure(0, weight=1)
        title_label = tk.Label(
            header,
            text=title,
            font=("Bahnschrift SemiBold", 11),
            anchor="w",
            bg=self._section_wrapper_bg,
            fg=self._theme_palette["section_label_fg"]
        )
        title_label.grid(row=0, column=0, sticky="w")

        content_wrapper = tk.Frame(
            wrapper,
            background=self._theme_palette["section_frame_bg"]
        )
        content_frame = tk.Frame(
            content_wrapper,
            background=self._theme_palette["section_frame_bg"],
            padx=12,
            pady=12
        )
        content_frame.pack(fill="x", expand=True)

        section_info = {
            "wrapper": wrapper,
            "header": header,
            "title_label": title_label,
            "content_wrapper": content_wrapper,
            "content_frame": content_frame,
            "is_collapsed": bool(start_collapsed)
        }

        def _set_collapsed(collapsed):
            section_info["is_collapsed"] = collapsed
            if collapsed:
                if content_wrapper.winfo_manager():
                    content_wrapper.pack_forget()
                toggle_btn.config(text="▼")
            else:
                if not content_wrapper.winfo_manager():
                    content_wrapper.pack(fill="x", padx=side_padding, pady=(0, 6))
                toggle_btn.config(text="▲")

        def _toggle_collapsed():
            _set_collapsed(not section_info["is_collapsed"])

        toggle_btn = ttk.Button(
            header,
            text="▲",
            width=2,
            command=_toggle_collapsed,
            style="SectionToggle.TButton"
        )
        toggle_btn.grid(row=0, column=1, sticky="e")
        section_info["toggle_button"] = toggle_btn

        self._collapsible_sections.append(section_info)
        _set_collapsed(section_info["is_collapsed"])
        return content_frame

    def apply_theme(self, palette):
        if palette is None:
            return
        self._theme_palette = palette.copy()
        self._section_wrapper_bg = self._theme_palette["section_wrapper_bg"]
        self._section_border_color = self._theme_palette["section_border"]
        self.configure(bg=self._theme_palette["frame_bg"])
        for wrapper in self._section_wrappers:
            wrapper.configure(
                background=self._section_wrapper_bg,
                highlightbackground=self._section_border_color,
                highlightcolor=self._section_border_color
            )
        for section in getattr(self, "_collapsible_sections", []):
            section["header"].configure(background=self._section_wrapper_bg)
            section["title_label"].configure(
                background=self._section_wrapper_bg,
                foreground=self._theme_palette["section_label_fg"]
            )
            section["content_wrapper"].configure(
                background=self._theme_palette["section_frame_bg"]
            )
            section["content_frame"].configure(
                background=self._theme_palette["section_frame_bg"]
            )
        self.style.configure(
            "ToolSection.TLabelframe",
            background=self._theme_palette["section_frame_bg"],
            borderwidth=0,
            relief="flat"
        )
        self.style.configure(
            "ToolSection.TLabelframe.Label",
            font=("Bahnschrift SemiBold", 11),
            foreground=self._theme_palette["section_label_fg"]
        )
    def _create_metric_row(self, parent, label_text, color, value_var):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=2)
        color_box = tk.Label(row, background=color, width=2, height=1)
        color_box.pack(side="left", padx=(0, 8))
        ttk.Label(row, text=label_text).pack(side="left")
        ttk.Label(row, textvariable=value_var, font=("Segoe UI", 10, "bold")).pack(side="right")
        return row

    def _reset_metric_vars(self):
        for key in self.metric_vars:
            self.metric_vars[key].set("0%")
        if hasattr(self, "descarte_row") and self.descarte_row.winfo_ismapped():
            self.descarte_row.pack_forget()

    def _update_batch_mean_display(self):
        ready = (
            self.batch_mode_var.get()
            and self.processed_batch_results
            and self._batch_results_signature == self._current_batch_results_signature()
        )
        if not ready:
            self.batch_mean_status_var.set("Processe o lote para ver a média.")
            for value in self.batch_mean_vars.values():
                value.set("0%")
            return
        totals = {"planta_%": 0.0, "palha_%": 0.0, "solo_%": 0.0}
        for _name, _img, seg_map, _discard_mask in self.processed_batch_results:
            metrics = calculate_percentages(seg_map)
            if self.invert_class_var.get():
                metrics = self._invert_metrics_for_display(metrics)
            metrics = self._merge_straw_into_soil(metrics)
            for key in totals:
                totals[key] += float(metrics.get(key, 0))
        count = len(self.processed_batch_results)
        self.batch_mean_status_var.set(f"Média de {count} imagem(ns)")
        for name in ("planta", "palha", "solo"):
            self.batch_mean_vars[name].set(f"{totals[name + '_%'] / count:.2f}%")

    def _on_sensitivity_change(self, *_):
        if self._applying_sensitivity:
            return
        self._update_slider_labels()
        self.update_realtime()

    def _on_cleanup_change(self, *_):
        if self._applying_sensitivity:
            return
        self._update_slider_labels()
        self.update_realtime()

    def _update_slider_labels(self):
        self.plant_adjustment_var.set(f"{self.slider_planta.get():.2f}")
        self.straw_adjustment_var.set(f"{self.slider_palha.get():.2f}")
        self.cleanup_adjustment_var.set(f"{self.slider_limpeza.get():.2f}")

    def _save_calibration_profile(self):
        if not self.directed_engine.is_ready():
            messagebox.showwarning(
                "Calibração das classes",
                "Selecione áreas de palhada e solo antes de salvar a calibração."
            )
            return
        snapshot = self._current_slider_snapshot()
        if snapshot is None:
            return
        file_path = filedialog.asksaveasfilename(
            title="Salvar calibração direcionada",
            defaultextension=".iop.json",
            filetypes=[("Calibração BackgroundRGB", "*.iop.json"), ("JSON", "*.json")]
        )
        if not file_path:
            return
        payload = {
            "version": 2,
            "kind": "easyiop.directed",
            "sensibilidades": snapshot,
            "calibracao": self.directed_engine.export_profile()
        }
        try:
            with open(file_path, "w", encoding="utf-8") as fp:
                json.dump(payload, fp, indent=2, ensure_ascii=False)
        except OSError as exc:
            messagebox.showerror("Calibração das classes", f"Não foi possível salvar a calibração.\n{exc}")
            return
        self.profile_status_var.set(f"Calibração salva em {os.path.basename(file_path)}.")

    def _load_calibration_profile(self):
        file_path = filedialog.askopenfilename(
            title="Carregar calibração direcionada",
            filetypes=[("Calibração BackgroundRGB", "*.iop.json"), ("JSON", "*.json")]
        )
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as fp:
                payload = json.load(fp)
        except (OSError, json.JSONDecodeError) as exc:
            messagebox.showerror("Calibração das classes", f"Não foi possível ler a calibração.\n{exc}")
            return
        if not isinstance(payload, dict) or payload.get("kind") != "easyiop.directed" or payload.get("version") != 2:
            messagebox.showwarning(
                "Calibração das classes",
                "Este arquivo não contém uma calibração direcionada completa."
            )
            return
        snapshot = self._extract_sensitivity_snapshot(payload)
        try:
            if snapshot is None:
                raise ValueError("Ajustes finos ausentes ou inválidos")
            self.directed_engine.load_profile(payload.get("calibracao"))
        except (TypeError, ValueError, np.linalg.LinAlgError) as exc:
            messagebox.showerror("Calibração das classes", f"Calibração inválida.\n{exc}")
            return
        self.directed_counts = {
            target: self.directed_engine.sample_count(target)
            for target in ("straw", "soil")
        }
        self.batch_calibration_selections.clear()
        self._directed_committed = {"straw": 0, "soil": 0}
        self.canvas_view.clear_directed_selections()
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._apply_slider_snapshot(snapshot)
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        self.profile_status_var.set(f"Calibração carregada de {os.path.basename(file_path)}.")
        if self.img_original is not None:
            self.generate_indices()

    def _extract_sensitivity_snapshot(self, payload):
        candidate = payload.get("sensibilidades")
        if not isinstance(candidate, dict):
            return None
        try:
            values = {key: float(candidate[key]) for key in ("planta", "palha", "limpeza")}
        except (KeyError, TypeError, ValueError):
            return None
        if not all(np.isfinite(value) for value in values.values()):
            return None
        return {
            "planta": self._clamp_slider_value(self.slider_planta, values["planta"]),
            "palha": self._clamp_slider_value(self.slider_palha, values["palha"]),
            "limpeza": self._clamp_slider_value(self.slider_limpeza, values["limpeza"])
        }

    @staticmethod
    def _clamp_slider_value(slider_widget, value):
        minimum = float(slider_widget.cget("from"))
        maximum = float(slider_widget.cget("to"))
        return max(minimum, min(maximum, value))

    def _current_slider_snapshot(self):
        try:
            return {
                "planta": float(self.slider_planta.get()),
                "palha": float(self.slider_palha.get()),
                "limpeza": float(self.slider_limpeza.get())
            }
        except (TypeError, tk.TclError):
            return None

    def _apply_slider_snapshot(self, snapshot):
        if not snapshot:
            return False
        self._applying_sensitivity = True
        try:
            self.slider_planta.set(snapshot["planta"])
            self.slider_palha.set(snapshot["palha"])
            self.slider_limpeza.set(snapshot["limpeza"])
        finally:
            self._applying_sensitivity = False
        self._update_slider_labels()
        return True

    def _apply_reference_quality(self, img):
        if img is None or not self.reduce_quality_var.get():
            return img
        h, w = img.shape[:2]
        if w <= REFERENCE_MAX_WIDTH and h <= REFERENCE_MAX_HEIGHT:
            return img
        scale = min(REFERENCE_MAX_WIDTH / w, REFERENCE_MAX_HEIGHT / h)
        if scale >= 1.0:
            return img
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        if new_w == w and new_h == h:
            return img
        return cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

    @staticmethod
    def _ensure_horizontal_orientation(img):
        if img is None:
            return img
        h, w = img.shape[:2]
        if h <= w:
            return img
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)

    # ------------------------------------------------------------------
    # PROCESSAMENTO EM LOTE
    # ------------------------------------------------------------------
    def _natural_sort_key(self, name):
        parts = re.split(r"(\d+)", name)
        key = []
        for part in parts:
            if part.isdigit():
                try:
                    key.append(int(part))
                except ValueError:
                    key.append(part)
            else:
                key.append(part.lower())
        return key

    def _choose_batch_directory(self):
        folder = filedialog.askdirectory()
        if not folder:
            return ""
        has_images = self._load_batch_images_from_folder(folder)
        if not has_images:
            messagebox.showwarning(
                "Processamento em Lote",
                "Nenhuma imagem válida encontrada na pasta selecionada."
            )
            return ""
        self.batch_folder_path = folder
        self.batch_folder_var.set(folder)
        return folder

    def _load_batch_images_from_folder(self, folder):
        try:
            names = sorted(
                (
                    name
                    for name in os.listdir(folder)
                    if name.lower().endswith(SUPPORTED_IMAGE_EXTENSIONS)
                ),
                key=self._natural_sort_key
            )
            entries = [os.path.join(folder, name) for name in names]
        except OSError as exc:
            messagebox.showerror(
                "Processamento em Lote",
                f"Não foi possível acessar a pasta selecionada.\n{exc}"
            )
            entries = []
        if not entries:
            return False
        display_names = {path: os.path.basename(path) for path in entries}
        return self._set_batch_images(entries, display_names)

    def _set_batch_images(self, entries, display_names=None):
        self.batch_images = list(entries)
        self.batch_display_names = display_names or {
            path: os.path.basename(path) for path in entries
        }
        self.processed_batch_results = []
        self.processed_batch_details = {}
        self._batch_results_signature = None
        self._batch_fully_processed = False
        self.batch_calibration_selections = {}
        self.batch_index = -1
        self.batch_next_index = 0
        self._batch_completed = False
        if entries:
            self.batch_info_var.set(f"{len(entries)} imagem(ns) pronta(s)")
        else:
            self.batch_info_var.set("Nenhuma imagem disponivel")
        self._update_batch_controls_state()
        self._notify_batch_progress()
        self._update_batch_mean_display()
        return bool(entries)

    def _load_batch_image_at_index(self, idx):
        if idx < 0 or idx >= len(self.batch_images):
            return False
        file_path = self.batch_images[idx]
        self._capture_current_batch_selections()
        if not self._load_image_from_path(file_path):
            return False
        self.batch_index = idx
        self.batch_next_index = idx + 1
        self._batch_completed = False
        saved = self.batch_calibration_selections.get(file_path)
        if saved is not None:
            self.canvas_view.restore_directed_selections(saved["rectangles"])
            self._directed_committed = saved["committed"].copy()
        self._restore_processed_batch_image(file_path)
        total = len(self.batch_images)
        self.batch_info_var.set(f"Imagem {self.batch_index + 1} de {total}")
        self._update_batch_controls_state()
        self._notify_batch_progress()
        return True

    def _capture_current_batch_selections(self):
        if not self.batch_mode_var.get() or not 0 <= self.batch_index < len(self.batch_images):
            return
        if self.current_image_path != self.batch_images[self.batch_index]:
            return
        changed = False
        for target in ("straw", "soil"):
            changed = self._commit_directed_selections(target) or changed
        if changed:
            self._update_directed_status()
            self._sync_directed_controls()
            self._notify_calibration_status()
        if self._image_is_cropped:
            self.batch_calibration_selections.pop(self.current_image_path, None)
        else:
            self.batch_calibration_selections[self.current_image_path] = {
                "rectangles": {
                    target: self.canvas_view.get_directed_rectangles(target)
                    for target in ("straw", "soil")
                },
                "committed": self._directed_committed.copy()
            }
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)

    def _on_load_batch_button(self):
        folder = self._choose_batch_directory()
        if not folder:
            return
        self._clear_drive_parcel_queue()
        self.batch_mode_var.set(True)
        self.load_next_batch_image()

    def _clear_drive_parcel_queue(self):
        self.drive_parcels = []
        self.active_drive_parcel_index = None
        self.drive_parcel_combo.configure(values=())
        self.drive_parcel_var.set("")
        self.drive_parcel_frame.pack_forget()

    def _on_load_drive_batch_button(self):
        try:
            from drive_source import DriveParcelPicker, DriveSourceClient

            drive = DriveSourceClient()
        except Exception as exc:
            messagebox.showerror("Google Drive", str(exc), parent=self.winfo_toplevel())
            return

        picker = DriveParcelPicker(self.winfo_toplevel(), drive)
        if not picker.window.winfo_exists():
            return
        self.winfo_toplevel().wait_window(picker.window)
        if not picker.selected_parcels:
            return
        self._download_drive_parcels(drive, picker.selected_parcels)

    def _download_drive_parcels(self, drive, parcels):
        parent = self.winfo_toplevel()
        total = sum(len(parcel["images"]) for parcel in parcels)
        dialog = tk.Toplevel(parent)
        dialog.title("Baixando imagens do Drive")
        dialog.transient(parent)
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        body = ttk.Frame(dialog, padding=16)
        body.pack(fill="both", expand=True)
        status_var = tk.StringVar(value=f"Preparando {total} imagem(ns)…")
        ttk.Label(body, textvariable=status_var).pack(anchor="w", pady=(0, 8))
        progress = ttk.Progressbar(body, mode="determinate", maximum=max(total, 1), length=360)
        progress.pack(fill="x")
        dialog.update_idletasks()
        dialog.geometry(
            f"+{parent.winfo_rootx() + (parent.winfo_width() - dialog.winfo_width()) // 2}"
            f"+{parent.winfo_rooty() + (parent.winfo_height() - dialog.winfo_height()) // 2}"
        )
        events = queue.Queue()

        def download():
            try:
                download_client = drive.fork()
                for parcel in parcels:
                    paths = []
                    names = {}
                    for image in parcel["images"]:
                        path = str(download_client.download_image(image))
                        paths.append(path)
                        names[path] = image["name"]
                        events.put(("progress", image["name"]))
                    parcel["batch_images"] = paths
                    parcel["display_names"] = names
                events.put(("done", parcels))
            except Exception as exc:
                events.put(("error", str(exc)))

        threading.Thread(target=download, daemon=True).start()

        def poll_download():
            try:
                while True:
                    event = events.get_nowait()
                    if event[0] == "progress":
                        progress.step(1)
                        status_var.set(
                            f"Baixando {event[1]}… ({int(progress.cget('value'))}/{total})"
                        )
                    elif event[0] == "done":
                        dialog.grab_release()
                        dialog.destroy()
                        self._display_drive_parcel_queue(event[1])
                        return
                    elif event[0] == "error":
                        dialog.grab_release()
                        dialog.destroy()
                        messagebox.showerror("Google Drive", event[1], parent=parent)
                        return
            except queue.Empty:
                pass
            if dialog.winfo_exists():
                parent.after(100, poll_download)

        parent.after(100, poll_download)

    def _display_drive_parcel_queue(self, parcels):
        self._clear_drive_parcel_queue()
        self.drive_parcels = parcels
        labels = [" / ".join(parcel["path"][-3:]) for parcel in parcels]
        self.drive_parcel_combo.configure(values=labels)
        self.drive_parcel_frame.pack(fill="x", pady=(6, 3))
        self._activate_drive_parcel(0)

    def _save_active_drive_parcel_state(self):
        if self.active_drive_parcel_index is None:
            return
        self._capture_current_batch_selections()
        self.drive_parcels[self.active_drive_parcel_index]["state"] = {
            "processed_batch_results": self.processed_batch_results,
            "processed_batch_details": self.processed_batch_details,
            "results_signature": self._batch_results_signature,
            "batch_index": self.batch_index,
            "batch_next_index": self.batch_next_index,
            "batch_completed": self._batch_completed,
            "batch_fully_processed": self._batch_fully_processed,
            "calibration_selections": self.batch_calibration_selections,
        }

    def _activate_drive_parcel(self, index):
        if not 0 <= index < len(self.drive_parcels):
            return
        if index == self.active_drive_parcel_index:
            return
        self._save_active_drive_parcel_state()
        parcel = self.drive_parcels[index]
        state = parcel.get("state") or {}
        self.active_drive_parcel_index = index
        self.drive_parcel_combo.current(index)
        self.drive_parcel_var.set(" / ".join(parcel["path"][-3:]))
        self.batch_folder_path = parcel["export_name"]
        self.batch_folder_var.set(" / ".join(parcel["path"]))
        self._set_batch_images(parcel["batch_images"], parcel["display_names"])
        self.processed_batch_results = state.get("processed_batch_results", [])
        self.processed_batch_details = state.get("processed_batch_details", {})
        self._batch_results_signature = state.get("results_signature")
        self._batch_completed = state.get("batch_completed", False)
        self._batch_fully_processed = state.get("batch_fully_processed", False)
        self.batch_calibration_selections = state.get("calibration_selections", {})
        self.batch_mode_var.set(True)
        self.batch_index = -1
        selected_image = state.get("batch_index", -1)
        if selected_image < 0 or selected_image >= len(self.batch_images):
            selected_image = 0
        self.batch_next_index = selected_image
        if self.batch_images:
            if not self._load_batch_image_at_index(selected_image):
                self.load_next_batch_image()
        self._update_batch_controls_state()
        self._update_batch_mean_display()

    def _on_drive_parcel_selected(self, _event=None):
        index = self.drive_parcel_combo.current()
        if index >= 0:
            self._activate_drive_parcel(index)

    def _deactivate_batch_mode(self):
        self._capture_current_batch_selections()
        self.batch_mode_var.set(False)
        self.batch_index = -1
        self.batch_next_index = 0
        if self.batch_images:
            self.batch_info_var.set(f"{len(self.batch_images)} imagem(ns) pronta(s)")
        else:
            self.batch_info_var.set("Nenhuma pasta selecionada")
        self._update_batch_controls_state()
        self._notify_batch_progress()
        self._update_batch_mean_display()

    def _update_batch_controls_state(self):
        if getattr(self, "btn_load_image", None) is None:
            return
        self.btn_load_image.config(text="Carregar Imagem", command=self.upload_image)
        if getattr(self, "btn_load_batch", None) is not None:
            self.btn_load_batch.config(text="Carregar Lote", command=self._on_load_batch_button)
        has_batch = bool(self.batch_mode_var.get() and self.batch_images)
        can_go_prev = has_batch and self.batch_index > 0
        can_go_next = has_batch and self.batch_index < (len(self.batch_images) - 1)
        if getattr(self, "btn_prev_batch", None) is not None:
            self.btn_prev_batch.config(state="normal" if can_go_prev else "disabled")
        if getattr(self, "btn_next_batch", None) is not None:
            self.btn_next_batch.config(state="normal" if can_go_next else "disabled")
        if getattr(self, "btn_process_all", None) is not None:
            can_process_all = bool(has_batch and self.directed_engine.is_ready())
            self.btn_process_all.config(state="normal" if can_process_all else "disabled")
        if getattr(self, "btn_remove_batch_image", None) is not None:
            can_remove = has_batch and 0 <= self.batch_index < len(self.batch_images)
            self.btn_remove_batch_image.config(state="normal" if can_remove else "disabled")

    def _notify_batch_progress(self):
        if callable(self.batch_progress_callback):
            if (
                self.batch_mode_var.get()
                and self.batch_images
                and 0 <= self.batch_index < len(self.batch_images)
            ):
                progress = f"{self.batch_index + 1}/{len(self.batch_images)}"
            else:
                progress = ""
            self.batch_progress_callback(progress)

    def load_next_batch_image(self):
        if not self.batch_mode_var.get():
            return
        if not self.batch_images:
            messagebox.showwarning(
                "Processamento em Lote",
                "Nenhuma imagem disponível. Escolha uma pasta para continuar."
            )
            return
        total = len(self.batch_images)
        start_index = max(self.batch_next_index, self.batch_index + 1)
        if start_index >= total:
            messagebox.showinfo(
                "Processamento em Lote",
                "Todas as imagens da pasta já foram exibidas."
            )
            processed = self.batch_index + 1 if self.batch_index >= 0 else 0
            self.batch_info_var.set(f"Processo concluído ({processed}/{total})")
            self._batch_completed = True
            self._update_batch_controls_state()
            self._notify_batch_progress()
            self.batch_next_index = total
            return
        skipped_any = False
        for idx in range(start_index, total):
            if self._load_batch_image_at_index(idx):
                if skipped_any:
                    messagebox.showinfo(
                        "Processamento em Lote",
                        "Algumas imagens foram puladas por não serem válidas."
                    )
                return
            skipped_any = True
        messagebox.showinfo(
            "Processamento em Lote",
            "Todas as imagens da pasta já foram exibidas."
        )
        processed = self.batch_index + 1 if self.batch_index >= 0 else 0
        self.batch_info_var.set(f"Processo concluído ({processed}/{total})")
        self._batch_completed = True
        self._update_batch_controls_state()
        self._notify_batch_progress()
        self.batch_next_index = total

    def load_previous_batch_image(self):
        if not self.batch_mode_var.get():
            return
        if not self.batch_images:
            messagebox.showwarning(
                "Processamento em Lote",
                "Nenhuma imagem disponível. Escolha uma pasta para continuar."
            )
            return
        if self.batch_index <= 0:
            messagebox.showinfo(
                "Processamento em Lote",
                "Você já está na primeira imagem do lote."
            )
            self._update_batch_controls_state()
            return
        for idx in range(self.batch_index - 1, -1, -1):
            if self._load_batch_image_at_index(idx):
                return
        messagebox.showwarning(
            "Processamento em Lote",
            "Não foi possível carregar a imagem anterior do lote."
        )
        self._update_batch_controls_state()

    def remove_current_batch_image(self):
        if not self.batch_mode_var.get() or not 0 <= self.batch_index < len(self.batch_images):
            return
        index = self.batch_index
        file_path = self.batch_images[index]
        cache_is_current = self._batch_results_signature == self._current_batch_results_signature()
        self.batch_images.pop(index)
        self.batch_calibration_selections.pop(file_path, None)
        self.processed_batch_details.pop(os.path.abspath(file_path), None)
        if cache_is_current:
            self.processed_batch_results = [
                item for item in self.processed_batch_results
                if item[0] != self.batch_display_names.get(file_path, os.path.basename(file_path))
            ]
            self._batch_results_signature = self._current_batch_results_signature()
        else:
            self.processed_batch_results = []
            self.processed_batch_details = {}
            self._batch_results_signature = None
            self._batch_fully_processed = False
        self.batch_index = -1
        self.batch_next_index = 0
        self._batch_completed = False
        candidates = list(range(index, len(self.batch_images))) + list(range(index - 1, -1, -1))
        if not any(self._load_batch_image_at_index(candidate) for candidate in candidates):
            self._batch_fully_processed = False
            self.batch_mode_var.set(False)
            self.current_image_path = None
            self.img_original = None
            self.indices = None
            self.seg_map = None
            self.base_seg_map = None
            self.canvas_view.clear_image()
            self._reset_metric_vars()
            self._directed_committed = {"straw": 0, "soil": 0}
            self.batch_info_var.set(
                "Nenhuma imagem no lote" if not self.batch_images else "Nenhuma imagem válida no lote"
            )
            if self.image_name_callback:
                self.image_name_callback("")
            self._sync_directed_controls()
            self._update_batch_controls_state()
            self._notify_batch_progress()
        self._update_batch_mean_display()

    @staticmethod
    def _scale_directed_slider(value, center, factor, min_val, max_val):
        scaled = center + factor * (value - center)
        return max(min_val, min(max_val, scaled))

    def _current_slider_values(self):
        planta = self._scale_directed_slider(self.slider_planta.get(), 0.5, 2.0, 0.0, 1.0)
        palha = self._scale_directed_slider(self.slider_palha.get(), 0.75, 3.0, 0.0, 1.5)
        return planta, palha

    def upload_image(self):
        if self.batch_mode_var.get():
            self._deactivate_batch_mode()
        self._clear_drive_parcel_queue()
        file_path = filedialog.askopenfilename(filetypes=SUPPORTED_IMAGE_FILETYPES)
        if not file_path:
            return
        self._load_image_from_path(file_path)

    def _load_image_from_path(self, file_path):
        context_title = "Processamento em Lote" if self.batch_mode_var.get() else "Carregamento de Imagem"
        if not os.path.exists(file_path):
            messagebox.showwarning(
                context_title,
                f"Arquivo não encontrado:\n{file_path}"
            )
            return False
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in SUPPORTED_IMAGE_EXTENSIONS:
            messagebox.showwarning(
                context_title,
                "Formato de imagem não suportado. Use arquivos JPG, JPEG ou PNG."
            )
            return False
        img = self._read_image_file(file_path)
        if img is None:
            messagebox.showwarning(
                context_title,
                f"Não foi possível abrir a imagem:\n{os.path.basename(file_path)}"
            )
            return False
        img = self._apply_reference_quality(img)
        img = self._ensure_horizontal_orientation(img)

        if self.image_name_callback:
            self.image_name_callback(
                self.batch_display_names.get(file_path, os.path.basename(file_path))
            )

        self.img_original = img
        self.current_image_path = file_path
        self._image_is_cropped = False
        self._directed_committed = {"straw": 0, "soil": 0}
        self.indices = None
        self.seg_map = None
        self.base_seg_map = None

        self.canvas_view.display_image(img)
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._reset_metric_vars()
        self.profile_status_var.set("")

        self.canvas_view.clear_discard_areas()
        self.canvas_view.draw_mode = False
        self.canvas_view.show_discard = False
        self.show_discard_var.set(False)
        self._sync_discard_controls()
        if hasattr(self, "crop_mode_var"):
            self.crop_mode_var.set(False)
        self._apply_crop_mode_state(False)

        self.invert_class_var.set(False)
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        self._notify_batch_progress()
        return True

    def _read_image_file(self, file_path):
        try:
            data = np.fromfile(file_path, dtype=np.uint8)
        except OSError:
            return None
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)

    def generate_indices(self):
        if self.img_original is None:
            return
        if not self.directed_engine.is_ready():
            self._update_directed_status()
            return
        if self.indices is None:
            self.indices = compute_all_indices(self.img_original)
        self.update_realtime()

    def update_realtime(self, *args):
        if self.img_original is None or self.indices is None or not self.directed_engine.is_ready():
            return
        sens_planta, bias_palha = self._current_slider_values()
        seg_map, _ = adjust_segmentation(
            self.img_original,
            self.indices,
            sens_planta=sens_planta,
            bias_palha=bias_palha,
            limpeza=self.slider_limpeza.get()
        )
        self._apply_new_base_segmentation(seg_map)
        self._show_overlay_view()
        self.update_metrics_display()

    def update_metrics(self, metrics):
        self.metric_vars["planta"].set(f"{metrics.get('planta_%', 0)}%")
        self.metric_vars["palha"].set(f"{metrics.get('palha_%', 0)}%")
        self.metric_vars["solo"].set(f"{metrics.get('solo_%', 0)}%")

        descarte_val = metrics.get("descarte_%", 0)
        if descarte_val > 0:
            self.metric_vars["descarte"].set(f"{descarte_val}%")
            if not self.descarte_row.winfo_ismapped():
                self.descarte_row.pack(fill="x", pady=2)
        else:
            self.metric_vars["descarte"].set("0%")
            if self.descarte_row.winfo_ismapped():
                self.descarte_row.pack_forget()

    def _on_ignore_straw_toggle(self):
        self._update_palha_metric_visibility()
        self.update_metrics_display()
        self._update_batch_mean_display()
        self._sync_directed_controls()
        self._update_directed_status()

    def _update_palha_metric_visibility(self):
        if not hasattr(self, "palha_row"):
            return
        if self.ignore_straw_var.get():
            if self.palha_row.winfo_manager():
                self.palha_row.pack_forget()
            if self.batch_mean_palha_row.winfo_manager():
                self.batch_mean_palha_row.pack_forget()
        else:
            if not self.palha_row.winfo_manager():
                kwargs = {"fill": "x", "pady": 2}
                if hasattr(self, "solo_row") and self.solo_row.winfo_manager():
                    kwargs["before"] = self.solo_row
                self.palha_row.pack(**kwargs)
            if not self.batch_mean_palha_row.winfo_manager():
                self.batch_mean_palha_row.pack(
                    fill="x", pady=2, before=self.batch_mean_solo_row
                )

    def _invert_metrics_for_display(self, metrics: dict) -> dict:
        if metrics is None:
            return metrics
        m = dict(metrics)
        if "solo_%" in m and "palha_%" in m:
            solo = m["solo_%"]
            palha = m["palha_%"]
            m["solo_%"] = palha
            m["palha_%"] = solo
        return m

    def _merge_straw_into_soil(self, metrics):
        if metrics is None or not self.ignore_straw_var.get():
            return metrics
        merged = dict(metrics)
        try:
            straw_val = float(merged.get("palha_%", 0) or 0)
            soil_val = float(merged.get("solo_%", 0) or 0)
        except (TypeError, ValueError):
            return merged
        merged["solo_%"] = round(max(min(soil_val + straw_val, 100.0), 0.0), 2)
        merged["palha_%"] = 0.0
        return merged

    def update_metrics_display(self):
        if self.seg_map is None:
            return

        if self.canvas_view.discard_mask is not None:
            metrics = calculate_percentages_with_discard(self.seg_map, self.canvas_view.discard_mask)
        else:
            from utils.metrics import calculate_percentages
            metrics = calculate_percentages(self.seg_map)

        if self.invert_class_var.get():
            metrics = self._invert_metrics_for_display(metrics)
        metrics = self._merge_straw_into_soil(metrics)

        self.update_metrics(metrics)
        self._update_palha_metric_visibility()

    def _get_display_seg_map(self):
        if self.seg_map is None:
            return None
        if not self.ignore_straw_var.get():
            return self.seg_map
        display_map = self.seg_map.copy()
        display_map[display_map == 1] = 0
        return display_map

    def _on_canvas_crop(self, cropped_img):
        self.img_original = cropped_img.copy()
        self._image_is_cropped = True
        self._directed_committed = {"straw": 0, "soil": 0}
        self.indices = None
        self.seg_map = None
        self.base_seg_map = None
        self._reset_metric_vars()
        self.canvas_view.clear_directed_selections()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()

    def open_export_options(self):
        if self.batch_mode_var.get() and self.batch_images:
            if not self.directed_engine.is_ready():
                messagebox.showwarning(
                    "Salvar Processamento",
                    "Conclua a calibração direcionada antes de exportar o lote."
                )
                return
        elif self.img_original is None or self.seg_map is None:
            messagebox.showwarning(
                "Salvar Processamento",
                "Carregue e processe uma imagem antes de salvar."
            )
            return

        dialog = tk.Toplevel(self)
        dialog.title("Salvar Processamento")
        dialog.transient(self.winfo_toplevel())
        dialog.resizable(False, False)
        dialog.grab_set()

        is_batch = bool(self.batch_mode_var.get() and self.batch_images)
        save_png_var = tk.BooleanVar(value=True)
        save_excel_var = tk.BooleanVar(value=False)
        save_csv_var = tk.BooleanVar(value=is_batch)
        individual_var = tk.BooleanVar(value=True)
        grouped_var = tk.BooleanVar(value=False)
        comparison_var = tk.BooleanVar(value=False)
        footer_var = tk.BooleanVar(value=self.save_with_footer_var.get())
        ignore_straw_var = tk.BooleanVar(value=self.ignore_straw_var.get())

        body = ttk.Frame(dialog, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="O que deseja salvar?").pack(anchor="w")
        ttk.Checkbutton(body, text="Imagens em PNG", variable=save_png_var).pack(anchor="w", padx=(8, 0), pady=2)
        ttk.Checkbutton(body, text="Planilha do Excel", variable=save_excel_var).pack(anchor="w", padx=(8, 0), pady=2)
        ttk.Checkbutton(
            body, text="Dados CSV para análise", variable=save_csv_var,
            state="normal" if is_batch else "disabled"
        ).pack(anchor="w", padx=(8, 0), pady=2)

        ttk.Separator(body).pack(fill="x", pady=10)
        ttk.Label(body, text="Opções das imagens").pack(anchor="w")
        ttk.Checkbutton(body, text="Salvar com rodapé", variable=footer_var).pack(anchor="w", padx=(8, 0), pady=2)
        ttk.Checkbutton(body, text="Desconsiderar palhada", variable=ignore_straw_var).pack(anchor="w", padx=(8, 0), pady=2)

        ttk.Separator(body).pack(fill="x", pady=10)
        ttk.Label(body, text="Organização das imagens").pack(anchor="w")
        ttk.Checkbutton(
            body,
            text="Salvar imagens individualmente",
            variable=individual_var
        ).pack(anchor="w", padx=(8, 0), pady=2)
        ttk.Checkbutton(
            body,
            text="Agrupar imagens processadas (10 por folha A4)",
            variable=grouped_var,
            state="normal" if is_batch else "disabled"
        ).pack(anchor="w", padx=(8, 0), pady=2)
        ttk.Checkbutton(
            body,
            text="Agrupar imagens comparativas (até 4 por folha A4)",
            variable=comparison_var
        ).pack(anchor="w", padx=(8, 0), pady=2)
        if not is_batch:
            ttk.Label(body, text="A opção A4 fica disponível ao carregar um lote.").pack(anchor="w", padx=(8, 0))

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(14, 0))

        def submit():
            if not any((save_png_var.get(), save_excel_var.get(), save_csv_var.get())):
                messagebox.showwarning("Salvar Processamento", "Selecione ao menos um formato para salvar.", parent=dialog)
                return
            if save_png_var.get() and not any((individual_var.get(), grouped_var.get(), comparison_var.get())):
                messagebox.showwarning("Salvar Processamento", "Selecione ao menos uma organização das imagens.", parent=dialog)
                return
            options = {
                "save_png": save_png_var.get(),
                "save_excel": save_excel_var.get(),
                "save_csv": save_csv_var.get(),
                "individual": individual_var.get(),
                "grouped": grouped_var.get(),
                "comparison": comparison_var.get(),
                "footer": footer_var.get(),
                "ignore_straw": ignore_straw_var.get()
            }
            dialog.destroy()
            self._export_processing(options)

        ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Continuar", command=submit).pack(side="right")
        dialog.bind("<Return>", lambda event: submit())
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        dialog.update_idletasks()
        x = self.winfo_toplevel().winfo_rootx() + (self.winfo_toplevel().winfo_width() - dialog.winfo_width()) // 2
        y = self.winfo_toplevel().winfo_rooty() + (self.winfo_toplevel().winfo_height() - dialog.winfo_height()) // 2
        dialog.geometry(f"+{x}+{y}")
        dialog.wait_window()

    def _get_export_items(self):
        if self.batch_mode_var.get() and self.batch_images:
            signature = self._current_batch_results_signature()
            if signature == self._batch_results_signature and self.processed_batch_results:
                return self.processed_batch_results
            items = []
            sens_planta, bias_palha = self._current_slider_values()
            for file_path in self.batch_images:
                result = self._classify_batch_image(file_path, sens_planta, bias_palha)
                if result is not None:
                    items.append(result)
            return items
        if self.img_original is None or self.seg_map is None:
            return []
        discard_mask = getattr(self.canvas_view, "discard_mask", None)
        return [(os.path.basename(self.current_image_path or "imagem"), self.img_original.copy(), self.seg_map.copy(), discard_mask)]

    def _current_batch_results_signature(self):
        if not self.directed_engine.is_ready():
            return None
        sens_planta, bias_palha = self._current_slider_values()
        return (
            tuple(self.batch_images),
            sens_planta,
            bias_palha,
            float(self.slider_limpeza.get()),
            bool(self.reduce_quality_var.get()),
            json.dumps(self.directed_engine.export_profile(), sort_keys=True)
        )

    def _classify_batch_image(self, file_path, sens_planta, bias_palha):
        detail = self._classify_batch_image_details(file_path, sens_planta, bias_palha)
        return detail[0] if detail is not None else None

    def _classify_batch_image_details(self, file_path, sens_planta, bias_palha):
        img = self._read_image_file(file_path)
        if img is None:
            return None
        img = self._ensure_horizontal_orientation(self._apply_reference_quality(img))
        indices = compute_all_indices(img)
        base_map, _ = adjust_segmentation(
            img,
            indices,
            sens_planta=sens_planta,
            bias_palha=bias_palha,
            limpeza=self.slider_limpeza.get()
        )
        seg_map = self.directed_engine.apply(img, base_map, bias_palha=bias_palha)
        item = (
            self.batch_display_names.get(file_path, os.path.basename(file_path)),
            img, seg_map, None,
        )
        return item, indices, base_map

    def _restore_processed_batch_image(self, file_path):
        if self._batch_results_signature != self._current_batch_results_signature():
            return False
        details = self.processed_batch_details.get(os.path.abspath(file_path))
        if details is None:
            return False
        img, indices, base_map, seg_map = details
        self.img_original = img.copy()
        self.indices = indices
        self.base_seg_map = base_map.copy()
        self.seg_map = seg_map.copy()
        self.change_view_mode()
        self.update_metrics_display()
        return True

    def process_all_batch_images(self):
        if not self.batch_images:
            messagebox.showwarning(
                "Processar todas",
                "Carregue um lote de imagens antes de iniciar o processamento."
            )
            return
        if not self.directed_engine.is_ready():
            messagebox.showwarning(
                "Processar todas",
                "Conclua a calibração direcionada antes de processar o lote."
            )
            return

        results = []
        details_by_path = {}
        skipped = []
        total = len(self.batch_images)
        sens_planta, bias_palha = self._current_slider_values()
        previous_info = self.batch_info_var.get()
        self.btn_process_all.config(state="disabled")
        self._batch_fully_processed = False
        progress_dialog = tk.Toplevel(self)
        progress_dialog.title("Processando lote")
        progress_dialog.transient(self.winfo_toplevel())
        progress_dialog.resizable(False, False)
        progress_dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        progress_body = ttk.Frame(progress_dialog, padding=20)
        progress_body.pack(fill="both", expand=True)
        progress_text = tk.StringVar(value=f"Processando imagem 1 de {total}...")
        ttk.Label(progress_body, textvariable=progress_text).pack(anchor="w", pady=(0, 10))
        progress_bar = ttk.Progressbar(progress_body, mode="determinate", maximum=total, length=340)
        progress_bar.pack(fill="x")
        progress_dialog.update_idletasks()
        parent_window = self.winfo_toplevel()
        x = parent_window.winfo_rootx() + (parent_window.winfo_width() - progress_dialog.winfo_width()) // 2
        y = parent_window.winfo_rooty() + (parent_window.winfo_height() - progress_dialog.winfo_height()) // 2
        progress_dialog.geometry(f"+{x}+{y}")
        progress_dialog.lift()
        progress_dialog.update_idletasks()
        try:
            for index, file_path in enumerate(self.batch_images, start=1):
                status = f"Processando imagem {index} de {total}..."
                self.batch_info_var.set(status)
                progress_text.set(status)
                progress_dialog.update_idletasks()
                detail = self._classify_batch_image_details(file_path, sens_planta, bias_palha)
                if detail is None:
                    skipped.append(os.path.basename(file_path))
                else:
                    result, indices, base_map = detail
                    results.append(result)
                    details_by_path[os.path.abspath(file_path)] = (
                        result[1], indices, base_map, result[2]
                    )
                progress_bar["value"] = index
                progress_dialog.update_idletasks()

            self.processed_batch_results = results
            self.processed_batch_details = details_by_path
            self._batch_results_signature = self._current_batch_results_signature()
            self._update_batch_mean_display()
            self._batch_completed = True
            self._batch_fully_processed = True
            if self.current_image_path:
                self._restore_processed_batch_image(self.current_image_path)
            self.batch_info_var.set(f"Processamento concluído ({len(results)}/{total})")
            progress_dialog.destroy()
            if skipped:
                messagebox.showwarning(
                    "Processar todas",
                    f"{len(results)} de {total} imagens processadas.\n"
                    f"{len(skipped)} imagem(ns) inválida(s) foram ignoradas."
                )
            else:
                messagebox.showinfo(
                    "Processar todas",
                    f"Processamento concluído para {len(results)} imagem(ns)."
                )
        except Exception as exc:
            self.processed_batch_results = []
            self.processed_batch_details = {}
            self._batch_results_signature = None
            self._update_batch_mean_display()
            self.batch_info_var.set(previous_info)
            if progress_dialog.winfo_exists():
                progress_dialog.destroy()
            messagebox.showerror("Processar todas", f"O processamento do lote falhou.\n{exc}")
        finally:
            if progress_dialog.winfo_exists():
                progress_dialog.destroy()
            self._sync_directed_controls()

    def _export_processing(self, options):
        is_batch = bool(self.batch_mode_var.get() and self.batch_images)
        batch_name = os.path.basename(os.path.normpath(self.batch_folder_path)) if is_batch else ""
        processed_folder_name = f"{batch_name or 'lote'}_processado" if is_batch else ""
        folder = None
        if options["save_png"] or options["save_excel"]:
            folder = filedialog.askdirectory(title="Pasta para imagens e planilha")
            if not folder:
                return
            if is_batch:
                folder = os.path.join(folder, processed_folder_name)
        csv_path = None
        if options.get("save_csv"):
            data_folder = filedialog.askdirectory(title="Pasta para os CSVs de análise")
            if not data_folder:
                return
            if is_batch:
                data_folder = os.path.join(data_folder, processed_folder_name)
            csv_name = (batch_name or os.path.basename(os.path.normpath(self.batch_folder_path))) + ".csv"
            csv_path = os.path.join(data_folder, csv_name)
            if os.path.exists(csv_path) and not messagebox.askyesno(
                "Salvar Processamento", f"O arquivo {csv_name} já existe. Substituir?"
            ):
                return
        try:
            items = self._get_export_items()
            if not items:
                messagebox.showwarning("Salvar Processamento", "Nenhuma imagem válida para exportar.")
                return

            for output_folder in (folder, os.path.dirname(csv_path) if csv_path else None):
                if output_folder:
                    os.makedirs(output_folder, exist_ok=True)

            if options["save_png"]:
                if options["individual"]:
                    self._save_individual_pngs(items, folder, options)
                if options["grouped"]:
                    self._save_grouped_a4(items, folder, options)
                if options["comparison"]:
                    self._save_comparison_a4(items, folder, options)
            if options["save_excel"] or csv_path:
                metrics_rows = self._build_export_metrics(items, options["ignore_straw"])
                if options["save_excel"]:
                    self._save_export_workbook(metrics_rows, folder)
                if csv_path:
                    self._save_export_csv(metrics_rows, csv_path)

            self.save_with_footer_var.set(options["footer"])
            messagebox.showinfo(
                "Salvar Processamento",
                f"Exportação concluída: {len(items)} imagem(ns)."
            )
        except Exception as exc:
            messagebox.showerror("Salvar Processamento", f"Não foi possível concluir a exportação.\n{exc}")

    def _save_individual_pngs(self, items, folder, options):
        for index, (name, img, seg_map, discard_mask) in enumerate(items, start=1):
            stem = os.path.splitext(name)[0] or f"imagem_{index:03d}"
            destination = self._unique_export_path(folder, f"{stem}_processada.png")
            self._write_export_png(destination, img, seg_map, discard_mask, options)

    @staticmethod
    def _unique_export_path(folder, filename):
        path = os.path.join(folder, filename)
        if not os.path.exists(path):
            return path
        stem, extension = os.path.splitext(filename)
        suffix = 2
        while os.path.exists(os.path.join(folder, f"{stem}_{suffix}{extension}")):
            suffix += 1
        return os.path.join(folder, f"{stem}_{suffix}{extension}")

    def _write_export_png(self, destination, img, seg_map, discard_mask, options):
        previous = {
            "img_original": self.img_original,
            "seg_map": self.seg_map,
            "ignore_straw": self.ignore_straw_var.get(),
            "footer": self.save_with_footer_var.get(),
            "discard_mask": self.canvas_view.discard_mask
        }
        try:
            self.img_original = img
            self.seg_map = seg_map
            self.ignore_straw_var.set(options["ignore_straw"])
            self.save_with_footer_var.set(options["footer"])
            self.canvas_view.discard_mask = discard_mask
            self.save_result(destination)
        finally:
            self.img_original = previous["img_original"]
            self.seg_map = previous["seg_map"]
            self.ignore_straw_var.set(previous["ignore_straw"])
            self.save_with_footer_var.set(previous["footer"])
            self.canvas_view.discard_mask = previous["discard_mask"]

    def _save_grouped_a4(self, items, folder, options):
        page_size = (2480, 3508)  # A4 a 300 dpi
        margin = 30
        gap = 20
        columns = 2
        cell_w = (page_size[0] - 2 * margin - gap) // columns
        cell_h = (page_size[1] - 2 * margin - 4 * gap) // 5
        try:
            label_font = ImageFont.truetype("arial.ttf", 30)
        except (OSError, IOError):
            try:
                label_font = ImageFont.truetype("DejaVuSans.ttf", 30)
            except (OSError, IOError):
                label_font = ImageFont.load_default()

        def measure_label(text):
            try:
                return draw.textbbox((0, 0), text, font=label_font)[2]
            except AttributeError:
                return draw.textsize(text, font=label_font)[0]

        with tempfile.TemporaryDirectory(prefix="backgroundrgb_export_") as temp_dir:
            for page_number, start in enumerate(range(0, len(items), 10), start=1):
                page = Image.new("RGB", page_size, "white")
                draw = ImageDraw.Draw(page)
                for offset, item in enumerate(items[start:start + 10]):
                    name, img, seg_map, discard_mask = item
                    temp_path = os.path.join(temp_dir, f"img_{start + offset:05d}.png")
                    self._write_export_png(temp_path, img, seg_map, discard_mask, options)
                    with Image.open(temp_path) as opened:
                        rendered = opened.convert("RGB")
                    col = offset % columns
                    row = offset // columns
                    x = margin + col * (cell_w + gap)
                    y = margin + row * (cell_h + gap)
                    label_h = 48
                    resampling = getattr(Image, "Resampling", Image)
                    rendered.thumbnail((cell_w, cell_h - label_h), resampling.LANCZOS)
                    image_x = x + (cell_w - rendered.width) // 2
                    image_y = y + (cell_h - label_h - rendered.height) // 2
                    page.paste(rendered, (image_x, image_y))
                    label = os.path.basename(name)
                    max_label_width = cell_w - 12
                    while label and measure_label(label) > max_label_width:
                        label = label[:-4] + "..." if len(label) > 4 else label[:-1]
                    draw.text(
                        (x + 4, y + cell_h - label_h + 8),
                        label,
                        fill="black",
                        font=label_font
                    )
                page_path = self._unique_export_path(folder, f"processamento_A4_{page_number:03d}.png")
                page.save(page_path, dpi=(300, 300))

    def _save_comparison_a4(self, items, folder, options):
        page_size = (2480, 3508)  # A4 retrato a 300 dpi
        margin = 30
        row_gap = 20
        image_gap = 20
        row_h = (page_size[1] - 2 * margin - 3 * row_gap) // 4
        image_w = (page_size[0] - 2 * margin - image_gap) // 2
        label_h = 64
        image_h = row_h - label_h
        font = self._load_export_font(30)
        small_font = self._load_export_font(26)
        resampling = getattr(Image, "Resampling", Image).LANCZOS

        def draw_text(draw, position, text, selected_font):
            draw.text(position, text, fill="black", font=selected_font)

        with tempfile.TemporaryDirectory(prefix="backgroundrgb_compare_") as temp_dir:
            for page_number, start in enumerate(range(0, len(items), 4), start=1):
                page = Image.new("RGB", page_size, "white")
                draw = ImageDraw.Draw(page)
                for offset, (name, img, seg_map, _discard_mask) in enumerate(items[start:start + 4]):
                    row_y = margin + offset * (row_h + row_gap)
                    left_x = margin
                    right_x = margin + image_w + image_gap
                    filename = os.path.basename(name)
                    max_name_width = page_size[0] - 2 * margin
                    while filename and self._measure_export_text(draw, filename, font) > max_name_width:
                        filename = filename[:-4] + "..." if len(filename) > 4 else filename[:-1]
                    draw_text(draw, (left_x + 4, row_y + 2), filename, font)
                    draw_text(draw, (left_x + 4, row_y + 34), "Original", small_font)
                    draw_text(draw, (right_x + 4, row_y + 34), "Mapa", small_font)

                    shown_map = seg_map.copy()
                    if options["ignore_straw"]:
                        shown_map[shown_map == 1] = 0
                    map_bgr = self.create_color_map(
                        shown_map,
                        invert=self.invert_class_var.get()
                    )
                    pair = (
                        cv2.cvtColor(img, cv2.COLOR_BGR2RGB),
                        cv2.cvtColor(map_bgr, cv2.COLOR_BGR2RGB)
                    )
                    for image, x in zip(pair, (left_x, right_x)):
                        rendered = Image.fromarray(image)
                        rendered.thumbnail((image_w, image_h), resampling)
                        image_x = x + (image_w - rendered.width) // 2
                        image_y = row_y + label_h + (image_h - rendered.height) // 2
                        page.paste(rendered, (image_x, image_y))

                page_path = self._unique_export_path(
                    folder,
                    f"comparativo_A4_{page_number:03d}.png"
                )
                page.save(page_path, dpi=(300, 300))

    @staticmethod
    def _load_export_font(size):
        for font_name in ("arial.ttf", "DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(font_name, size)
            except (OSError, IOError):
                continue
        return ImageFont.load_default()

    @staticmethod
    def _measure_export_text(draw, text, font):
        try:
            return draw.textbbox((0, 0), text, font=font)[2]
        except AttributeError:
            return draw.textsize(text, font=font)[0]

    def _build_export_metrics(self, items, ignore_straw):
        rows = []
        for name, img, seg_map, discard_mask in items:
            if discard_mask is not None and getattr(discard_mask, "shape", None) == seg_map.shape:
                metrics = calculate_percentages_with_discard(seg_map, discard_mask)
            else:
                metrics = calculate_percentages(seg_map)
            if self.invert_class_var.get():
                metrics = self._invert_metrics_for_display(metrics)
            if ignore_straw:
                straw = float(metrics.get("palha_%", 0) or 0)
                soil = float(metrics.get("solo_%", 0) or 0)
                metrics = dict(metrics)
                metrics["solo_%"] = round(min(soil + straw, 100.0), 2)
                metrics["palha_%"] = 0.0
            rows.append((name, metrics))
        return rows

    @staticmethod
    def _save_export_csv(rows, path):
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(["Imagem", "Planta (%)", "Palhada (%)", "Solo (%)", "Descarte (%)"])
            for name, metrics in rows:
                writer.writerow([
                    name,
                    metrics.get("planta_%", 0),
                    metrics.get("palha_%", 0),
                    metrics.get("solo_%", 0),
                    metrics.get("descarte_%", 0)
                ])

    @staticmethod
    def _save_export_workbook(rows, folder):
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Classificação"
        worksheet.append(["Imagem", "Planta (%)", "Palhada (%)", "Solo (%)", "Descarte (%)"])
        for name, metrics in rows:
            worksheet.append([
                name,
                metrics.get("planta_%", 0),
                metrics.get("palha_%", 0),
                metrics.get("solo_%", 0),
                metrics.get("descarte_%", 0)
            ])
        for column, width in (("A", 36), ("B", 16), ("C", 16), ("D", 16), ("E", 16)):
            worksheet.column_dimensions[column].width = width
        path = os.path.join(folder, "resultados_classificacao.xlsx")
        if os.path.exists(path):
            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"resultados_classificacao_{timestamp}.xlsx"
            path = os.path.join(folder, filename)
            if os.path.exists(path):
                suffix = 2
                while os.path.exists(os.path.join(folder, f"resultados_classificacao_{timestamp}_{suffix}.xlsx")):
                    suffix += 1
                path = os.path.join(folder, f"resultados_classificacao_{timestamp}_{suffix}.xlsx")
        workbook.save(path)

    def save_result(self, file_path=None):
        if self.seg_map is None or self.img_original is None:
            return

        if file_path is None:
            file_path = filedialog.asksaveasfilename(
                defaultextension=".png",
                filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")]
            )
        if not file_path:
            return

        mode = self.view_mode.get()
        seg_for_display = self._get_display_seg_map()
        if seg_for_display is None:
            seg_for_display = self.seg_map
        if mode == "Original":
            img_to_save = self.img_original.copy()
        elif mode == "Mapa":
            img_to_save = self.create_color_map(
                seg_for_display,
                invert=self.invert_class_var.get()
            ).copy()
        else:  # Overlay
            img_to_save = create_overlay(
                self.img_original,
                seg_for_display,
                invert=self.invert_class_var.get()
            ).copy()

        # --- overlay de descarte, sempre que houver áreas marcadas ---
        discard_mask_src = getattr(self.canvas_view, "discard_mask", None)
        if discard_mask_src is not None and hasattr(discard_mask_src, "size") and discard_mask_src.size > 0:
            mask_resized = cv2.resize(
                discard_mask_src,
                (img_to_save.shape[1], img_to_save.shape[0]),
                interpolation=cv2.INTER_NEAREST
            )
            mask_bool = mask_resized > 0
            if np.any(mask_bool):
                overlay = img_to_save.copy()
                overlay[mask_bool] = (0, 0, 255)
                img_to_save = cv2.addWeighted(overlay, 0.35, img_to_save, 0.65, 0)

        if not self.save_with_footer_var.get():
            cv2.imwrite(file_path, img_to_save)
            return

        # --- mÃ©tricas para rodapÃ© ---
        if discard_mask_src is not None:
            metrics = calculate_percentages_with_discard(self.seg_map, discard_mask_src)
        else:
            metrics = calculate_percentages(self.seg_map)
        if self.invert_class_var.get():
            metrics = self._invert_metrics_for_display(metrics)
        metrics = self._merge_straw_into_soil(metrics)

        # porcentagem de descarte sempre que existir alguma Ã¡rea marcada
        discard_percentage = None
        if (
            discard_mask_src is not None
            and hasattr(discard_mask_src, "size")
            and discard_mask_src.size > 0
        ):
            discard_pixels = int(np.count_nonzero(discard_mask_src))
            if discard_pixels > 0:
                discard_percentage = round((discard_pixels / discard_mask_src.size) * 100, 2)

        # --- rodapÃ© branco mais alto com tipografia reforÃ§ada ---
        h, w, _ = img_to_save.shape
        rodape_h = max(int(h * 0.12), 110)
        rodape = 255 * np.ones((rodape_h, w, 3), dtype=np.uint8)
        final_img = np.vstack((img_to_save, rodape))

        # converter para PIL para usar fonte Arial
        final_img_rgb = cv2.cvtColor(final_img, cv2.COLOR_BGR2RGB)
        final_img_pil = Image.fromarray(final_img_rgb)
        draw = ImageDraw.Draw(final_img_pil)

        def load_arial(size, bold=False):
            font_file = "arialbd.ttf" if bold else "arial.ttf"
            candidates = [font_file, font_file.upper()]
            windir = os.environ.get("WINDIR")
            if windir:
                candidates.extend([
                    os.path.join(windir, "Fonts", font_file),
                    os.path.join(windir, "Fonts", font_file.upper())
                ])
            candidates.extend([
                f"/usr/share/fonts/truetype/msttcorefonts/{font_file}",
                f"/usr/share/fonts/truetype/msttcorefonts/{font_file.upper()}",
                f"/usr/share/fonts/truetype/msttcorefonts/{font_file.capitalize()}"
            ])
            for candidate in candidates:
                if not candidate:
                    continue
                try:
                    return ImageFont.truetype(candidate, size)
                except (OSError, IOError):
                    continue
            return ImageFont.load_default()

        def measure_text(draw_ctx, text, font):
            try:
                bbox = draw_ctx.textbbox((0, 0), text, font=font)
                return bbox[2] - bbox[0], bbox[3] - bbox[1]
            except AttributeError:
                return draw_ctx.textsize(text, font=font)

        legend_font_size = max(28, int(rodape_h * 0.32))
        legend_font = load_arial(legend_font_size, bold=False)
        secondary_font = load_arial(max(22, int(rodape_h * 0.26)), bold=False)
        dev_font = load_arial(max(16, int(rodape_h * 0.2)), bold=False)

        def paste_logo(path, max_height, align="left", margin=0):
            if not path or not os.path.exists(path):
                return {"width": 0, "height": 0, "x": 0, "y": h}
            try:
                logo = Image.open(path).convert("RGBA")
            except (OSError, IOError):
                return {"width": 0, "height": 0, "x": 0, "y": h}
            alpha = logo.getchannel("A")
            logo = Image.new("RGBA", logo.size, (70, 70, 70, 0))
            logo.putalpha(alpha)
            resampling_base = getattr(Image, "Resampling", None)
            if resampling_base is not None and hasattr(resampling_base, "LANCZOS"):
                resample_filter = resampling_base.LANCZOS
            else:
                resample_filter = getattr(Image, "LANCZOS", Image.BICUBIC)
            max_width = max(int(max_height * 1.7), max_height)
            logo.thumbnail((max_width, max_height), resample_filter)
            if align == "left":
                x = margin
            else:
                x = w - logo.width - margin
            x = max(0, min(x, w - logo.width))
            y = h + (rodape_h - logo.height) // 2
            final_img_pil.paste(logo, (x, y), logo)
            return {
                "width": logo.width,
                "height": logo.height,
                "x": x,
                "y": y
            }

        if self.ignore_straw_var.get():
            main_line = (
                "PLANTA {planta:.2f}%   |   SOLO {solo:.2f}%"
                .format(
                    planta=metrics["planta_%"],
                    solo=metrics["solo_%"]
                )
            )
        else:
            main_line = (
                "PLANTA {planta:.2f}%   |   PALHA {palha:.2f}%   |   SOLO {solo:.2f}%"
                .format(
                    planta=metrics["planta_%"],
                    palha=metrics["palha_%"],
                    solo=metrics["solo_%"]
                )
            )

        edge_margin = max(int(w * 0.015), int(rodape_h * 0.08))
        inner_spacing = int(rodape_h * 0.12)
        left_logo_info = paste_logo(
            PRIMARY_LOGO_PATH,
            int(rodape_h * 0.82),
            align="left",
            margin=edge_margin
        )
        right_logo_info = {
            "width": 0,
            "height": 0,
            "x": w - edge_margin,
            "y": h + (rodape_h // 2)
        }

        safe_left = edge_margin + left_logo_info["width"] + inner_spacing
        safe_right = w - (edge_margin + inner_spacing)
        if safe_right <= safe_left:
            safe_left = edge_margin
            safe_right = w - edge_margin
        text_safe_width = max(80, safe_right - safe_left)

        main_w, main_h = measure_text(draw, main_line, legend_font)
        main_x = safe_left + max((text_safe_width - main_w) // 2, 0)
        max_main_x = safe_right - main_w
        if max_main_x < safe_left:
            main_x = safe_left
        else:
            main_x = min(main_x, max_main_x)
        main_y = max(h + int(rodape_h * 0.18), h + int(rodape_h * 0.32) - main_h // 2)
        draw.text((main_x, main_y), main_line, font=legend_font, fill=(0, 0, 0))

        if discard_percentage is not None:
            discard_text = f"DESCARTE {discard_percentage:.2f}%"
            discard_w, discard_h = measure_text(draw, discard_text, secondary_font)
            discard_x = safe_left + max((text_safe_width - discard_w) // 2, 0)
            max_discard_x = safe_right - discard_w
            if max_discard_x < safe_left:
                discard_x = safe_left
            else:
                discard_x = min(discard_x, max_discard_x)
            discard_y = min(
                h + rodape_h - discard_h - int(rodape_h * 0.15),
                main_y + main_h + int(rodape_h * 0.12)
            )
            draw.text(
                (discard_x, discard_y),
                discard_text,
                font=secondary_font,
                fill=(0, 0, 0)
            )

        dev_text = "DEV Thiagoscocco 2026"
        dev_w, dev_h = measure_text(draw, dev_text, dev_font)
        dev_x = w - dev_w - max(edge_margin, int(rodape_h * 0.05))
        logo_bottom = right_logo_info["y"] + right_logo_info["height"]
        dev_y_limit = h + rodape_h - dev_h - int(rodape_h * 0.05)
        dev_y = max(logo_bottom + int(rodape_h * 0.02), h + int(rodape_h * 0.55))
        dev_y = min(dev_y, dev_y_limit)
        draw.text((dev_x, dev_y), dev_text, font=dev_font, fill=(70, 70, 70))

        final_img_bgr = cv2.cvtColor(np.array(final_img_pil), cv2.COLOR_RGB2BGR)
        cv2.imwrite(file_path, final_img_bgr)

    # ------------------------------------------------------------------
    # EDIÃ‡ÃƒO DE ÃREAS / DESCARTE
    # ------------------------------------------------------------------
    def activate_discard_mode(self):
        if self.img_original is None:
            return
        self.canvas_view.draw_mode = True

    def undo_discard(self):
        self.canvas_view.undo_last_discard()

    def clear_discard(self):
        self.canvas_view.clear_discard_areas()

    def toggle_show_discard(self):
        show = self.show_discard_var.get()
        self.canvas_view.show_discard = show
        self.canvas_view.draw_mode = show
        self.canvas_view.set_discard_tool(self.discard_tool_var.get())
        self._sync_discard_controls()
        self.canvas_view.redraw_with_overlays()
        self.update_metrics_display()

    def _on_discard_tool_change(self):
        self.canvas_view.set_discard_tool(self.discard_tool_var.get())
        self._sync_discard_controls()

    def _on_brush_size_change(self, value):
        self.canvas_view.set_brush_size(value)
        self.brush_size_var.set(f"{self.canvas_view.brush_size} px")

    def _sync_discard_controls(self):
        enabled = self.show_discard_var.get() and self.discard_tool_var.get() == "brush"
        self.slider_brush_size.config(state="normal" if enabled else "disabled")

    def apply_correction(self):
        self.update_metrics_display()

    def _apply_crop_mode_state(self, enabled: bool):
        if enabled:
            self.canvas_view.activate_crop_mode()
        else:
            if hasattr(self.canvas_view, "deactivate_crop_mode"):
                self.canvas_view.deactivate_crop_mode()
            else:
                self.canvas_view.cancel_crop_selection()
                self.canvas_view.crop_mode = False

    def _toggle_crop_mode(self):
        self._apply_crop_mode_state(self.crop_mode_var.get())


    # ------------------------------------------------------------------
    # CLASSIFICAÇÃO DIRECIONADA
    # ------------------------------------------------------------------
    def _sync_directed_controls(self):
        has_image = self.img_original is not None
        ready = self.directed_engine.is_ready()
        for button in (self.btn_select_straw, self.btn_select_soil):
            button.config(state="normal" if has_image else "disabled")
        self.btn_reset_directed.config(
            state="normal" if has_image or any(self.directed_counts.values()) else "disabled"
        )
        self.btn_process.config(state="normal" if has_image and ready else "disabled")
        can_process_all = bool(self.batch_mode_var.get() and self.batch_images and ready)
        if getattr(self, "btn_process_all", None) is not None:
            self.btn_process_all.config(state="normal" if can_process_all else "disabled")

    def _toggle_finish_button(self, target, show):
        button = self.btn_finish_straw if target == "straw" else self.btn_finish_soil
        if show:
            if not button.winfo_manager():
                button.pack(side="left", padx=(6, 0))
        else:
            if button.winfo_manager():
                button.pack_forget()

    def _start_directed_selection(self, target):
        if self.img_original is None:
            return
        self.canvas_view.finish_directed_selection()
        self.canvas_view.start_directed_selection(target)
        other = "soil" if target == "straw" else "straw"
        self._toggle_finish_button(other, False)
        self._toggle_finish_button(target, True)

    def _finish_directed_selection(self, target):
        if self.img_original is None:
            return
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button(target, False)
        if not self._commit_directed_selections(target):
            self._update_directed_status()
            return
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        if self.directed_engine.is_ready():
            self.generate_indices()
        else:
            self._clear_classification()

    def _commit_directed_selections(self, target):
        rectangles = self.canvas_view.get_directed_rectangles(target)
        start = min(self._directed_committed[target], len(rectangles))
        if start == len(rectangles):
            return False
        previous_count = self.directed_engine.sample_count(target)
        count = self.directed_engine.add_samples(
            self.img_original, rectangles[start:], target
        )
        self._directed_committed[target] = len(rectangles)
        self.directed_counts[target] = count
        return count > previous_count

    def _clear_classification(self):
        self.indices = None
        self.base_seg_map = None
        self.seg_map = None
        self._reset_metric_vars()
        if self.img_original is not None:
            self.canvas_view.display_array(self.img_original)

    def _reset_directed_samples(self):
        self.directed_engine.reset()
        self.directed_counts = {"straw": 0, "soil": 0}
        self.batch_calibration_selections.clear()
        self._directed_committed = {"straw": 0, "soil": 0}
        self.canvas_view.clear_directed_selections()
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._clear_classification()
        self.profile_status_var.set("")
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()

    def _update_directed_status(self):
        if self.directed_engine.is_ready():
            message = "Calibração pronta"
        elif self.directed_counts["straw"]:
            message = "Palhada calibrada"
        elif self.directed_counts["soil"]:
            message = "Solo calibrado"
        else:
            message = "Calibração pendente"
        if any(self.directed_counts.values()):
            straw = f"{self.directed_counts['straw']:,}".replace(",", ".")
            soil = f"{self.directed_counts['soil']:,}".replace(",", ".")
            message += f"\nPalhada: {straw} px | Solo: {soil} px"
        self.directed_status_var.set(message)

    def _notify_calibration_status(self):
        if callable(self.calibration_status_callback):
            self.calibration_status_callback(self.directed_engine.is_ready())

    def _apply_new_base_segmentation(self, seg_map):
        self.base_seg_map = seg_map.copy() if seg_map is not None else None
        self._recompute_active_segmentation()

    def _recompute_active_segmentation(self):
        if self.base_seg_map is None or not self.directed_engine.is_ready():
            self.seg_map = None
            return False
        _, bias_palha = self._current_slider_values()
        self.seg_map = self.directed_engine.apply(
            self.img_original,
            self.base_seg_map,
            bias_palha=bias_palha
        )
        return True

    def _show_overlay_view(self):
        if self.view_mode.get() not in ("Overlay", "Original", "Mapa"):
            self.view_mode.set("Overlay")
        self.change_view_mode()

    # ------------------------------------------------------------------
    # MODOS ESPECIAIS
    # ------------------------------------------------------------------
    def _on_invert_toggle(self):
        if self.invert_class_var.get():  # usuÃ¡rio acabou de marcar
            resposta = messagebox.askyesno(
                "Inverter classificação solo/palha",
                "Este modo inverte as porcentagens e as cores de solo e palha na exibiÃ§Ã£o dos resultados.\n\n"
                "Recomendado apenas em situaÃ§Ãµes em que o solo estÃ¡ mais claro/brilhante que a palha,\n"
                "o que pode confundir a leitura visual.\n\n"
                "A inversÃ£o NÃƒO altera o processamento interno dos pixels, apenas os valores e cores mostrados.\n\n"
                "Deseja ativar mesmo assim?"
            )
            if not resposta:
                self.invert_class_var.set(False)
                return

        # Recalcular mÃ©tricas exibidas (e canvas serÃ¡ atualizado via change_view_mode/update_realtime)
        self.update_metrics_display()
        self._update_batch_mean_display()
        self.change_view_mode()

    def set_view_mode(self, mode: str):
        if mode not in ("Overlay", "Original", "Mapa"):
            return

        self.view_mode.set(mode)
        self.change_view_mode()

    def change_view_mode(self, event=None):
        if self.img_original is None or self.seg_map is None:
            return

        mode = self.view_mode.get()
        seg_for_display = self._get_display_seg_map()
        if seg_for_display is None:
            seg_for_display = self.seg_map
        if mode == "Original":
            self.canvas_view.display_image(self.img_original)

        elif mode == "Overlay":
            img_overlay = create_overlay(
                self.img_original,
                seg_for_display,
                invert=self.invert_class_var.get()
            )
            self.canvas_view.display_array(img_overlay)

        elif mode == "Mapa":
            img_color = self.create_color_map(
                seg_for_display,
                invert=self.invert_class_var.get()
            ).copy()
            self.canvas_view.display_array(img_color)

    def create_color_map(self, seg_map, invert=False):
        # cores em BGR (OpenCV)
        if not invert:
            color_map = {
                0: (42, 42, 165),   # solo (marrom/azulado)
                1: (0, 255, 255),   # palha (amarelo)
                2: (0, 200, 0)      # planta (verde)
            }
        else:
            color_map = {
                0: (0, 255, 255),   # solo mostrado como palha
                1: (42, 42, 165),   # palha mostrada como solo
                2: (0, 200, 0)      # planta igual
            }

        h, w = seg_map.shape
        mapa = np.zeros((h, w, 3), np.uint8)
        for cls, color in color_map.items():
            mapa[seg_map == cls] = color
        return mapa
