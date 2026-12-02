import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from backgroundrgb.ui.window_utils import center_on_screen

SAVED_MARK = "  ✓"


class DriveMixin:
    def _clear_drive_parcel_queue(self):
        self.drive_parcels = []
        self.active_drive_parcel_index = None
        self.drive_parcel_combo.configure(values=())
        self.drive_parcel_var.set("")
        self.drive_parcel_frame.pack_forget()

    # ------------------------------------------------------------------
    # Conexão com a conta Google
    # ------------------------------------------------------------------
    def _auto_connect_drive(self):
        self._connect_drive(interactive=False)

    def _on_load_drive_batch_button(self):
        if self.drive_client is not None:
            self._open_drive_picker(self.drive_client)
            return
        self._connect_drive(interactive=True, on_connected=self._open_drive_picker)

    def connect_drive_interactive(self, on_connected=None):
        if self.drive_client is not None:
            if on_connected:
                on_connected(self.drive_client)
            return
        self._connect_drive(interactive=True, on_connected=on_connected)

    def _connect_drive(self, interactive, on_connected=None):
        if self._drive_connecting:
            return
        from backgroundrgb.integrations.google_drive import (
            TOKEN_PATH,
            DriveLoginRequired,
            DriveSourceClient,
        )

        had_saved_login = TOKEN_PATH.is_file()
        self._drive_connecting = True
        self.btn_load_drive_batch.config(state="disabled")
        if interactive:
            self.drive_status_var.set(
                "Google Drive: conectando… Se o navegador abrir, entre na conta Google."
            )
        events = queue.Queue()

        def connect():
            try:
                events.put(("ok", DriveSourceClient(interactive=interactive)))
            except DriveLoginRequired:
                events.put(("login", None))
            except Exception as exc:
                events.put(("error", str(exc)))

        threading.Thread(target=connect, daemon=True).start()

        def poll_connection():
            try:
                kind, value = events.get_nowait()
            except queue.Empty:
                self.after(150, poll_connection)
                return
            self._drive_connecting = False
            self.btn_load_drive_batch.config(state="normal")
            if kind == "ok":
                self.drive_client = value
                self.drive_status_var.set(f"Google Drive: conectado ({value.email})")
                self._sync_pending_results(value)
                if on_connected:
                    on_connected(value)
            elif kind == "login":
                if had_saved_login:
                    self.drive_status_var.set(
                        "Google Drive: entre novamente na conta (nova permissão para salvar o banco "
                        "de dados). Clique em \"Drive\" na barra de ferramentas."
                    )
                else:
                    self.drive_status_var.set(
                        "Google Drive: não conectado. Clique em \"Drive\" para entrar."
                    )
            else:
                self.drive_status_var.set("Google Drive: sem conexão.")
                if interactive:
                    messagebox.showerror("Google Drive", value, parent=self.winfo_toplevel())

        self.after(150, poll_connection)

    def _sync_pending_results(self, client):
        from backgroundrgb.integrations.results_sync import ResultsSync, has_pending_upload

        if not has_pending_upload():
            return
        events = queue.Queue()

        def sync():
            try:
                events.put(("ok", ResultsSync(client.fork()).sync()))
            except Exception as exc:
                events.put(("error", str(exc)))

        threading.Thread(target=sync, daemon=True).start()

        def poll_sync():
            try:
                kind, value = events.get_nowait()
            except queue.Empty:
                self.after(300, poll_sync)
                return
            if kind == "ok" and value:
                messagebox.showwarning("Banco de dados", value, parent=self.winfo_toplevel())
            elif kind == "error":
                self.drive_status_var.set(
                    f"Google Drive: conectado ({client.email}) • envio do banco pendente"
                )

        self.after(300, poll_sync)

    # ------------------------------------------------------------------
    # Seleção e troca de parcelas
    # ------------------------------------------------------------------
    def _open_drive_picker(self, drive):
        from backgroundrgb.ui.dialogs.drive_parcel_picker import DriveParcelPicker

        picker = DriveParcelPicker(self.winfo_toplevel(), drive)
        if not picker.window.winfo_exists():
            return
        self.winfo_toplevel().wait_window(picker.window)
        if not picker.selected_parcels:
            return
        self._display_drive_parcel_queue(picker.selected_parcels, picker.selected_index)

    def _display_drive_parcel_queue(self, parcels, start_index=0):
        self._clear_drive_parcel_queue()
        self.drive_parcels = parcels
        self._refresh_drive_parcel_labels()
        self.drive_parcel_frame.pack(side="left")
        self._activate_drive_parcel(start_index)

    def _refresh_drive_parcel_labels(self):
        saved = set()
        key = next((p["key"] for p in self.drive_parcels if p.get("key")), None)
        if key is not None:
            try:
                from backgroundrgb.storage.results_db import saved_parcel_codes

                saved = saved_parcel_codes(key.experimento_codigo, key.leitura_codigo, key.talhao_codigo)
            except Exception:
                saved = set()
        labels = [
            parcel["name"] + (SAVED_MARK if parcel.get("key") and parcel["key"].parcela_codigo in saved else "")
            for parcel in self.drive_parcels
        ]
        self.drive_parcel_combo.configure(values=labels)
        if self.active_drive_parcel_index is not None:
            self.drive_parcel_var.set(labels[self.active_drive_parcel_index])

    def _save_active_drive_parcel_state(self):
        if self.active_drive_parcel_index is None:
            return
        self._capture_current_batch_selections()
        self.drive_parcels[self.active_drive_parcel_index]["state"] = {
            "processed_batch_results": self.processed_batch_results,
            "processed_batch_details": self.processed_batch_details,
            "results_signature": self._batch_results_signature,
            "batch_index": self.batch_index,
            "batch_next_index": self.batch_next_index,
            "batch_completed": self._batch_completed,
            "batch_fully_processed": self._batch_fully_processed,
            "calibration_selections": self.batch_calibration_selections,
        }

    def _activate_drive_parcel(self, index):
        if not 0 <= index < len(self.drive_parcels):
            return
        if index == self.active_drive_parcel_index:
            return
        parcel = self.drive_parcels[index]
        if "batch_images" not in parcel:
            # baixa só quando a parcela é aberta; depois continua a ativação
            self._download_drive_parcel(parcel, lambda: self._activate_drive_parcel(index))
            return
        self._save_active_drive_parcel_state()
        state = parcel.get("state") or {}
        self.active_drive_parcel_index = index
        self._refresh_drive_parcel_labels()
        self.batch_folder_path = parcel["export_name"]
        self._set_batch_images(parcel["batch_images"], parcel["display_names"])
        self.processed_batch_results = state.get("processed_batch_results", [])
        self.processed_batch_details = state.get("processed_batch_details", {})
        self._batch_results_signature = state.get("results_signature")
        self._batch_completed = state.get("batch_completed", False)
        self._batch_fully_processed = state.get("batch_fully_processed", False)
        self.batch_calibration_selections = state.get("calibration_selections", {})
        self.batch_mode_var.set(True)
        self.batch_index = -1
        selected_image = state.get("batch_index", -1)
        if selected_image < 0 or selected_image >= len(self.batch_images):
            selected_image = 0
        self.batch_next_index = selected_image
        if self.batch_images:
            if not self._load_batch_image_at_index(selected_image):
                self.load_next_batch_image()
        self._update_batch_controls_state()
        self._update_batch_mean_display()

    def _step_drive_parcel(self, delta):
        if self.active_drive_parcel_index is None:
            return
        index = self.active_drive_parcel_index + delta
        if 0 <= index < len(self.drive_parcels):
            self.drive_parcel_combo.current(index)
            self._activate_drive_parcel(index)

    def _on_drive_parcel_selected(self, _event=None):
        index = self.drive_parcel_combo.current()
        if index >= 0:
            self._activate_drive_parcel(index)

    def active_drive_parcel_key(self):
        if self.active_drive_parcel_index is None or not self.batch_mode_var.get():
            return None
        return self.drive_parcels[self.active_drive_parcel_index].get("key")

    def _download_drive_parcel(self, parcel, on_done):
        drive = self.drive_client
        parent = self.winfo_toplevel()
        total = len(parcel["images"])
        self.drive_parcel_combo.config(state="disabled")
        dialog = tk.Toplevel(parent)
        dialog.title("Baixando imagens do Drive")
        dialog.transient(parent)
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        body = ttk.Frame(dialog, padding=16)
        body.pack(fill="both", expand=True)
        status_var = tk.StringVar(value=f"{parcel['name']}: preparando {total} imagem(ns)…")
        ttk.Label(body, textvariable=status_var).pack(anchor="w", pady=(0, 8))
        progress = ttk.Progressbar(body, mode="determinate", maximum=max(total, 1), length=360)
        progress.pack(fill="x")
        center_on_screen(dialog)
        events = queue.Queue()

        def download():
            try:
                download_client = drive.fork()
                paths = []
                names = {}
                for image in parcel["images"]:
                    path = str(download_client.download_image(image))
                    paths.append(path)
                    names[path] = image.get("display_name", image["name"])
                    events.put(("progress", image["name"]))
                events.put(("done", (paths, names)))
            except Exception as exc:
                events.put(("error", str(exc)))

        threading.Thread(target=download, daemon=True).start()

        def finish():
            dialog.grab_release()
            dialog.destroy()
            self.drive_parcel_combo.config(state="readonly")

        def poll_download():
            try:
                while True:
                    event = events.get_nowait()
                    if event[0] == "progress":
                        progress.step(1)
                        status_var.set(
                            f"{parcel['name']}: baixando {event[1]}… "
                            f"({int(progress.cget('value'))}/{total})"
                        )
                    elif event[0] == "done":
                        finish()
                        parcel["batch_images"], parcel["display_names"] = event[1]
                        on_done()
                        return
                    elif event[0] == "error":
                        finish()
                        self._refresh_drive_parcel_labels()  # volta a mostrar a parcela ativa
                        messagebox.showerror("Google Drive", event[1], parent=parent)
                        return
            except queue.Empty:
                pass
            if dialog.winfo_exists():
                parent.after(100, poll_download)

        parent.after(100, poll_download)
