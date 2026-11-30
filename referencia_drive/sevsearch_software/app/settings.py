import json
import re
from dataclasses import dataclass
from pathlib import Path

from .config import DATA_DIR, PROJECT_DIR, ROOT_FOLDER_ID, SETTINGS_PATH, ensure_data_dirs
from .processing_engine.config import DEFAULT_MODEL_REVISION, normalize_model_revision


@dataclass
class Settings:
    confidence: float = 0.6
    model_revision: str = DEFAULT_MODEL_REVISION
    root_folder_id: str = ROOT_FOLDER_ID
    credentials_path: str = ""

    @classmethod
    def load(cls):
        ensure_data_dirs()
        discovered_credentials = find_desktop_credentials()
        if not SETTINGS_PATH.exists():
            settings = cls(credentials_path=discovered_credentials)
            settings.save()
            return settings
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return cls(credentials_path=discovered_credentials)
            confidence = float(data.get("confidence", 0.6))
            if not 0.05 <= confidence <= 0.95:
                confidence = 0.6
            configured_credentials = str(data.get("credentials_path") or "").strip()
            model_revision = normalize_model_revision(data.get("model_revision", DEFAULT_MODEL_REVISION))
            if not Path(configured_credentials).expanduser().is_file():
                configured_credentials = discovered_credentials
            settings = cls(
                confidence=confidence,
                model_revision=model_revision,
                root_folder_id=normalize_folder_id(str(data.get("root_folder_id") or ROOT_FOLDER_ID)),
                credentials_path=str(Path(configured_credentials).expanduser().resolve())
                if configured_credentials else "",
            )
            if (settings.credentials_path != str(data.get("credentials_path") or "").strip()
                    or "model_revision" not in data
                    or settings.model_revision != data.get("model_revision", DEFAULT_MODEL_REVISION)):
                settings.save()
            return settings
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return cls(credentials_path=discovered_credentials)

    def save(self):
        ensure_data_dirs()
        payload = {
            "confidence": round(float(self.confidence), 4),
            "model_revision": normalize_model_revision(self.model_revision),
            "root_folder_id": normalize_folder_id(self.root_folder_id),
            "credentials_path": self.credentials_path.strip(),
        }
        temporary = SETTINGS_PATH.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(SETTINGS_PATH)


def normalize_folder_id(value):
    value = value.strip()
    match = re.search(r"/folders/([A-Za-z0-9_-]+)", value)
    return match.group(1) if match else value


def find_desktop_credentials():
    search_dirs = (DATA_DIR / "credentials", PROJECT_DIR)
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("client_secret_*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and isinstance(data.get("installed"), dict):
                return str(path.resolve())
    return ""
