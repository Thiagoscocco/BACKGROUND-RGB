import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

# glifos das fontes de ícones do Windows (Segoe Fluent Icons no Windows 11, MDL2 Assets no 10)
_FONTS_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
ICON_FONT_FILES = (_FONTS_DIR / "SegoeIcons.ttf", _FONTS_DIR / "segmdl2.ttf")

GLYPHS = {
    "image": "E8B9",
    "folder": "E838",
    "cloud": "E753",
    "play": "E768",
    "save": "E74E",
    "undo": "E7A7",
    "redo": "E7A6",
    "prev": "E76B",
    "next": "E76C",
    "chart": "E9D2",
    "moon": "E708",
    "sun": "E706",
    "move": "E7C2",
    "crop": "E7A8",
    "rectangle": "E8B3",
    "brush": "E70F",
    "eraser": "E75C",
    "zoom_in": "E8A3",
    "zoom_out": "E71F",
    "fit": "E9A6",
    "reset": "E777",
}


class IconSet:
    def __init__(self, root, size=16):
        self.root = root
        self.size = size
        self.font_path = next((path for path in ICON_FONT_FILES if path.is_file()), None)
        self.colors = {"normal": "#1c1c1c", "accent": "#ffffff", "muted": "#a0a0a0"}
        self._cache = {}
        self._bindings = []

    @property
    def available(self):
        return self.font_path is not None

    def image(self, name, variant="normal", size=None):
        if not self.available:
            return None
        size = size or self.size
        color = self.colors[variant]
        key = (name, color, size)
        if key not in self._cache:
            font = ImageFont.truetype(str(self.font_path), size)
            side = size + 4
            img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            ImageDraw.Draw(img).text(
                (side / 2, side / 2), chr(int(GLYPHS[name], 16)), font=font, fill=color, anchor="mm"
            )
            self._cache[key] = ImageTk.PhotoImage(img, master=self.root)
        return self._cache[key]

    def attach(self, widget, name, variant="normal", fallback=None):
        # sem a fonte de ícones o botão continua funcionando com o texto (ou o fallback)
        self._bindings = [binding for binding in self._bindings if binding[0] is not widget]
        image = self._state_image(name, variant)
        if image is not None:
            widget.configure(image=image)
            self._bindings.append((widget, name, variant))
        elif fallback and not widget.cget("text"):
            widget.configure(text=fallback)
        return widget

    def _state_image(self, name, variant):
        # ícone esmaecido quando o botão está desabilitado
        image = self.image(name, variant)
        if image is None:
            return None
        return (image, "disabled", self.image(name, "muted"))

    def set_colors(self, normal, accent, muted):
        self.colors = {"normal": normal, "accent": accent, "muted": muted}
        alive = []
        for widget, name, variant in self._bindings:
            try:
                widget.configure(image=self._state_image(name, variant))
            except Exception:
                continue
            alive.append((widget, name, variant))
        self._bindings = alive
