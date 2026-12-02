import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from backgroundrgb.config import DRIVE_APP_FOLDER_PATH
from backgroundrgb.integrations.field_collector import (
    build_parcel_key,
    merge_same_name_folders,
    unique_images,
)
from backgroundrgb.integrations.google_drive import (
    FOLDER_MIME_TYPE,
    IMAGE_SUFFIXES,
    PARCEL_PATTERN,
)
from backgroundrgb.ui.window_utils import center_on_screen


class DriveParcelPicker:

    def __init__(self, parent, client):
        self.client = client
        self.selected_parcels = []
        self.selected_index = 0
        self.window = tk.Toplevel(parent)
        self.window.title("Carregar parcela do Google Drive")
        self.window.transient(parent)
        center_on_screen(self.window, 620, 480)
        self.window.minsize(480, 360)
        self.window.grab_set()
        self.path = []
        self.app_path = []
        self.folders = []
        self.parcel_level = False

        body = ttk.Frame(self.window, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Google Drive conectado: {client.email}").pack(anchor="w")
        self.path_var = tk.StringVar()
        ttk.Label(body, textvariable=self.path_var, wraplength=570).pack(anchor="w", pady=(8, 6))
        list_frame = ttk.Frame(body)
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, selectmode="browse", exportselection=False)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.listbox.bind("<Double-Button-1>", self._activate)
        self.listbox.bind("<Return>", self._activate)
        self.listbox.bind("<<ListboxSelect>>", lambda _event: self._update_buttons())

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(10, 0))
        self.back_button = ttk.Button(actions, text="Voltar", command=self._back)
        self.back_button.pack(side="left")
        self.open_button = ttk.Button(actions, text="Abrir pasta", command=self._open_selected)
        self.open_button.pack(side="left", padx=(6, 0))
        self.choose_button = ttk.Button(
            actions, text="Abrir parcela", command=self._choose, state="disabled"
        )
        self.choose_button.pack(side="right")
        ttk.Button(actions, text="Cancelar", command=self.window.destroy).pack(
            side="right", padx=(0, 6)
        )

        try:
            # Abre direto na pasta do BackgroundRGB (ou no ponto mais próximo que existir).
            self.app_path = client.app_folder_path()
            self.path = list(self.app_path)
            self._render()
        except Exception as exc:
            messagebox.showerror("Google Drive", str(exc), parent=self.window)
            self.window.destroy()

    @staticmethod
    def _ids(item):
        return item.get("ids") or [item["id"]]

    def _children(self, item):
        files = []
        for folder_id in self._ids(item):
            files.extend(self.client.list_children(folder_id))
        return files

    def _list_folders(self, item):
        return merge_same_name_folders(
            [entry for entry in self._children(item) if entry.get("mimeType") == FOLDER_MIME_TYPE]
        )

    def _render(self):
        current = self.path[-1]
        self.path_var.set(" / ".join(item["name"] for item in self.path))
        self.folders = self._list_folders(current)
        self.parcel_level = bool(self.folders) and all(
            PARCEL_PATTERN.match(item["name"]) for item in self.folders
        )
        self.listbox.delete(0, "end")
        for item in self.folders:
            self.listbox.insert("end", item["name"])
        self.back_button.configure(state="normal" if len(self.path) > 1 else "disabled")
        self._update_buttons()

    def _update_buttons(self):
        selection = self.listbox.curselection()
        self.choose_button.configure(
            state="normal" if self.parcel_level and selection else "disabled"
        )
        self.open_button.configure(
            state="normal" if selection and not self.parcel_level else "disabled"
        )

    def _activate(self, _event=None):
        if self.parcel_level:
            self._choose()
        else:
            self._open_selected()

    def _open_selected(self):
        selected = self.listbox.curselection()
        if not selected:
            return
        self.path.append(self.folders[selected[0]])
        try:
            self._render()
        except Exception as exc:
            self.path.pop()
            messagebox.showerror("Google Drive", str(exc), parent=self.window)

    def _back(self):
        if len(self.path) > 1:
            self.path.pop()
            self._render()

    def _structure_folders(self):
        complete_app_path = len(self.app_path) == 1 + len(DRIVE_APP_FOLDER_PATH)
        if not complete_app_path or len(self.path) != len(self.app_path) + 3:
            return None
        if [item["id"] for item in self.path[:len(self.app_path)]] != [item["id"] for item in self.app_path]:
            return None
        return self.path[-3], self.path[-2], self.path[-1]

    def _choose(self):
        selected = self.listbox.curselection()
        if not self.parcel_level or not selected:
            return
        chosen_name = self.folders[selected[0]]["name"]
        structure = self._structure_folders()
        path_names = [item["name"] for item in self.path]
        parcels = []
        try:
            for folder in self.folders:
                images = unique_images([
                    item for item in self._children(folder)
                    if item.get("mimeType") != FOLDER_MIME_TYPE
                    and Path(item.get("name", "")).suffix.lower() in IMAGE_SUFFIXES
                ])
                if not images:
                    continue
                export_name = "_".join(path_names[-3:] + [folder["name"]])
                export_name = re.sub(r"[^\w.-]+", "_", export_name, flags=re.UNICODE).strip("_.")
                parcels.append({
                    "id": folder["id"],
                    "name": folder["name"],
                    "path": path_names + [folder["name"]],
                    "export_name": export_name or folder["name"],
                    "images": images,
                    "key": build_parcel_key(*structure, folder["name"]) if structure else None,
                })
        except Exception as exc:
            messagebox.showerror("Google Drive", str(exc), parent=self.window)
            return
        index = next((i for i, parcel in enumerate(parcels) if parcel["name"] == chosen_name), None)
        if index is None:
            messagebox.showwarning(
                "Google Drive", f"A parcela {chosen_name} não contém imagens JPG ou PNG.",
                parent=self.window,
            )
            return
        self.selected_parcels = parcels
        self.selected_index = index
        self.window.destroy()
