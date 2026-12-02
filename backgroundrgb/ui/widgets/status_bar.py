import tkinter as tk
from tkinter import ttk


class StatusBar(ttk.Frame):
    # segmentos de texto separados por divisórias; segmentos vazios ficam ocultos
    def __init__(self, parent, credit=""):
        super().__init__(parent, padding=(12, 3))
        self._segments = []
        self.dot = tk.Canvas(self, width=10, height=10, highlightthickness=0)
        self._dot_id = self.dot.create_oval(1, 1, 9, 9, width=0, fill="#9aa3b2")
        self.dot.pack(side="left", padx=(0, 6))
        if credit:
            ttk.Label(self, text=credit, style="Credit.TLabel").pack(side="right")

    def add_segment(self, variable):
        frame = ttk.Frame(self)
        separator = ttk.Separator(frame, orient="vertical")
        label = ttk.Label(frame, textvariable=variable, style="Status.TLabel")
        separator.pack(side="left", fill="y", padx=10, pady=2)
        label.pack(side="left")
        self._segments.append((frame, separator, variable))
        variable.trace_add("write", lambda *_: self._layout())
        self._layout()
        return label

    def _layout(self):
        visible = [s for s in self._segments if s[2].get()]
        for frame, _separator, _variable in self._segments:
            frame.pack_forget()
        for index, (frame, separator, _variable) in enumerate(visible):
            if index == 0:
                separator.pack_forget()
            elif not separator.winfo_manager():
                separator.pack(side="left", fill="y", padx=10, pady=2, before=frame.winfo_children()[1])
            frame.pack(side="left")

    def set_dot(self, color):
        self.dot.itemconfigure(self._dot_id, fill=color)

    def set_background(self, color):
        self.dot.configure(background=color)
