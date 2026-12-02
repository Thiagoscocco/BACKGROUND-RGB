import tkinter as tk
from tkinter import messagebox, ttk

from backgroundrgb.storage import results_db
from backgroundrgb.ui.window_utils import center_on_screen


def _br_date(iso):
    if not iso:
        return "sem data"
    year, month, day = iso[:10].split("-")
    return f"{day}/{month}/{year}"


class ResultsManager(tk.Toplevel):
    def __init__(self, parent, get_client, on_changed=None):
        super().__init__(parent)
        self.title("Gerenciar dados salvos")
        center_on_screen(self, 820, 520)
        self.minsize(640, 360)
        self.transient(parent)
        self.get_client = get_client
        self.on_changed = on_changed
        self._leaf_keys = {}

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text="Selecione um item e clique em Excluir. Excluir um experimento, leitura ou talhão "
                 "remove todas as parcelas dentro dele. Para corrigir uma parcela, basta reprocessá-la "
                 "e sobrescrever.",
            wraplength=780, justify="left"
        ).pack(anchor="w", pady=(0, 8))

        tree_frame = ttk.Frame(body)
        tree_frame.pack(fill="both", expand=True)
        columns = ("imagens", "processado", "calibracao")
        self.tree = ttk.Treeview(tree_frame, columns=columns, selectmode="browse")
        self.tree.heading("#0", text="Experimento › Leitura › Talhão › Parcela")
        self.tree.heading("imagens", text="Imagens")
        self.tree.heading("processado", text="Processado em")
        self.tree.heading("calibracao", text="Calibração")
        self.tree.column("#0", width=330)
        self.tree.column("imagens", width=70, anchor="center")
        self.tree.column("processado", width=150, anchor="center")
        self.tree.column("calibracao", width=200)
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="Excluir selecionado", command=self._delete_selected).pack(side="left")
        ttk.Button(actions, text="Fechar", command=self.destroy).pack(side="right")
        self.status_var = tk.StringVar()
        ttk.Label(actions, textvariable=self.status_var).pack(side="left", padx=(12, 0))
        self._populate()

    def _populate(self):
        self.tree.delete(*self.tree.get_children())
        self._leaf_keys.clear()
        rows = results_db.processamentos_overview()
        for row in rows:
            exp_id = f"e|{row['experimento_codigo']}"
            lei_id = f"{exp_id}|{row['leitura_codigo']}"
            tal_id = f"{lei_id}|{row['talhao_codigo']}"
            par_id = f"{tal_id}|{row['parcela_codigo']}"
            if not self.tree.exists(exp_id):
                self.tree.insert("", "end", exp_id, open=True,
                                 text=f"{row['experimento_codigo']} {row['experimento_nome']}")
            if not self.tree.exists(lei_id):
                self.tree.insert(exp_id, "end", lei_id, open=True,
                                 text=f"{row['leitura_codigo']} ({_br_date(row['leitura_data'])})")
            if not self.tree.exists(tal_id):
                self.tree.insert(lei_id, "end", tal_id, open=False,
                                 text=f"{row['talhao_codigo']} {row['talhao_nome']}")
            self.tree.insert(
                tal_id, "end", par_id,
                text=f"{row['parcela_codigo']} {row['parcela_nome']}",
                values=(
                    row["n_imagens"],
                    row["processado_em"].replace("T", " "),
                    row["calibracao_nome"] or "—",
                ),
            )
            self._leaf_keys[par_id] = (
                row["experimento_codigo"], row["leitura_codigo"], row["talhao_codigo"], row["parcela_codigo"]
            )
        self.status_var.set(f"{len(rows)} parcela(s) salva(s).")

    def _keys_under(self, item):
        if item in self._leaf_keys:
            return [self._leaf_keys[item]]
        keys = []
        for child in self.tree.get_children(item):
            keys.extend(self._keys_under(child))
        return keys

    def _delete_selected(self):
        from backgroundrgb.integrations.google_drive import DriveSourceError
        from backgroundrgb.integrations.results_sync import ResultsSync, mark_pending_upload

        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Gerenciar dados", "Selecione um item para excluir.", parent=self)
            return
        keys = self._keys_under(selection[0])
        if not keys:
            return
        client = self.get_client()
        if client is None:
            messagebox.showwarning(
                "Gerenciar dados",
                "Conecte ao Google Drive para excluir. Assim o banco do Drive continua igual ao do computador.",
                parent=self,
            )
            return
        label = self.tree.item(selection[0], "text")
        if not messagebox.askyesno(
            "Gerenciar dados",
            f"Excluir {len(keys)} parcela(s) salva(s) em:\n{label}\n\nEsta ação não pode ser desfeita.",
            parent=self,
        ):
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            sync = ResultsSync(client)
            warning = sync.pull()
            if warning:
                messagebox.showwarning("Gerenciar dados", warning, parent=self)
            mark_pending_upload()
            deleted = results_db.delete_processamentos(keys)
            try:
                sync.push()
                note = ""
            except (DriveSourceError, OSError) as exc:
                note = f"\nO envio ao Drive falhou e será refeito na próxima conexão.\n{exc}"
            messagebox.showinfo("Gerenciar dados", f"{deleted} parcela(s) excluída(s).{note}", parent=self)
        except (DriveSourceError, OSError) as exc:
            messagebox.showerror("Gerenciar dados", f"Não foi possível excluir.\n{exc}", parent=self)
        finally:
            self.config(cursor="")
        self._populate()
        if self.on_changed:
            self.on_changed()
