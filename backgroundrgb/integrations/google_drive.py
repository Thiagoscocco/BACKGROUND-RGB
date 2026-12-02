import json
import os
import re
from pathlib import Path

from backgroundrgb.config import (
    DRIVE_APP_FOLDER_PATH,
    DRIVE_CACHE_DIR as CACHE_DIR,
    DRIVE_TOKEN_PATH as TOKEN_PATH,
    GOOGLE_CLIENT_SECRET_PATH as CLIENT_SECRET_PATH,
    SUPPORTED_IMAGE_EXTENSIONS,
)

# Leitura de todo o Drive (fotos) + escrita apenas nos arquivos criados pelo próprio
# BackgroundRGB (o banco de resultados). As fotos nunca são alteradas.
DRIVE_SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.file",
]
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
IMAGE_SUFFIXES = set(SUPPORTED_IMAGE_EXTENSIONS)
PARCEL_PATTERN = re.compile(r"^P\d+_", re.IGNORECASE)
LOGIN_TIMEOUT_SECONDS = 300


class DriveSourceError(RuntimeError):
    pass


class DriveLoginRequired(DriveSourceError):
    pass


def _save_token(credentials):
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = TOKEN_PATH.with_name(f"{TOKEN_PATH.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(credentials.to_json(), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, TOKEN_PATH)
    finally:
        temporary.unlink(missing_ok=True)


class DriveSourceClient:

    def __init__(self, interactive=True):
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaIoBaseDownload
        except ImportError as exc:
            raise DriveSourceError(
                "As dependências do Google Drive não estão instaladas. "
                "Com o ambiente virtual ativo, execute: python -m pip install -r requirements.txt"
            ) from exc

        self._request_class = Request
        self._credentials_class = Credentials
        self._build = build
        self._downloader_class = MediaIoBaseDownload
        self.credentials = None
        self.service = None
        self.email = ""
        self._connect(interactive)

    # ------------------------------------------------------------------
    # Autenticação
    # ------------------------------------------------------------------
    def _connect(self, interactive):
        credentials = self._load_saved_credentials()
        if credentials is None:
            if not interactive:
                raise DriveLoginRequired("Entre na conta Google para usar o Drive.")
            credentials = self._login_in_browser()
        self.credentials = credentials
        self.service = self._build("drive", "v3", credentials=credentials, cache_discovery=False)
        try:
            about = self.service.about().get(fields="user(emailAddress)").execute()
            self.email = about.get("user", {}).get("emailAddress", "Conta Google")
        except Exception as exc:
            self.service = None
            raise DriveSourceError(
                f"Não foi possível acessar o Google Drive. Verifique a conexão com a internet.\n{exc}"
            ) from exc

    def _load_saved_credentials(self):
        if not TOKEN_PATH.is_file():
            return None
        try:
            credentials = self._credentials_class.from_authorized_user_file(
                str(TOKEN_PATH), DRIVE_SCOPES
            )
        except (OSError, ValueError):
            return None
        if not credentials.has_scopes(DRIVE_SCOPES):
            return None  # login antigo, sem a permissão de gravar o banco: pede a conta de novo
        if credentials.valid:
            return credentials
        if not (credentials.expired and credentials.refresh_token):
            return None
        from google.auth.exceptions import RefreshError

        try:
            credentials.refresh(self._request_class())
        except RefreshError:
            return None  # login revogado ou expirado: pede a conta de novo
        except Exception as exc:
            raise DriveSourceError(
                f"Não foi possível renovar o acesso ao Google Drive. Verifique a internet.\n{exc}"
            ) from exc
        _save_token(credentials)
        return credentials

    def _login_in_browser(self):
        if not CLIENT_SECRET_PATH.is_file():
            raise DriveSourceError(
                "Credencial do Google não encontrada.\n\n"
                "Baixe o arquivo JSON do cliente OAuth (tipo \"App para computador\") no "
                "Google Cloud Console e salve-o como:\n"
                f"{CLIENT_SECRET_PATH}"
            )
        try:
            from google_auth_oauthlib.flow import InstalledAppFlow
        except ImportError as exc:
            raise DriveSourceError(
                "A dependência de login do Google não está instalada. "
                "Com o ambiente virtual ativo, execute: python -m pip install -r requirements.txt"
            ) from exc
        try:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), DRIVE_SCOPES)
            credentials = flow.run_local_server(
                port=0,
                timeout_seconds=LOGIN_TIMEOUT_SECONDS,
                authorization_prompt_message="",
                success_message="Login concluído. Pode fechar esta aba e voltar ao BackgroundRGB.",
            )
        except Exception as exc:
            raise DriveSourceError(f"O login no Google não foi concluído.\n{exc}") from exc
        if credentials is None or not credentials.valid:
            raise DriveSourceError("O login no Google não foi concluído.")
        _save_token(credentials)
        return credentials

    def fork(self):
        client = object.__new__(DriveSourceClient)
        client._request_class = self._request_class
        client._credentials_class = self._credentials_class
        client._build = self._build
        client._downloader_class = self._downloader_class
        client.email = self.email
        client.credentials = self._credentials_class.from_authorized_user_info(
            json.loads(self.credentials.to_json()), DRIVE_SCOPES
        )
        if not client.credentials.valid:
            if not client.credentials.expired or not client.credentials.refresh_token:
                raise DriveSourceError("Reconecte o Google Drive.")
            client.credentials.refresh(self._request_class())
            _save_token(client.credentials)
        client.service = client._build(
            "drive", "v3", credentials=client.credentials, cache_discovery=False
        )
        return client

    # ------------------------------------------------------------------
    # Pastas e arquivos
    # ------------------------------------------------------------------
    def app_folder_path(self):
        try:
            root = self.service.files().get(
                fileId="root", fields="id,name,mimeType", supportsAllDrives=True
            ).execute()
        except Exception as exc:
            raise DriveSourceError(f"Não foi possível abrir o Google Drive: {exc}") from exc
        if root.get("mimeType") != FOLDER_MIME_TYPE:
            raise DriveSourceError("Não foi possível abrir a pasta raiz do Google Drive.")
        path = [root]
        for name in DRIVE_APP_FOLDER_PATH:
            folder = next(
                (item for item in self.list_children(path[-1]["id"])
                 if item.get("mimeType") == FOLDER_MIME_TYPE
                 and item["name"].casefold() == name.casefold()),
                None,
            )
            if folder is None:
                break
            path.append(folder)
        return path

    def list_children(self, folder_id):
        if self.service is None:
            raise DriveSourceError("Conecte o Google Drive e tente novamente.")
        files = []
        page_token = None
        try:
            while True:
                response = self.service.files().list(
                    q=f"'{folder_id}' in parents and trashed = false",
                    fields="nextPageToken,files(id,name,mimeType,modifiedTime,createdTime,size,md5Checksum)",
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

    # ------------------------------------------------------------------
    # Banco de resultados (único arquivo que o BackgroundRGB grava no Drive)
    # ------------------------------------------------------------------
    def find_file(self, parent_id, name):
        safe_name = name.replace("\\", "\\\\").replace("'", "\\'")
        try:
            response = self.service.files().list(
                q=(f"'{parent_id}' in parents and name = '{safe_name}' "
                   f"and mimeType != '{FOLDER_MIME_TYPE}' and trashed = false"),
                fields="files(id,name,md5Checksum,modifiedTime)",
                orderBy="modifiedTime desc",
                pageSize=10,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            ).execute()
        except Exception as exc:
            raise DriveSourceError(f"Não foi possível consultar o Drive: {exc}") from exc
        files = response.get("files", [])
        return files[0] if files else None

    def download_file(self, file_id, destination):
        from io import FileIO

        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            request = self.service.files().get_media(fileId=file_id)
            with FileIO(destination, "w") as output:
                downloader = self._downloader_class(output, request, chunksize=4 * 1024 * 1024)
                complete = False
                while not complete:
                    _, complete = downloader.next_chunk()
        except Exception as exc:
            raise DriveSourceError(f"Não foi possível baixar o arquivo do Drive: {exc}") from exc

    def upload_file(self, local_path, parent_id, name, file_id=None, mimetype="application/octet-stream"):
        from googleapiclient.http import MediaFileUpload

        media = MediaFileUpload(str(local_path), mimetype=mimetype, resumable=False)
        fields = "id,name,md5Checksum,modifiedTime"
        try:
            if file_id:
                return self.service.files().update(
                    fileId=file_id, media_body=media, fields=fields, supportsAllDrives=True
                ).execute()
            return self.service.files().create(
                body={"name": name, "parents": [parent_id]},
                media_body=media, fields=fields, supportsAllDrives=True,
            ).execute()
        except Exception as exc:
            raise DriveSourceError(f"Não foi possível enviar o arquivo ao Drive: {exc}") from exc
