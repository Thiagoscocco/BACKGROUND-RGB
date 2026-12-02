import tkinter as tk
from tkinter import ttk

from backgroundrgb.core.directed_classification import DirectedClassificationEngine
from backgroundrgb.ui.controls.batch import BatchMixin
from backgroundrgb.ui.controls.calibration import CalibrationMixin
from backgroundrgb.ui.controls.drive import DriveMixin
from backgroundrgb.ui.controls.export import ExportMixin
from backgroundrgb.ui.controls.filmstrip import FilmstripMixin
from backgroundrgb.ui.controls.image_loading import ImageLoadingMixin
from backgroundrgb.ui.controls.metrics_display import MetricsDisplayMixin
from backgroundrgb.ui.controls.processing import ProcessingMixin
from backgroundrgb.ui.controls.status import StatusMixin
from backgroundrgb.ui.controls.toolbar import ToolbarMixin
from backgroundrgb.ui.controls.tools import CROP_ASPECTS, ToolsMixin
from backgroundrgb.ui.controls.view import ViewMixin
from backgroundrgb.ui.theme import CLASS_COLORS, CONTROLS_TEXT_WRAP, THEME_PALETTES
from backgroundrgb.ui.widgets.scroll_frame import ScrollFrame


class ControlsFrame(
    ImageLoadingMixin,
    ProcessingMixin,
    CalibrationMixin,
    BatchMixin,
    DriveMixin,
    MetricsDisplayMixin,
    ViewMixin,
    ToolsMixin,
    ExportMixin,
    ToolbarMixin,
    FilmstripMixin,
    StatusMixin,
    ttk.Frame,
):
    def __init__(self, parent, canvas_view, icons, regions):
        super().__init__(parent)
        self.canvas_view = canvas_view
        self.icons = icons
        self.compare_view = regions["compare"]
        self._palette = THEME_PALETTES["light"]
        self._scroll_frames = []
        self.img_original = None
        self.indices = None
        self.seg_map = None
        self.base_seg_map = None
        self.canvas_view.on_crop_callback = self._on_canvas_crop
        self.canvas_view.on_discard_change = self.update_metrics_display
        self.canvas_view.on_history_change = self._sync_history_controls
        self.canvas_view.on_pointer = self._on_canvas_pointer
        self.canvas_view.view_listeners.append(self._on_canvas_view_change)
        self.directed_engine = DirectedClassificationEngine()
        self.directed_counts = {"straw": 0, "soil": 0}
        self.directed_status_var = tk.StringVar(value="Calibração pendente")
        self.sample_count_vars = {"straw": tk.StringVar(value="0 px"), "soil": tk.StringVar(value="0 px")}
        self.profile_status_var = tk.StringVar(value="")
        self._applying_sensitivity = False
        self.plant_adjustment_var = tk.StringVar(value="0.50")
        self.straw_adjustment_var = tk.StringVar(value="0.75")
        self.cleanup_adjustment_var = tk.StringVar(value="1.00")
        self.batch_mode_var = tk.BooleanVar(value=False)
        self.batch_folder_path = ""
        self.batch_info_var = tk.StringVar(value="Nenhuma pasta selecionada")
        self.batch_images = []
        self.batch_display_names = {}
        self.drive_parcels = []
        self.active_drive_parcel_index = None
        self.drive_client = None
        self._drive_connecting = False
        self.drive_status_var = tk.StringVar(value="Google Drive: verificando…")
        self.active_calibration_name = None
        self._recent_calibration_paths = []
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
        self.invert_class_var = tk.BooleanVar(value=False)
        self.reduce_quality_var = tk.BooleanVar(value=False)
        self.save_with_footer_var = tk.BooleanVar(value=False)
        self.view_mode = tk.StringVar(value="Overlay")
        self.compare_with_var = tk.StringVar(value="Mapa")
        self.compare_labels = [
            ttk.Label(canvas_view, text="Original", style="Status.TLabel", padding=(6, 2)),
            ttk.Label(self.compare_view, textvariable=self.compare_with_var, style="Status.TLabel", padding=(6, 2)),
        ]
        self.overlay_opacity_var = tk.DoubleVar(value=35)
        self.tool_var = tk.StringVar(value="move")
        self.crop_aspect_var = tk.StringVar(value="Livre")
        self.brush_size_var = tk.StringVar(value="40 px")
        self.result_scope_var = tk.StringVar(value="Imagem")
        self.metric_vars = {key: tk.StringVar(value="0%") for key in ("planta", "palha", "solo", "descarte")}
        self.batch_mean_vars = {key: tk.StringVar(value="0%") for key in ("planta", "palha", "solo")}
        self.batch_mean_status_var = tk.StringVar(value="Processe o lote para ver a média.")

        self._build_toolbar(regions["toolbar"])
        self._build_tool_rail(regions["rail"])
        self._build_view_bar(regions["viewbar"])
        self._build_filmstrip(regions["filmstrip"])
        self._build_status(regions["status"])
        self._build_inspector()

        self._apply_slider_snapshot({"planta": 0.5, "palha": 0.75, "limpeza": 1.0})
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        self._update_batch_controls_state()
        self._on_tool_change()
        self._sync_history_controls()
        self._sync_view_bar()
        self._refresh_export_options()
        self._refresh_result_card()
        # conecta ao Drive em segundo plano usando o login salvo, se houver
        self.after(300, self._auto_connect_drive)

    # ------------------------------------------------------------------
    # Painel direito
    # ------------------------------------------------------------------
    def _build_inspector(self):
        self.result_card = ttk.Frame(self, style="Card.TFrame", padding=14)
        self.result_card.pack(side="top", fill="x", pady=(0, 10))
        self._build_result_card(self.result_card)
        self.inspector_tabs = ttk.Notebook(self)
        self.inspector_tabs.pack(fill="both", expand=True)
        self._build_classification_tab(self._add_tab("Classificação"))
        self._build_editing_tab(self._add_tab("Edição"))
        self._build_export_tab(self._add_tab("Exportar"))

    def _add_tab(self, title):
        scroll = ScrollFrame(self.inspector_tabs, padding=(12, 12, 14, 12))
        self.inspector_tabs.add(scroll, text=title)
        self._scroll_frames.append(scroll)
        return scroll.body

    @staticmethod
    def _title(parent, text, first=False):
        ttk.Label(parent, text=text, style="Title.TLabel").pack(anchor="w", pady=(0 if first else 4, 6))

    @staticmethod
    def _hint(parent, textvariable=None, text=None, **pack):
        label = ttk.Label(parent, style="Hint.TLabel", wraplength=CONTROLS_TEXT_WRAP, justify="left")
        if textvariable is not None:
            label.configure(textvariable=textvariable)
        else:
            label.configure(text=text)
        label.pack(anchor="w", **pack)
        return label

    @staticmethod
    def _separator(parent):
        ttk.Separator(parent).pack(fill="x", pady=12)

    def _segmented(self, parent, variable, options, command):
        frame = ttk.Frame(parent)
        for value, text in options:
            ttk.Radiobutton(
                frame, text=text, value=value, variable=variable, command=command, style="Toggle.TButton"
            ).pack(side="left", padx=(0, 2))
        return frame

    def _slider(self, parent, label, value_var, **scale):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text=label).pack(side="left")
        ttk.Label(row, textvariable=value_var, style="Value.TLabel").pack(side="right")
        slider = ttk.Scale(parent, orient="horizontal", **scale)
        slider.pack(fill="x", pady=(2, 6))
        return slider

    def _build_classification_tab(self, tab):
        self._title(tab, "Calibração", first=True)
        self.sample_buttons = {}
        for target, label in (("straw", "Palhada"), ("soil", "Solo")):
            row = ttk.Frame(tab)
            row.pack(fill="x", pady=3)
            color = CLASS_COLORS["palha" if target == "straw" else "solo"]
            tk.Label(row, background=color, width=2).pack(side="left", padx=(0, 8))
            ttk.Label(row, text=label).pack(side="left")
            ttk.Label(row, textvariable=self.sample_count_vars[target], style="Hint.TLabel").pack(
                side="left", padx=8
            )
            button = ttk.Button(row, text="Amostrar", width=10, command=lambda t=target: self._toggle_sampling(t))
            button.pack(side="right")
            self.sample_buttons[target] = button
        self.btn_select_straw = self.sample_buttons["straw"]
        self.btn_select_soil = self.sample_buttons["soil"]
        self._hint(tab, textvariable=self.directed_status_var, pady=(4, 0))

        ttk.Label(tab, text="Calibrações recentes", style="Hint.TLabel").pack(anchor="w", pady=(10, 2))
        self.recent_calibration_var = tk.StringVar(value="")
        self.recent_calibration_combo = ttk.Combobox(tab, textvariable=self.recent_calibration_var, state="readonly")
        self.recent_calibration_combo.pack(fill="x")
        self.recent_calibration_combo.bind("<<ComboboxSelected>>", self._on_recent_calibration_selected)
        self.recent_calibration_combo.bind("<Button-1>", lambda _e: self._refresh_recent_calibrations())
        self._refresh_recent_calibrations()
        buttons = ttk.Frame(tab)
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Salvar", command=self._save_calibration_profile).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(buttons, text="Carregar", command=self._load_calibration_profile).pack(
            side="left", fill="x", expand=True, padx=4
        )
        self.btn_reset_directed = ttk.Button(buttons, text="Limpar", command=self._reset_directed_samples)
        self.btn_reset_directed.pack(side="left", fill="x", expand=True)
        self._hint(tab, textvariable=self.profile_status_var, pady=(4, 0))

        self._separator(tab)
        self._title(tab, "Ajuste fino")
        self.slider_planta = self._slider(
            tab, "Sensibilidade da planta", self.plant_adjustment_var,
            from_=0, to=1, value=0.5, command=self._on_sensitivity_change
        )
        self.slider_palha = self._slider(
            tab, "Sensibilidade da palha", self.straw_adjustment_var,
            from_=0, to=1.5, value=0.75, command=self._on_sensitivity_change
        )
        # limpeza do mapa: controle oculto, o valor continua disponível ao processamento
        self.slider_limpeza = ttk.Scale(
            tab, from_=1, to=3, value=1, orient="horizontal", command=self._on_sensitivity_change
        )

    def _build_editing_tab(self, tab):
        self._title(tab, "Recorte", first=True)
        self._segmented(
            tab, self.crop_aspect_var, [(name, name) for name in CROP_ASPECTS], self._on_crop_aspect_change
        ).pack(anchor="w")
        self._hint(tab, text="Use a ferramenta Recortar (C) e arraste sobre a imagem.", pady=(6, 6))
        row = ttk.Frame(tab)
        row.pack(fill="x")
        ttk.Button(row, text="Aplicar recorte", command=self.apply_crop).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Cancelar seleção", command=self.canvas_view.cancel_crop_selection).pack(
            side="left", fill="x", expand=True, padx=(4, 0)
        )

        self._separator(tab)
        self._title(tab, "Descarte de áreas")
        self._segmented(
            tab, self.tool_var, (("rectangle", "Retângulo"), ("brush", "Pincel"), ("eraser", "Borracha")),
            self._on_tool_change
        ).pack(anchor="w")
        self.slider_brush_size = self._slider(
            tab, "Tamanho do pincel", self.brush_size_var,
            from_=5, to=200, value=40, command=self._on_brush_size_change
        )
        row = ttk.Frame(tab)
        row.pack(fill="x")
        self.btn_undo_discard = ttk.Button(row, text="Desfazer", command=self.undo_discard)
        self.btn_undo_discard.pack(side="left", fill="x", expand=True)
        self.btn_redo_discard = ttk.Button(row, text="Refazer", command=self.redo_discard)
        self.btn_redo_discard.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row, text="Limpar descarte", command=self.clear_discard).pack(side="left", fill="x", expand=True)
        self._hint(
            tab, text="Áreas descartadas (vermelho) não entram no cálculo das porcentagens.", pady=(10, 0)
        )

    def _build_result_card(self, card):
        head = ttk.Frame(card)
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(head, text="Resultado", style="Title.TLabel").pack(side="left")
        self._segmented(
            head, self.result_scope_var, (("Imagem", "Imagem"), ("Lote", "Lote")), self._refresh_result_card
        ).pack(side="right")
        self.result_bar = tk.Canvas(card, height=16, highlightthickness=0)
        self.result_bar.pack(fill="x", pady=(0, 8))
        self.result_bar.bind("<Configure>", lambda _e: self._draw_result_bar())
        self.result_hint = self._hint(card, text="")
        self.result_rows = {}
        self.result_values = {}
        for key, label in (("planta", "Planta"), ("palha", "Palha"), ("solo", "Solo"), ("descarte", "Descarte")):
            row = ttk.Frame(card)
            tk.Label(row, background=CLASS_COLORS[key], width=2).pack(side="left", padx=(0, 8))
            ttk.Label(row, text=label).pack(side="left")
            value = ttk.Label(row, text="0%", style="BigValue.TLabel")
            value.pack(side="right")
            self.result_rows[key] = row
            self.result_values[key] = value
        for variable in (*self.metric_vars.values(), *self.batch_mean_vars.values(), self.batch_mean_status_var):
            variable.trace_add("write", lambda *_: self._schedule_result_refresh())

    # ------------------------------------------------------------------
    # Tema
    # ------------------------------------------------------------------
    def apply_theme(self, palette):
        self._palette = palette
        self.icons.set_colors(palette["fg"], palette["accent_fg"], palette["muted"])
        for scroll in self._scroll_frames:
            scroll.set_background(palette["bg"])
        self.result_bar.configure(background=palette["bg"])
        self.compare_view.configure(background=palette["canvas_bg"])
        self.filmstrip_canvas.configure(background=palette["panel_bg"])
        self.status_bar.set_background(palette["bg"])
        self._update_drive_dot()
        self._refresh_filmstrip()
        self._draw_result_bar()
