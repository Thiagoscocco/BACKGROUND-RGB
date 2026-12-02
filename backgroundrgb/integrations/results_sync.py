import json
import os
from datetime import datetime

from backgroundrgb.config import (
    DRIVE_APP_FOLDER_PATH,
    LOCAL_RESULTS_DB_PATH,
    RESULTS_DB_NAME,
    RESULTS_SYNC_STATE_PATH,
)
from backgroundrgb.integrations.google_drive import DriveSourceError
from backgroundrgb.storage.results_db import check_database

DB_MIMETYPE = "application/x-sqlite3"


def _load_state():
    try:
        data = json.loads(RESULTS_SYNC_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(state):
    RESULTS_SYNC_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = RESULTS_SYNC_STATE_PATH.with_name(f"{RESULTS_SYNC_STATE_PATH.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
        os.replace(temporary, RESULTS_SYNC_STATE_PATH)
    finally:
        temporary.unlink(missing_ok=True)


def has_pending_upload():
    return bool(_load_state().get("pending_upload")) and LOCAL_RESULTS_DB_PATH.is_file()


def mark_pending_upload():
    state = _load_state()
    state["pending_upload"] = True
    _save_state(state)


class ResultsSync:
    def __init__(self, client):
        self.client = client
        self._folder_id = None

    def _app_folder_id(self):
        if self._folder_id is None:
            path = self.client.app_folder_path()
            expected = [name.casefold() for name in DRIVE_APP_FOLDER_PATH]
            if [item["name"].casefold() for item in path[1:]] != expected:
                raise DriveSourceError(
                    "A pasta " + " / ".join(DRIVE_APP_FOLDER_PATH)
                    + " não foi encontrada no Google Drive."
                )
            self._folder_id = path[-1]["id"]
        return self._folder_id

    def pull(self):
        state = _load_state()
        remote = self.client.find_file(self._app_folder_id(), RESULTS_DB_NAME)
        local_exists = LOCAL_RESULTS_DB_PATH.is_file()

        if remote is None:
            # Ainda não existe no Drive (ou foi apagado): a cópia local será enviada.
            if state.get("file_id") or state.get("remote_md5"):
                state.update(file_id=None, remote_md5=None, pending_upload=local_exists)
                _save_state(state)
            return None

        if local_exists and remote.get("md5Checksum") == state.get("remote_md5"):
            if state.get("file_id") != remote["id"]:
                state["file_id"] = remote["id"]
                _save_state(state)
            return None  # o Drive não mudou desde a última sincronização

        warning = None
        if local_exists and state.get("pending_upload"):
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = LOCAL_RESULTS_DB_PATH.with_name(
                f"{LOCAL_RESULTS_DB_PATH.stem}_conflito_{stamp}{LOCAL_RESULTS_DB_PATH.suffix}"
            )
            os.replace(LOCAL_RESULTS_DB_PATH, backup)
            warning = (
                "O banco no Drive foi alterado enquanto havia gravações locais não enviadas.\n"
                "A versão do Drive foi mantida e a cópia local foi guardada em:\n"
                f"{backup}"
            )

        temporary = LOCAL_RESULTS_DB_PATH.with_name(f"{LOCAL_RESULTS_DB_PATH.name}.download")
        try:
            self.client.download_file(remote["id"], temporary)
            try:
                check_database(temporary)
            except ValueError as exc:
                raise DriveSourceError(
                    f"O arquivo {RESULTS_DB_NAME} no Drive não pôde ser usado: {exc}"
                ) from exc
            os.replace(temporary, LOCAL_RESULTS_DB_PATH)
        finally:
            temporary.unlink(missing_ok=True)

        state.update(file_id=remote["id"], remote_md5=remote.get("md5Checksum"), pending_upload=False)
        _save_state(state)
        return warning

    def push(self):
        if not LOCAL_RESULTS_DB_PATH.is_file():
            return
        state = _load_state()
        folder_id = self._app_folder_id()
        file_id = state.get("file_id")
        try:
            meta = self.client.upload_file(
                LOCAL_RESULTS_DB_PATH, folder_id, RESULTS_DB_NAME, file_id=file_id, mimetype=DB_MIMETYPE
            )
        except DriveSourceError:
            if not file_id:
                raise
            # o arquivo pode ter sido removido do Drive: cria de novo
            meta = self.client.upload_file(
                LOCAL_RESULTS_DB_PATH, folder_id, RESULTS_DB_NAME, mimetype=DB_MIMETYPE
            )
        state.update(file_id=meta["id"], remote_md5=meta.get("md5Checksum"), pending_upload=False)
        _save_state(state)

    def sync(self):
        warning = self.pull()
        if has_pending_upload():
            self.push()
        return warning
