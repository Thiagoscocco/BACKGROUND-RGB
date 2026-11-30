import sys
import tkinter as tk

from ui.app_window import AppWindow


def main():
    try:
        app = AppWindow()
    except tk.TclError as exc:
        if "display" in str(exc).lower():
            sys.exit(1)
        raise
    app.mainloop()


if __name__ == "__main__":
    main()
