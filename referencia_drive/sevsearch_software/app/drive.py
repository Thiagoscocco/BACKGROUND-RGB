import io
import json
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from .config import CACHE_DIR, DRIVE_SCOPE, TOKEN_PATH, ensure_data_dirs


class DriveClient:
    def __init__(self):
        self.service = None
        self.email = ""
        self.credentials = None

    def connect(self, credentials_path):
        path = Path(credentials_path).expanduser()
        if not path.is_file():
            raise ValueError("Selecione o JSON de um cliente OAuth do tipo Aplicativo para computador.")
        try:
            client_data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("O arquivo de credenciais OAuth não é um JSON válido.") from exc
        if "installed" not in client_data:
            raise ValueError("Este JSON não é de um aplicativo para computador. Crie um cliente OAuth Desktop no Google Cloud.")

        credentials = None
        if TOKEN_PATH.exists():
            try:
                saved = json.loads(TOKEN_PATH.read_text(encoding="utf-8"))
                if saved.get("client_id") == client_data["installed"].get("client_id"):
                    credentials = Credentials.from_authorized_user_info(saved, [DRIVE_SCOPE])
            except (OSError, ValueError, json.JSONDecodeError):
                credentials = None
        if not credentials or not credentials.valid:
            if credentials and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(path), [DRIVE_SCOPE])
                credentials = flow.run_local_server(port=0, open_browser=True)
            ensure_data_dirs()
            TOKEN_PATH.write_text(credentials.to_json(), encoding="utf-8")
            os.chmod(TOKEN_PATH, 0o600)

        self.credentials = credentials
        self.service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        user = self.service.about().get(fields="user(emailAddress)").execute()
        self.email = user.get("user", {}).get("emailAddress", "Conta Google")
        return self.email

    def disconnect(self):
        self.service = None
        self.email = ""
        self.credentials = None
        TOKEN_PATH.unlink(missing_ok=True)

    def fork(self):
        if self.credentials is None:
            raise RuntimeError("Conecte o Google Drive antes de processar.")
        credentials = Credentials.from_authorized_user_info(
            json.loads(self.credentials.to_json()), [DRIVE_SCOPE],
        )
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        client = DriveClient()
        client.credentials = credentials
        client.service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        client.email = self.email
        return client

    def require_connection(self):
        if self.service is None:
            raise RuntimeError("Conecte o Google Drive nas configurações.")
        return self.service

    def get_root(self, folder_id):
        try:
            folder = self.require_connection().files().get(
                fileId=folder_id,
                fields="id,name,mimeType,capabilities(canAddChildren)",
                supportsAllDrives=True,
            ).execute()
        except HttpError as exc:
            if exc.resp.status in (403, 404):
                raise PermissionError(
                    "A pasta raiz SevSearch não está acessível para esta conta. "
                    "Confira o ID e compartilhe a pasta com permissão de editor."
                ) from exc
            raise
        if folder.get("mimeType") != "application/vnd.google-apps.folder":
            raise ValueError("O ID configurado não pertence a uma pasta do Drive.")
        return folder

    def list_children(self, folder_id):
        service = self.require_connection()
        files = []
        token = None
        while True:
            response = service.files().list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields="nextPageToken,files(id,name,mimeType,modifiedTime,size)",
                pageSize=1000,
                pageToken=token,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            ).execute()
            files.extend(response.get("files", []))
            token = response.get("nextPageToken")
            if not token:
                break
        return files

    def create_folder(self, name, parent_id):
        return self.require_connection().files().create(
            body={
                "name": name,
                "mimeType": "application/vnd.google-apps.folder",
                "parents": [parent_id],
            },
            fields="id,name,mimeType",
            supportsAllDrives=True,
        ).execute()

    def download_image(self, file_id, modified_time, name):
        suffix = Path(name).suffix.lower() or ".jpg"
        cache_path = CACHE_DIR / f"{file_id}_{modified_time.replace(':', '').replace('.', '')}{suffix}"
        if cache_path.exists():
            return cache_path
        request = self.require_connection().files().get_media(fileId=file_id)
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request, chunksize=2 * 1024 * 1024)
        complete = False
        while not complete:
            _, complete = downloader.next_chunk()
        temporary = cache_path.with_suffix(f"{suffix}.tmp")
        temporary.write_bytes(buffer.getvalue())
        temporary.replace(cache_path)
        return cache_path

    def replace_image(self, file_id, image_path):
        path = Path(image_path)
        return self.require_connection().files().update(
            fileId=file_id,
            media_body=MediaFileUpload(str(path), mimetype="image/jpeg", resumable=False),
            fields="id,name,modifiedTime,size",
            supportsAllDrives=True,
        ).execute()

    def delete_image(self, file_id):
        self.require_connection().files().delete(fileId=file_id, supportsAllDrives=True).execute()
