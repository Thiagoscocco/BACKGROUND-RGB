import sys
import tkinter as tk


def main():
    from backgroundrgb.ui.main_window import MainWindow

    try:
        app = MainWindow()
    except tk.TclError as exc:
        if "display" in str(exc).lower():
            sys.exit(1)
        raise
    app.mainloop()
