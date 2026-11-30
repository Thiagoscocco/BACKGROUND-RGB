from tkinter import StringVar

import ttkbootstrap as ttk


class ProcessingWindow(ttk.Toplevel):
    def __init__(self, master, experiment_name, on_cancel):
        super().__init__(master=master)
        self.title(f"Processamento · {experiment_name}")
        self.geometry("680x440")
        self.minsize(600, 380)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self.withdraw)
        self.on_cancel = on_cancel
        self.total = 0
        self.processed = 0

        body = ttk.Frame(self, padding=18)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Processamento de imagens", font=("Arial", 16, "bold")).pack(
            fill="x", pady=(0, 6)
        )
        ttk.Label(
            body,
            text="Você pode continuar navegando no software. Cancelar para após a imagem em andamento.",
            bootstyle="dark",
            wraplength=630,
        ).pack(fill="x", pady=(0, 14))

        self.current_var = StringVar(value="Verificando as leituras no Drive…")
        ttk.Label(body, textvariable=self.current_var, wraplength=630).pack(fill="x", pady=(0, 8))
        self.bar = ttk.Progressbar(body, mode="indeterminate", bootstyle="primary")
        self.bar.pack(fill="x", pady=(0, 8))
        self.bar.start(10)
        self.totals_var = StringVar(value="Calculando imagens processadas e pendentes…")
        ttk.Label(body, textvariable=self.totals_var, bootstyle="dark").pack(
            fill="x", pady=(0, 14)
        )

        columns = ("reading", "processed", "pending", "total")
        table_frame = ttk.Frame(body)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings", height=8)
        for column, title, width in (
            ("reading", "Leitura", 320),
            ("processed", "Processadas", 100),
            ("pending", "Pendentes", 90),
            ("total", "Total", 70),
        ):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, minwidth=60,
                              anchor="w" if column == "reading" else "center")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.cancel_button = ttk.Button(body, text="Cancelar processamento",
                                        command=self._cancel, bootstyle="danger outline")
        self.cancel_button.pack(anchor="e", pady=(14, 0))

    def show(self):
        self.deiconify()
        self.lift()

    def set_message(self, message):
        self.current_var.set(message)

    def set_inventory(self, readings, total, processed):
        self.bar.stop()
        self.total = max(total - processed, 0)
        self.processed = 0
        self.bar.configure(mode="determinate", maximum=max(self.total, 1))
        for item_id in self.table.get_children():
            self.table.delete(item_id)
        for row in readings:
            self.table.insert("", "end", iid=row["id"], values=(
                row["label"], row["processed"], row["pending"], row["total"],
            ))
        self._update_totals()
        self.current_var.set(
            "Fila pronta para processamento."
            if self.total else "Nenhuma imagem pendente para processamento."
        )

    def set_progress(self, reading_id, reading_processed, reading_pending,
                     processed, total, newly_processed):
        self.processed = newly_processed
        if self.table.exists(reading_id):
            values = list(self.table.item(reading_id, "values"))
            values[1] = reading_processed
            values[2] = reading_pending
            self.table.item(reading_id, values=values)
            self.table.see(reading_id)
        self._update_totals()

    def _update_totals(self, processed=None):
        if processed is not None:
            self.processed = processed
        pending = max(self.total - self.processed, 0)
        percent = 100 * self.processed / self.total if self.total else 100
        self.totals_var.set(
            f"Processadas: {self.processed} de {self.total}  |  "
            f"Pendentes: {pending}  |  {percent:.0f}%"
        )
        self.bar.configure(value=self.processed if self.total else 1)

    def _cancel(self):
        self.on_cancel()
        self.current_var.set("Cancelamento solicitado. A imagem em andamento será concluída.")
        self.cancel_button.configure(state="disabled")

    def finish(self, summary):
        self.bar.stop()
        self.current_var.set(
            "Processamento cancelado." if summary.cancelled else "Processamento concluído."
        )
        self._update_totals(summary.newly_processed)
        self.cancel_button.configure(text="Fechar", state="normal", command=self.destroy,
                                     bootstyle="secondary outline")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.show()

    def fail(self, error):
        self.bar.stop()
        self.current_var.set(f"Erro no processamento: {error}")
        self.cancel_button.configure(text="Fechar", state="normal", command=self.destroy,
                                     bootstyle="secondary outline")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.show()
