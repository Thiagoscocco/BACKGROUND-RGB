"""Read-only Google Drive access for loading BackgroundRGB parcel batches."""

import json
import os
import re
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = PROJECT_DIR / "referencia_drive" / "sevsearch_software"
TOKEN_PATH = REFERENCE_DIR / "data" / "google_token.json"
CACHE_DIR = PROJECT_DIR / "data" / "drive_cache"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
PARCEL_PATTERN = re.compile(r"^P\d+_", re.IGNORECASE)


class DriveSourceError(RuntimeError):
    pass


class DriveSourceClient:
    """Uses the token already created by SevSearch; never writes to Drive."""

    def __init__(self):
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaIoBaseDownload
        except ImportError as exc:
            raise DriveSourceError(
                "As dependências do Google Drive não estão instaladas. "
                "Execute: .venv/bin/python -m pip install -r requirements.txt"
            ) from exc

        self._request_class = Request
        self._credentials_class = Credentials
        self._build = build
        self._downloader_class = MediaIoBaseDownload
        self.credentials = None
        self.service = None
        self.email = ""
        self._connect_from_sevsearch_token()

    def _connect_from_sevsearch_token(self):
        if not TOKEN_PATH.is_file():
            raise DriveSourceError(
                "Token do SevSearch não encontrado. Abra o SevSearch e conecte o Google Drive "
                "uma vez para autorizar esta conta."
            )
        try:
            credentials = self._credentials_class.from_authorized_user_file(
                str(TOKEN_PATH), [DRIVE_SCOPE]
            )
        except (OSError, ValueError) as exc:
            raise DriveSourceError("O token salvo pelo SevSearch não é válido.") from exc
        self.credentials = credentials
        if not credentials.valid:
            if credentials.expired and credentials.refresh_token:
                try:
                    credentials.refresh(self._request_class())
                except Exception as exc:
                    raise DriveSourceError(
                        "Não foi possível atualizar o token. Reconecte o Google Drive no SevSearch."
                    ) from exc
                TOKEN_PATH.write_text(credentials.to_json(), encoding="utf-8")
                try:
                    os.chmod(TOKEN_PATH, 0o600)
                except OSError:
                    pass
            else:
                raise DriveSourceError(
                    "O token do SevSearch expirou. Reconecte o Google Drive pelo SevSearch."
                )
        self.service = self._build("drive", "v3", credentials=credentials, cache_discovery=False)
        try:
            about = self.service.about().get(fields="user(emailAddress)").execute()
            self.email = about.get("user", {}).get("emailAddress", "Conta Google")
        except Exception as exc:
            self.service = None
            raise DriveSourceError(
                "Não foi possível acessar o Google Drive com o token do SevSearch."
            ) from exc

    def fork(self):
        """Create an independent API transport for background downloads."""
        client = object.__new__(DriveSourceClient)
        client._request_class = self._request_class
        client._credentials_class = self._credentials_class
        client._build = self._build
        client._downloader_class = self._downloader_class
        client.email = self.email
        client.credentials = self._credentials_class.from_authorized_user_info(
            json.loads(self.credentials.to_json()), [DRIVE_SCOPE]
        )
        if not client.credentials.valid:
            if not client.credentials.expired or not client.credentials.refresh_token:
                raise DriveSourceError("Reconecte o Google Drive pelo SevSearch.")
            client.credentials.refresh(self._request_class())
            TOKEN_PATH.write_text(client.credentials.to_json(), encoding="utf-8")
            try:
                os.chmod(TOKEN_PATH, 0o600)
            except OSError:
                pass
        client.service = client._build(
            "drive", "v3", credentials=client.credentials, cache_discovery=False
        )
        return client

    def list_children(self, folder_id):
        if self.service is None:
            raise DriveSourceError("Conecte o Google Drive pelo SevSearch e tente novamente.")
        files = []
        page_token = None
        try:
            while True:
                response = self.service.files().list(
                    q=f"'{folder_id}' in parents and trashed = false",
                    fields="nextPageToken,files(id,name,mimeType,modifiedTime,size)",
                    pageSize=1000,
                    pageToken=page_token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                ).execute()
                files.extend(response.get("files", []))
                page_token = response.get("nextPageToken")
                if not page_token:
                    return files
        except Exception as exc:
            raise DriveSourceError(f"Não foi possível listar uma pasta do Drive: {exc}") from exc

    def download_image(self, image):
        from io import FileIO

        safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", image["id"])
        modified = re.sub(r"[^A-Za-z0-9_-]", "", image.get("modifiedTime", "")) or "unknown"
        suffix = Path(image["name"]).suffix.lower()
        destination = CACHE_DIR / f"{safe_id}_{modified}{suffix}"
        if destination.is_file() and destination.stat().st_size:
            return destination
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        try:
            request = self.service.files().get_media(fileId=image["id"])
            with FileIO(temporary, "w") as output:
                downloader = self._downloader_class(output, request, chunksize=2 * 1024 * 1024)
                complete = False
                while not complete:
                    _, complete = downloader.next_chunk()
            temporary.replace(destination)
        except Exception as exc:
            temporary.unlink(missing_ok=True)
            raise DriveSourceError(f"Falha ao baixar {image['name']}: {exc}") from exc
        return destination


class DriveParcelPicker:
    """Small folder navigator; allows selecting distinct parcel folders in one block."""

    def __init__(self, parent, client):
        import tkinter as tk
        from tkinter import messagebox, ttk

        self.messagebox = messagebox
        self.client = client
        self.selected_parcels = []
        self.window = tk.Toplevel(parent)
        self.window.title("Carregar parcelas do Google Drive")
        self.window.transient(parent)
        self.window.geometry("620x480")
        self.window.minsize(480, 360)
        self.window.grab_set()
        self.path = []
        self.folders = []
        self.parcel_level = False

        body = ttk.Frame(self.window, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Google Drive conectado: {client.email}").pack(anchor="w")
        self.path_var = tk.StringVar()
        ttk.Label(body, textvariable=self.path_var, wraplength=570).pack(anchor="w", pady=(8, 6))
        list_frame = ttk.Frame(body)
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, selectmode="extended", exportselection=False)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.listbox.bind("<Double-Button-1>", self._activate)
        self.listbox.bind("<<ListboxSelect>>", lambda _event: self._update_buttons())

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(10, 0))
        self.back_button = ttk.Button(actions, text="Voltar", command=self._back)
        self.back_button.pack(side="left")
        self.open_button = ttk.Button(actions, text="Abrir pasta", command=self._open_selected)
        self.open_button.pack(side="left", padx=(6, 0))
        self.choose_button = ttk.Button(
            actions, text="Usar parcelas selecionadas", command=self._choose, state="disabled"
        )
        self.choose_button.pack(side="right")
        ttk.Button(actions, text="Cancelar", command=self.window.destroy).pack(
            side="right", padx=(0, 6)
        )

        root_id = "root"
        try:
            root_info = client.service.files().get(
                fileId=root_id, fields="id,name,mimeType", supportsAllDrives=True
            ).execute()
            if root_info.get("mimeType") != FOLDER_MIME_TYPE:
                raise DriveSourceError("A pasta raiz configurada no SevSearch não é válida.")
            self.path = [root_info]
            children = self._list_folders(root_id)
            field_collector = next(
                (item for item in children if item["name"].casefold() == "field collector v1"),
                None,
            )
            if field_collector:
                self.path.append(field_collector)
                children = self._list_folders(field_collector["id"])
                background_folder = next(
                    (item for item in children if item["name"].casefold() == "backgroundrgb"),
                    None,
                )
                if background_folder:
                    self.path.append(background_folder)
            self._render()
        except Exception as exc:
            self.messagebox.showerror("Google Drive", str(exc), parent=self.window)
            self.window.destroy()

    def _list_folders(self, folder_id):
        files = [item for item in self.client.list_children(folder_id)
                 if item.get("mimeType") == FOLDER_MIME_TYPE]
        files.sort(key=lambda item: (item["name"].casefold(), item["id"]))
        if files and all(PARCEL_PATTERN.match(item["name"]) for item in files):
            unique = []
            seen = set()
            for item in files:
                key = item["name"].casefold()
                if key not in seen:
                    unique.append(item)
                    seen.add(key)
            files = unique
        return files

    def _render(self):
        current = self.path[-1]
        self.path_var.set(" / ".join(item["name"] for item in self.path))
        self.folders = self._list_folders(current["id"])
        self.parcel_level = bool(self.folders) and all(
            PARCEL_PATTERN.match(item["name"]) for item in self.folders
        )
        self.listbox.delete(0, "end")
        for item in self.folders:
            self.listbox.insert("end", item["name"])
        self.back_button.configure(state="normal" if len(self.path) > 1 else "disabled")
        self.open_button.configure(text="Abrir parcela" if self.parcel_level else "Abrir pasta")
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
            self.messagebox.showerror("Google Drive", str(exc), parent=self.window)

    def _back(self):
        if len(self.path) > 1:
            self.path.pop()
            self._render()

    def _choose(self):
        selected = self.listbox.curselection()
        if not self.parcel_level or not selected:
            return
        selected_folders = [self.folders[index] for index in selected]
        parcels = []
        try:
            for folder in selected_folders:
                files = self.client.list_children(folder["id"])
                images = [item for item in files
                          if Path(item.get("name", "")).suffix.lower() in IMAGE_SUFFIXES]
                images.sort(key=lambda item: item["name"].casefold())
                if not images:
                    continue
                path_names = [item["name"] for item in self.path]
                export_name = "_".join(path_names[-3:] + [folder["name"]])
                export_name = re.sub(r"[^\w.-]+", "_", export_name, flags=re.UNICODE).strip("_.")
                parcels.append({
                    "id": folder["id"],
                    "name": folder["name"],
                    "path": path_names + [folder["name"]],
                    "export_name": export_name or folder["name"],
                    "images": images,
                })
        except Exception as exc:
            self.messagebox.showerror("Google Drive", str(exc), parent=self.window)
            return
        if not parcels:
            self.messagebox.showwarning(
                "Google Drive", "As parcelas selecionadas não contêm imagens JPG ou PNG.",
                parent=self.window,
            )
            return
        self.selected_parcels = parcels
        self.window.destroy()
