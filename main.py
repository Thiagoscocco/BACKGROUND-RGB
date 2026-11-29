import sys
import tkinter as tk

from ui.app_window import AppWindow


def main():
    try:
        app = AppWindow()
    except tk.TclError as exc:
        if "display" in str(exc).lower():
            print(
                "Erro: nao foi possivel iniciar a interface grafica.\n"
                "No Linux, execute o app em uma sessao desktop com servidor grafico ativo."
            )
            sys.exit(1)
        raise
    app.mainloop()


if __name__ == "__main__":
    main()
