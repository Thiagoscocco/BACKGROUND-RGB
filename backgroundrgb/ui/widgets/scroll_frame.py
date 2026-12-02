import tkinter as tk
from tkinter import ttk


class ScrollFrame(ttk.Frame):
    def __init__(self, parent, padding=0):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.canvas, padding=padding)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._update_scroll)
        self.canvas.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)
        self._update_scroll()

    def _update_scroll(self, _event=None):
        # a barra só aparece quando o conteúdo não cabe na altura disponível
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        needed = self.body.winfo_reqheight() > self.canvas.winfo_height() > 1
        if needed and not self.scrollbar.winfo_manager():
            self.scrollbar.pack(side="right", fill="y", before=self.canvas)
        elif not needed and self.scrollbar.winfo_manager():
            self.scrollbar.pack_forget()
            self.canvas.yview_moveto(0)

    def wheel_scroll(self, delta):
        first, last = self.canvas.yview()
        if first <= 0 and last >= 1:
            return
        self.canvas.yview_scroll(-1 if delta > 0 else 1, "units")

    def set_background(self, color):
        self.canvas.configure(background=color)


def route_mousewheel(event):
    # rola o primeiro contêiner rolável sob o ponteiro (painéis e faixa de miniaturas)
    widget = event.widget.winfo_containing(event.x_root, event.y_root) if isinstance(event.widget, tk.Misc) else None
    while widget is not None:
        if isinstance(widget, (ttk.Combobox, tk.Listbox, ttk.Scale)):
            return
        handler = getattr(widget, "wheel_scroll", None)
        if callable(handler):
            handler(event.delta)
            return
        widget = widget.master
