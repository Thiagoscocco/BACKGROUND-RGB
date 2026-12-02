import json

import numpy as np

PROFILE_KIND = "easyiop.directed"
PROFILE_VERSION = 2
PROFILE_FILETYPES = [("Calibração BackgroundRGB", "*.iop.json"), ("JSON", "*.json")]
PROFILE_EXTENSION = ".iop.json"
SENSITIVITY_KEYS = ("planta", "palha", "limpeza")


def write_profile(file_path, sensitivities, calibration):
    payload = {
        "version": PROFILE_VERSION,
        "kind": PROFILE_KIND,
        "sensibilidades": sensitivities,
        "calibracao": calibration
    }
    with open(file_path, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, indent=2, ensure_ascii=False)


def read_profile(file_path):
    with open(file_path, "r", encoding="utf-8") as fp:
        return json.load(fp)


def is_directed_profile(payload):
    return (
        isinstance(payload, dict)
        and payload.get("kind") == PROFILE_KIND
        and payload.get("version") == PROFILE_VERSION
    )


def extract_sensitivities(payload):
    candidate = payload.get("sensibilidades")
    if not isinstance(candidate, dict):
        return None
    try:
        values = {key: float(candidate[key]) for key in SENSITIVITY_KEYS}
    except (KeyError, TypeError, ValueError):
        return None
    if not all(np.isfinite(value) for value in values.values()):
        return None
    return values
