import json
import os
from pathlib import Path

from backgroundrgb.config import RECENT_CALIBRATIONS_LIMIT, USER_SETTINGS_PATH


def load_settings():
    try:
        data = json.loads(USER_SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(settings):
    USER_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = USER_SETTINGS_PATH.with_name(f"{USER_SETTINGS_PATH.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, USER_SETTINGS_PATH)
    finally:
        temporary.unlink(missing_ok=True)


def recent_calibrations():
    paths = load_settings().get("recent_calibrations", [])
    return [p for p in paths if isinstance(p, str) and Path(p).is_file()]


def remember_calibration(file_path):
    settings = load_settings()
    path = str(Path(file_path).resolve())
    recent = [p for p in settings.get("recent_calibrations", [])
              if isinstance(p, str) and os.path.normcase(p) != os.path.normcase(path)]
    settings["recent_calibrations"] = [path] + recent[:RECENT_CALIBRATIONS_LIMIT - 1]
    try:
        save_settings(settings)
    except OSError:
        pass  # preferência não é essencial; o carregamento continua valendo
