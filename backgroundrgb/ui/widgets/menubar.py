import tkinter as tk
from tkinter import ttk


class ThemedMenuBar(ttk.Frame):
    # barra de menus feita com ttk para acompanhar o tema claro/escuro
    def __init__(self, parent):
        super().__init__(parent, padding=(4, 2))
        self.menus = []
        self._buttons = []
        self._open_index = None

    def add_menu(self, label):
        menu = tk.Menu(self, tearoff=False)
        button = ttk.Button(self, text=label, style="Menubar.Toolbutton", takefocus=False)
        index = len(self.menus)
        button.configure(command=lambda: self._post(index))
        button.bind("<Enter>", lambda _e: self._hover(index), add="+")
        button.pack(side="left")
        self.menus.append(menu)
        self._buttons.append(button)
        return menu

    def _post(self, index):
        button = self._buttons[index]
        self._open_index = index
        try:
            self.menus[index].tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            self.menus[index].grab_release()
            self._open_index = None

    def _hover(self, index):
        if self._open_index is not None and self._open_index != index:
            self.menus[self._open_index].unpost()
            self.after_idle(lambda: self._post(index))

    def apply_theme(self, palette):
        for menu in self.menus:
            self._color_menu(menu, palette)

    @staticmethod
    def _color_menu(menu, palette):
        menu.configure(
            background=palette["bg"],
            foreground=palette["fg"],
            activebackground=palette["menu_active_bg"],
            activeforeground=palette["fg"],
            selectcolor=palette["fg"],
            disabledforeground=palette["muted"],
            relief="flat",
            borderwidth=1,
        )
