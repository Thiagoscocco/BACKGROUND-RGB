import tkinter as tk
from tkinter import ttk
from pathlib import Path
import sv_ttk
from PIL import Image, ImageTk

from ui.canvas_view import CanvasView
from ui.controls_frame import ControlsFrame, DEFAULT_CONTROLS_PALETTE

DARK_CONTROLS_PALETTE = {
    "frame_bg": "#15181e",
    "section_wrapper_bg": "#1a1f27",
    "section_border": "#2c333f",
    "section_frame_bg": "#202530",
    "section_label_fg": "#f3f3f3"
}

THEME_PALETTES = {
    "light": {
        "root_bg": "#f5f5f5",
        "canvas_bg": "#f5f5f5",
        "view_modes_bg": "#f4f4f6",
        "view_modes_border": "#cfcfd6",
        "scroll_bg": "#f5f5f5",
        "footer_bg": "#f5f5f5",
        "footer_fg": "#1f2633",
        "controls": DEFAULT_CONTROLS_PALETTE.copy()
    },
    "dark": {
        "root_bg": "#0f1115",
        "canvas_bg": "#1f242d",
        "view_modes_bg": "#161a21",
        "view_modes_border": "#2d323c",
        "scroll_bg": "#13161b",
        "footer_bg": "#0f1115",
        "footer_fg": "#e6e6e6",
        "controls": DARK_CONTROLS_PALETTE.copy()
    }
}

APP_ROOT = Path(__file__).resolve().parent.parent


class AppWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self._maximize_window()

        # tema inicial
        sv_ttk.set_theme("light")
        self._is_dark = False
        self._theme_palettes = THEME_PALETTES

        # janela principal
        self.title("BackgroundRGB")
        self.minsize(900, 600)
        self._icon_image = None
        icon_path = APP_ROOT / "assets" / "logo_thiago.ico"
        if icon_path.exists():
            try:
                with Image.open(icon_path) as icon_file:
                    self._icon_image = ImageTk.PhotoImage(icon_file.convert("RGBA"))
                self.iconphoto(False, self._icon_image)
            except (OSError, tk.TclError):
                self._icon_image = None

        # barra superior: titulo + botao de tema
        top_bar = ttk.Frame(self)
        top_bar.pack(side="top", fill="x", padx=10, pady=(10, 0))

        self.btn_theme = ttk.Button(
            top_bar,
            text="Modo Escuro",
            command=self._toggle_theme
        )
        self.btn_theme.pack(side="right")
        self.btn_analysis = ttk.Button(
            top_bar,
            text="Análise de dados",
            command=self._open_analysis_window
        )
        self.btn_analysis.pack(side="right", padx=(0, 8))

        # area principal
        content = ttk.Frame(self)
        content.pack(side="top", fill="both", expand=True)

        # painel esquerdo: canvas + botoes de visualizacao
        left_panel = ttk.Frame(content)
        left_panel.pack(side="left", fill="both", expand=True)

        # identificacao discreta da imagem atual + status da direcao
        header_wrapper = tk.Frame(
            left_panel,
            background="#f4f4f6",
            highlightthickness=1,
            highlightbackground="#cfcfd6"
        )
        header_wrapper.pack(side="top", fill="x", padx=12, pady=(10, 0))
        header_inner = ttk.Frame(header_wrapper, padding=(12, 6))
        header_inner.pack(fill="x")
        self.image_header_wrapper = header_wrapper
        self.image_header_inner = header_inner

        self.image_name_var = tk.StringVar(value="Nenhuma imagem carregada")
        style = ttk.Style(self)
        style.configure("ImageHeaderName.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("ImageHeaderStatus.TLabel", font=("Segoe UI", 9))
        self.image_name_label = ttk.Label(
            header_inner,
            textvariable=self.image_name_var,
            style="ImageHeaderName.TLabel",
            anchor="w"
        )
        self.image_name_label.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.batch_progress_var = tk.StringVar(value="")
        self.batch_progress_label = ttk.Label(
            header_inner,
            textvariable=self.batch_progress_var,
            style="ImageHeaderStatus.TLabel"
        )

        self.calibration_var = tk.StringVar(value="Calibração dirigida: pendente")
        self.calibration_label = ttk.Label(
            header_inner,
            textvariable=self.calibration_var,
            style="ImageHeaderStatus.TLabel"
        )
        self.calibration_label.pack(side="right")

        # canvas de visualizacao
        self.canvas_view = CanvasView(left_panel)
        self.canvas_view.pack(
            side="top",
            fill="both",
            expand=True,
            padx=10,
            pady=(4, 0)
        )

        # painel direito: controles
                # Painel direito: controles com rolagem vertical
        controls_container = ttk.Frame(content)
        controls_container.pack(side="right", fill="y", padx=10, pady=10)
        controls_container.configure(width=340)
        controls_container.pack_propagate(False)

        # Canvas que vai permitir o scroll
        controls_canvas = tk.Canvas(
            controls_container,
            highlightthickness=0,
            borderwidth=0,
            width=340
        )
        controls_canvas.pack(side="left", fill="both", expand=True)
        self.controls_canvas = controls_canvas

        scrollbar = ttk.Scrollbar(
            controls_container,
            orient="vertical",
            command=controls_canvas.yview
        )
        scrollbar.pack(side="right", fill="y")

        controls_canvas.configure(yscrollcommand=scrollbar.set)

        # Frame interno onde o ControlsFrame realmente fica
        controls_inner = ttk.Frame(controls_canvas)
        self.controls_inner = controls_inner
        inner_window = controls_canvas.create_window((0, 0), window=controls_inner, anchor="nw")

        # Atualiza a área de scroll sempre que o conteúdo mudar de tamanho
        def _on_frame_configure(event):
            controls_canvas.configure(scrollregion=controls_canvas.bbox("all"))
            controls_canvas.itemconfigure(inner_window, width=controls_canvas.winfo_width())

        controls_inner.bind("<Configure>", _on_frame_configure)
        controls_canvas.bind(
            "<Configure>",
            lambda e: controls_canvas.itemconfigure(inner_window, width=e.width)
        )
            # --- Rolagem com a roda do mouse sobre o painel de controles ---
        def _on_mousewheel(event):
            steps = 0
            event_num = getattr(event, "num", None)
            event_delta = getattr(event, "delta", 0)
            if event_num == 4:
                steps = -1
            elif event_num == 5:
                steps = 1
            elif event_delta:
                steps = int(-1 * (event_delta / 120))
                if steps == 0:
                    steps = -1 if event_delta > 0 else 1
            if steps:
                controls_canvas.yview_scroll(steps, "units")

        # Só rola quando o mouse está sobre a área dos controles
        controls_canvas.bind(
            "<Enter>",
            lambda e: (
                controls_canvas.bind_all("<MouseWheel>", _on_mousewheel),
                controls_canvas.bind_all("<Button-4>", _on_mousewheel),
                controls_canvas.bind_all("<Button-5>", _on_mousewheel)
            )
        )
        controls_canvas.bind(
            "<Leave>",
            lambda e: (
                controls_canvas.unbind_all("<MouseWheel>"),
                controls_canvas.unbind_all("<Button-4>"),
                controls_canvas.unbind_all("<Button-5>")
            )
        )

        self.controls = ControlsFrame(
            controls_inner,
            self.canvas_view,
            self._set_current_image_name,
            self._set_calibration_indicator,
            theme_palette=self._theme_palettes["light"]["controls"],
            batch_progress_callback=self._set_batch_progress
        )
        self.controls.pack(side="top", fill="y")


        # botoes de modo de visualizacao organizados em um quadro dedicado
        view_modes_wrapper = tk.Frame(
            left_panel,
            background="#f4f4f6",
            highlightthickness=1,
            highlightbackground="#cfcfd6"
        )
        view_modes_wrapper.pack(side="top", fill="x", padx=10, pady=10)
        self.view_modes_wrapper = view_modes_wrapper
        view_modes_frame = ttk.LabelFrame(
            view_modes_wrapper,
            text="Modos de Visualização",
            padding=10,
            style="ToolSection.TLabelframe"
        )
        view_modes_frame.pack(side="top", fill="x", padx=6, pady=6)
        view_modes_frame.columnconfigure((0, 1, 2), weight=1)

        ttk.Button(
            view_modes_frame,
            text="Original",
            command=lambda: self.controls.set_view_mode("Original")
        ).grid(row=0, column=0, padx=5, pady=2, sticky="ew")

        ttk.Button(
            view_modes_frame,
            text="Sobreposição",
            command=lambda: self.controls.set_view_mode("Overlay")
        ).grid(row=0, column=1, padx=5, pady=2, sticky="ew")

        ttk.Button(
            view_modes_frame,
            text="Mapa",
            command=lambda: self.controls.set_view_mode("Mapa")
        ).grid(row=0, column=2, padx=5, pady=2, sticky="ew")

        # Rodape com marca d'agua do autor
        footer = ttk.Label(
            self,
            text="DEV Thiagoscocco 2026",
            anchor="e",
            font=("Segoe UI", 9, "italic"),
            style="Footer.TLabel"
        )
        footer.pack(side="bottom", fill="x", pady=(0, 5), padx=(0, 10))
        self.footer = footer

        self._apply_theme_colors()

    def _toggle_theme(self):
        self._is_dark = not self._is_dark
        if self._is_dark:
            sv_ttk.set_theme("dark")
            self.btn_theme.config(text="Modo Claro")
        else:
            sv_ttk.set_theme("light")
            self.btn_theme.config(text="Modo Escuro")
        self._apply_theme_colors()

    def _current_palette(self):
        return self._theme_palettes["dark" if self._is_dark else "light"]

    def _apply_theme_colors(self):
        palette = self._current_palette()
        self.configure(background=palette["root_bg"])
        self.canvas_view.apply_theme(palette["canvas_bg"])
        self.view_modes_wrapper.configure(
            background=palette["view_modes_bg"],
            highlightbackground=palette["view_modes_border"],
            highlightcolor=palette["view_modes_border"]
        )
        header_bg = palette["view_modes_bg"]
        header_border = palette["view_modes_border"]
        self.image_header_wrapper.configure(
            background=header_bg,
            highlightbackground=header_border,
            highlightcolor=header_border
        )
        header_style = ttk.Style(self)
        header_style.configure(
            "ImageHeaderName.TLabel",
            background=header_bg,
            foreground=palette["footer_fg"]
        )
        header_style.configure(
            "ImageHeaderStatus.TLabel",
            background=header_bg,
            foreground=palette["footer_fg"]
        )
        controls_palette = palette["controls"].copy()
        self.controls_canvas.configure(background=palette["scroll_bg"])
        style = ttk.Style(self)
        style.configure("ControlsInner.TFrame", background=controls_palette["frame_bg"])
        self.controls_inner.configure(style="ControlsInner.TFrame")
        self.controls.apply_theme(controls_palette)
        style.configure(
            "Footer.TLabel",
            background=palette["footer_bg"],
            foreground=palette["footer_fg"]
        )
        self.footer.configure(style="Footer.TLabel")

    def _open_analysis_window(self):
        from ui.analysis_window import AnalysisWindow

        if getattr(self, "analysis_window", None) is not None and self.analysis_window.winfo_exists():
            self.analysis_window.lift()
            self.analysis_window.focus_set()
            return
        self.analysis_window = AnalysisWindow(self)

    def _set_current_image_name(self, file_name):
        if file_name:
            self.image_name_var.set(file_name)
        else:
            self.image_name_var.set("Nenhuma imagem carregada")

    def _set_batch_progress(self, progress_text):
        text = progress_text or ""
        if text:
            self.batch_progress_var.set(text)
            if not self.batch_progress_label.winfo_manager():
                self.batch_progress_label.pack(side="left", padx=(0, 8))
        else:
            self.batch_progress_var.set("")
            if self.batch_progress_label.winfo_manager():
                self.batch_progress_label.pack_forget()

    def _set_calibration_indicator(self, active: bool):
        state = "pronta" if active else "pendente"
        self.calibration_var.set(f"Calibração dirigida: {state}")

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


