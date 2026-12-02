from tkinter import ttk

CONTROLS_PANEL_WIDTH = 420
CONTROLS_TEXT_WRAP = 340

CLASS_COLORS = {
    "planta": "#2f9e44",
    "palha": "#c9a227",
    "solo": "#8a5a44",
    "descarte": "#b02a37",
}

DEFAULT_CONTROLS_PALETTE = {
    "frame_bg": "#f5f5f5",
    "section_wrapper_bg": "#f4f4f6",
    "section_border": "#cfcfd6",
    "section_frame_bg": "#fdfefe",
    "section_label_fg": "#1f2633"
}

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
        "canvas_bg": "#e6e7ea",
        "view_modes_bg": "#f4f4f6",
        "view_modes_border": "#cfcfd6",
        "scroll_bg": "#f5f5f5",
        "footer_bg": "#f5f5f5",
        "footer_fg": "#1f2633",
        # cores dos widgets tk ao lado dos ttk (fundo do tema sv_ttk)
        "bg": "#fafafa",
        "panel_bg": "#f3f3f3",
        "fg": "#1c1c1c",
        "muted": "#5f6673",
        "border": "#d5d7dc",
        "accent": "#005fb8",
        "accent_fg": "#ffffff",
        "menu_active_bg": "#e3e8f2",
        "tooltip_bg": "#ffffff",
        "controls": DEFAULT_CONTROLS_PALETTE.copy()
    },
    "dark": {
        "root_bg": "#0f1115",
        "canvas_bg": "#16181d",
        "view_modes_bg": "#161a21",
        "view_modes_border": "#2d323c",
        "scroll_bg": "#13161b",
        "footer_bg": "#0f1115",
        "footer_fg": "#e6e6e6",
        "bg": "#1c1c1c",
        "panel_bg": "#202020",
        "fg": "#f0f0f0",
        "muted": "#9aa3b2",
        "border": "#2d323c",
        "accent": "#57c8ff",
        "accent_fg": "#000000",
        "menu_active_bg": "#2f3540",
        "tooltip_bg": "#2b2b2b",
        "controls": DARK_CONTROLS_PALETTE.copy()
    }
}


_FLAT_TOOLBUTTON_TCL = """
foreach {theme ns} {sun-valley-light sv_light sun-valley-dark sv_dark} {
  if {![namespace exists ::ttk::theme::$ns]} continue
  upvar #0 ::ttk::theme::${ns}::I img
  ttk::style theme settings $theme {
    ttk::style element create FlatTool.button image [list $img(empty) \\
      disabled $img(empty) pressed $img(button-pressed) \\
      {active focus} $img(button-hover) active $img(button-hover) focus $img(empty) \\
    ] -border 4 -sticky nsew
    ttk::style layout Toolbutton {
      FlatTool.button -children {
        Toolbutton.padding -children {Toolbutton.label -side left -expand 1}
      }
    }
  }
}
"""


def install_flat_toolbutton(root):
    # botões de ferramenta sem a moldura de "desabilitado" e sem o contorno de foco do sv_ttk
    try:
        root.tk.eval(_FLAT_TOOLBUTTON_TCL)
    except Exception:
        pass


def configure_shared_styles(root, palette):
    # sv_ttk redefine os estilos a cada troca de tema; por isso tudo é reaplicado aqui
    style = ttk.Style(root)
    controls = palette["controls"]
    style.configure("Bold.TButton", font=("Segoe UI", 10, "bold"))
    style.configure("Toolbutton", padding=(6, 4))
    style.configure("Menubar.Toolbutton", padding=(8, 2))
    style.configure(
        "ToolSection.TLabelframe",
        background=controls["section_frame_bg"],
        borderwidth=0,
        relief="flat"
    )
    style.configure(
        "ToolSection.TLabelframe.Label",
        font=("Bahnschrift SemiBold", 11),
        foreground=controls["section_label_fg"]
    )
    style.configure(
        "ImageHeaderName.TLabel",
        font=("Segoe UI", 10, "bold"),
        background=palette["view_modes_bg"],
        foreground=palette["footer_fg"]
    )
    style.configure(
        "ImageHeaderStatus.TLabel",
        font=("Segoe UI", 9),
        background=palette["view_modes_bg"],
        foreground=palette["footer_fg"]
    )
    style.configure("Title.TLabel", font=("Bahnschrift SemiBold", 11))
    style.configure("Hint.TLabel", font=("Segoe UI", 9), foreground=palette["muted"])
    style.configure("Value.TLabel", font=("Segoe UI Semibold", 10))
    style.configure("BigValue.TLabel", font=("Segoe UI Semibold", 13))
    style.configure("Status.TLabel", font=("Segoe UI", 9))
    style.configure("Credit.TLabel", font=("Segoe UI", 9, "italic"), foreground=palette["muted"])
    style.configure(
        "Tooltip.TLabel",
        font=("Segoe UI", 9),
        background=palette["tooltip_bg"],
        foreground=palette["fg"],
        padding=(8, 4)
    )
