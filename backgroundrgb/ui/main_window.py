import tkinter as tk
from tkinter import messagebox, ttk

import sv_ttk
from PIL import Image, ImageTk

from backgroundrgb.config import APP_NAME, AUTHOR_CREDIT, ICON_PATH
from backgroundrgb.ui.controls import ControlsFrame
from backgroundrgb.ui.icons import IconSet
from backgroundrgb.ui.theme import (
    CONTROLS_PANEL_WIDTH,
    THEME_PALETTES,
    configure_shared_styles,
    install_flat_toolbutton,
)
from backgroundrgb.ui.widgets.canvas_view import CanvasView
from backgroundrgb.ui.widgets.menubar import ThemedMenuBar
from backgroundrgb.ui.widgets.mirror_view import MirrorView
from backgroundrgb.ui.widgets.scroll_frame import route_mousewheel
from backgroundrgb.ui.widgets.status_bar import StatusBar
from backgroundrgb.ui.widgets.tooltip import Tooltip

SHORTCUTS_HELP = (
    "Ctrl+O  Abrir imagem\n"
    "Ctrl+L  Abrir lote (pasta)\n"
    "Ctrl+D  Carregar do Google Drive\n"
    "Ctrl+Enter  Processar\n"
    "Ctrl+S  Salvar processamento\n"
    "Ctrl+Z / Ctrl+Y  Desfazer / refazer descarte\n"
    "Ctrl+0  Ajustar à janela    Ctrl+ + / Ctrl+ -  Zoom\n"
    "1 2 3 4  Original, Sobreposição, Mapa, Comparar\n"
    "M C R B E  Mover, Recortar, Retângulo, Pincel, Borracha\n"
    "Enter  Aplicar recorte    Esc  Cancelar seleção\n"
    "← →  Imagem anterior / próxima do lote\n"
    "Delete  Remover a imagem atual do lote"
)


class MainWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self._maximize_window()
        sv_ttk.set_theme("light")
        install_flat_toolbutton(self)
        self._is_dark = False
        self._theme_palettes = THEME_PALETTES
        self.dark_mode_var = tk.BooleanVar(value=False)
        self.title(APP_NAME)
        self.minsize(1100, 680)
        self._set_window_icon()
        self.icons = IconSet(self)
        configure_shared_styles(self, self._current_palette())

        self.menubar = ThemedMenuBar(self)
        self.menubar.pack(side="top", fill="x")
        toolbar = ttk.Frame(self, padding=(10, 4, 10, 6))
        toolbar.pack(side="top", fill="x")
        ttk.Separator(self).pack(side="top", fill="x")

        self.status_bar = StatusBar(self, credit=AUTHOR_CREDIT)
        self.status_bar.pack(side="bottom", fill="x")
        ttk.Separator(self).pack(side="bottom", fill="x")

        body = ttk.Frame(self)
        body.pack(side="top", fill="both", expand=True)
        rail = ttk.Frame(body, padding=(6, 10))
        rail.pack(side="left", fill="y")
        ttk.Separator(body, orient="vertical").pack(side="left", fill="y")
        inspector = ttk.Frame(body, padding=(12, 10), width=CONTROLS_PANEL_WIDTH)
        inspector.pack(side="right", fill="y")
        inspector.pack_propagate(False)
        ttk.Separator(body, orient="vertical").pack(side="right", fill="y")

        center = ttk.Frame(body)
        center.pack(side="left", fill="both", expand=True)
        view_bar = ttk.Frame(center, padding=(12, 8))
        view_bar.pack(side="top", fill="x")
        filmstrip = ttk.Frame(center)
        filmstrip.pack(side="bottom", fill="x")
        canvas_area = ttk.Frame(center, padding=(12, 0, 12, 8))
        canvas_area.pack(side="top", fill="both", expand=True)
        canvas_area.rowconfigure(0, weight=1)
        canvas_area.columnconfigure(0, weight=1)
        self.canvas_view = CanvasView(canvas_area)
        self.canvas_view.grid(row=0, column=0, sticky="nsew")
        self.compare_view = MirrorView(canvas_area, self.canvas_view)

        self.controls = ControlsFrame(
            inspector,
            self.canvas_view,
            self.icons,
            {
                "toolbar": toolbar,
                "rail": rail,
                "viewbar": view_bar,
                "filmstrip": filmstrip,
                "status": self.status_bar,
                "compare": self.compare_view,
            },
        )
        self.controls.pack(fill="both", expand=True)

        self.btn_theme = ttk.Button(toolbar, style="Toolbutton", command=self._toggle_theme, takefocus=False)
        self.btn_theme.pack(side="right")
        Tooltip(self.btn_theme, "Alternar modo claro/escuro")
        self.btn_analysis = ttk.Button(
            toolbar, text="Análise de dados", compound="left", style="Toolbutton",
            command=self._open_analysis_window, takefocus=False
        )
        self.icons.attach(self.btn_analysis, "chart")
        self.btn_analysis.pack(side="right", padx=4)
        self._update_theme_button()

        self._build_menus()
        self._bind_shortcuts()
        self.bind_all("<MouseWheel>", route_mousewheel, add="+")
        self._apply_theme_colors()

    # ------------------------------------------------------------------
    # Menus e atalhos
    # ------------------------------------------------------------------
    def _build_menus(self):
        c = self.controls
        file_menu = self.menubar.add_menu("Arquivo")
        file_menu.add_command(label="Abrir imagem…", accelerator="Ctrl+O", command=c.upload_image)
        file_menu.add_command(label="Abrir lote (pasta)…", accelerator="Ctrl+L", command=c._on_load_batch_button)
        file_menu.add_command(
            label="Carregar do Google Drive…", accelerator="Ctrl+D", command=c._on_load_drive_batch_button
        )
        file_menu.add_separator()
        file_menu.add_command(label="Salvar processamento", accelerator="Ctrl+S", command=c.open_export_options)
        file_menu.add_separator()
        file_menu.add_command(label="Sair", command=self.destroy)

        edit_menu = self.menubar.add_menu("Editar")
        edit_menu.add_command(label="Desfazer descarte", accelerator="Ctrl+Z", command=c.undo_discard)
        edit_menu.add_command(label="Refazer descarte", accelerator="Ctrl+Y", command=c.redo_discard)
        edit_menu.add_command(label="Limpar descarte", command=c.clear_discard)
        edit_menu.add_separator()
        tools_menu = tk.Menu(edit_menu, tearoff=False)
        self.menubar.menus.append(tools_menu)
        for tool, label, key in (
            ("move", "Mover", "M"), ("crop", "Recortar", "C"), ("rectangle", "Descarte em retângulo", "R"),
            ("brush", "Pincel de descarte", "B"), ("eraser", "Borracha de descarte", "E"),
        ):
            tools_menu.add_radiobutton(
                label=label, accelerator=key, value=tool, variable=c.tool_var, command=c._on_tool_change
            )
        edit_menu.add_cascade(label="Ferramenta", menu=tools_menu)
        edit_menu.add_command(label="Aplicar recorte", accelerator="Enter", command=c.apply_crop)
        edit_menu.add_command(label="Cancelar seleção", accelerator="Esc", command=self._cancel_selection)
        edit_menu.add_separator()
        edit_menu.add_command(label="Remover imagem do lote", accelerator="Delete", command=c.remove_current_batch_image)

        view_menu = self.menubar.add_menu("Visualizar")
        for index, (mode, label) in enumerate(
            (("Original", "Original"), ("Overlay", "Sobreposição"), ("Mapa", "Mapa"), ("Comparar", "Comparar")),
            start=1,
        ):
            view_menu.add_radiobutton(
                label=label, accelerator=str(index), value=mode, variable=c.view_mode, command=c.change_view_mode
            )
        view_menu.add_separator()
        view_menu.add_command(label="Ajustar à janela", accelerator="Ctrl+0", command=self.canvas_view.fit_to_window)
        view_menu.add_command(label="Aumentar zoom", accelerator="Ctrl++", command=lambda: self.canvas_view.zoom_by(1.25))
        view_menu.add_command(label="Diminuir zoom", accelerator="Ctrl+-", command=lambda: self.canvas_view.zoom_by(0.8))
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Modo escuro", variable=self.dark_mode_var, command=self._toggle_theme)

        calibration_menu = self.menubar.add_menu("Calibração")
        calibration_menu.add_command(label="Amostrar palhada", command=lambda: c._toggle_sampling("straw"))
        calibration_menu.add_command(label="Amostrar solo", command=lambda: c._toggle_sampling("soil"))
        calibration_menu.add_separator()
        calibration_menu.add_command(label="Salvar calibração…", command=c._save_calibration_profile)
        calibration_menu.add_command(label="Carregar calibração…", command=c._load_calibration_profile)
        calibration_menu.add_command(label="Limpar calibração", command=c._reset_directed_samples)

        analysis_menu = self.menubar.add_menu("Análise")
        analysis_menu.add_command(label="Processar", accelerator="Ctrl+Enter", command=self._process)
        analysis_menu.add_command(label="Análise de dados…", command=self._open_analysis_window)

        options_menu = self.menubar.add_menu("Opções")
        options_menu.add_checkbutton(
            label="Ignorar palha", variable=c.ignore_straw_var, command=c._on_ignore_straw_toggle
        )
        options_menu.add_checkbutton(
            label="Inverter classificação", variable=c.invert_class_var, command=c._on_invert_toggle
        )
        options_menu.add_checkbutton(label="Reduzir qualidade da imagem", variable=c.reduce_quality_var)

        help_menu = self.menubar.add_menu("Ajuda")
        help_menu.add_command(label="Atalhos do teclado", command=self._show_shortcuts)
        help_menu.add_command(label=f"Sobre o {APP_NAME}", command=self._show_about)

    def _bind_shortcuts(self):
        c = self.controls
        canvas = self.canvas_view
        control_keys = {
            "o": c.upload_image,
            "l": c._on_load_batch_button,
            "d": c._on_load_drive_batch_button,
            "s": c.open_export_options,
            "z": c.undo_discard,
            "y": c.redo_discard,
            "0": canvas.fit_to_window,
        }
        for key, action in control_keys.items():
            for variant in {key, key.upper()}:
                self.bind(f"<Control-{variant}>", lambda _e, a=action: (a(), "break")[1])
        self.bind("<Control-Return>", lambda _e: (self._process(), "break")[1])
        for sequence in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            self.bind(sequence, lambda _e: canvas.zoom_by(1.25))
        for sequence in ("<Control-minus>", "<Control-KP_Subtract>"):
            self.bind(sequence, lambda _e: canvas.zoom_by(0.8))

        plain_keys = {
            "1": lambda: c.set_view_mode("Original"),
            "2": lambda: c.set_view_mode("Overlay"),
            "3": lambda: c.set_view_mode("Mapa"),
            "4": lambda: c.set_view_mode("Comparar"),
            "m": lambda: c.select_tool("move"),
            "c": lambda: c.select_tool("crop"),
            "r": lambda: c.select_tool("rectangle"),
            "b": lambda: c.select_tool("brush"),
            "e": lambda: c.select_tool("eraser"),
            "Left": c.load_previous_batch_image,
            "Right": c.load_next_batch_image,
            "Delete": c.remove_current_batch_image,
            "Return": self._apply_crop_shortcut,
            "Escape": self._cancel_selection,
        }
        for key, action in plain_keys.items():
            variants = {key, key.upper()} if len(key) == 1 else {key}
            for variant in variants:
                self.bind(f"<KeyPress-{variant}>", lambda e, a=action: self._plain_shortcut(e, a))

    @staticmethod
    def _plain_shortcut(event, action):
        # teclas simples não disparam enquanto o foco está num campo de texto, lista ou controle deslizante
        if isinstance(event.widget, (ttk.Entry, tk.Entry, ttk.Combobox, ttk.Spinbox, tk.Listbox, ttk.Scale, ttk.Notebook)):
            return None
        if event.state & 0x4:
            return None
        action()
        return "break"

    def _process(self):
        if str(self.controls.btn_process.cget("state")) == "normal":
            self.controls.process()

    def _apply_crop_shortcut(self):
        if self.controls.tool_var.get() == "crop":
            self.controls.apply_crop()

    def _cancel_selection(self):
        self.controls._stop_sampling()
        self.canvas_view.cancel_crop_selection()

    def _show_shortcuts(self):
        messagebox.showinfo("Atalhos do teclado", SHORTCUTS_HELP, parent=self)

    def _show_about(self):
        messagebox.showinfo(
            f"Sobre o {APP_NAME}",
            f"{APP_NAME}\nClassificação de cobertura do solo (planta, palha e solo) em imagens RGB.\n\n{AUTHOR_CREDIT}",
            parent=self,
        )

    # ------------------------------------------------------------------
    # Tema
    # ------------------------------------------------------------------
    def _toggle_theme(self):
        self._is_dark = not self._is_dark
        self.dark_mode_var.set(self._is_dark)
        sv_ttk.set_theme("dark" if self._is_dark else "light")
        self._update_theme_button()
        self._apply_theme_colors()

    def _update_theme_button(self):
        self.btn_theme.configure(image="", text="")
        self.icons.attach(self.btn_theme, "sun" if self._is_dark else "moon", fallback="Tema")

    def _current_palette(self):
        return self._theme_palettes["dark" if self._is_dark else "light"]

    def _apply_theme_colors(self):
        palette = self._current_palette()
        configure_shared_styles(self, palette)
        self.configure(background=palette["bg"])
        self.canvas_view.apply_theme(palette["canvas_bg"])
        self.menubar.apply_theme(palette)
        self.controls.apply_theme(palette)
        analysis = getattr(self, "analysis_window", None)
        if analysis is not None and analysis.winfo_exists():
            analysis.apply_theme(palette)

    # ------------------------------------------------------------------
    # Janela
    # ------------------------------------------------------------------
    def _open_analysis_window(self):
        from backgroundrgb.ui.dialogs.analysis_window import AnalysisWindow

        if getattr(self, "analysis_window", None) is not None and self.analysis_window.winfo_exists():
            self.analysis_window.lift()
            self.analysis_window.focus_set()
            return
        self.analysis_window = AnalysisWindow(self)

    def _set_window_icon(self):
        self._icon_image = None
        if ICON_PATH.exists():
            try:
                with Image.open(ICON_PATH) as icon_file:
                    self._icon_image = ImageTk.PhotoImage(icon_file.convert("RGBA"))
                self.iconphoto(False, self._icon_image)
            except (OSError, tk.TclError):
                self._icon_image = None

    def _maximize_window(self):
        try:
            self.state("zoomed")
            return
        except tk.TclError:
            pass
        try:
            self.attributes("-zoomed", True)
            return
        except tk.TclError:
            pass
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        self.geometry(f"{screen_w}x{screen_h}+0+0")
