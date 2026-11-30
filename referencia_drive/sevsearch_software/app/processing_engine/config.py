import json
from pathlib import Path

PROCESSING_DIR = Path(__file__).resolve().parent
MODELS_DIR = PROCESSING_DIR / "models"
MODEL_VERSIONS_DIR = MODELS_DIR / "versions"
MODEL_DIRECTORIES = {
    "rev1": MODEL_VERSIONS_DIR / "rev1",
    "rev2": MODEL_VERSIONS_DIR / "rev2",
}
DEFAULT_MODEL_REVISION = "rev2"
INPUT_WIDTH = 512
INPUT_HEIGHT = 512
DAMAGE_MODE_NECROTIC = "necrotic"
DAMAGE_MODE_NECROTIC_CHLOROTIC = "necrotic_chlorotic"
DEFAULT_DAMAGE_MODE = DAMAGE_MODE_NECROTIC_CHLOROTIC


def normalize_model_revision(revision):
    return revision if revision in MODEL_DIRECTORIES else DEFAULT_MODEL_REVISION


def get_model_metadata(revision):
    revision = normalize_model_revision(revision)
    metadata_path = MODEL_DIRECTORIES[revision] / "model_metadata.json"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Metadados do modelo não encontrados: {metadata_path}")
    return json.loads(metadata_path.read_text(encoding="utf-8"))


def get_model_path(revision):
    revision = normalize_model_revision(revision)
    metadata = get_model_metadata(revision)
    return MODEL_DIRECTORIES[revision] / metadata["model_file"]
