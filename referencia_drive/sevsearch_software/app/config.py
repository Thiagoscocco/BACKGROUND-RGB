from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = APP_DIR.parent
DATA_DIR = APP_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
RESULTS_DIR = DATA_DIR / "results"
SETTINGS_PATH = DATA_DIR / "settings.json"
DATABASE_PATH = DATA_DIR / "sevsearch.sqlite3"
TOKEN_PATH = DATA_DIR / "google_token.json"
ROOT_FOLDER_ID = "14sYN1eFuWE2u-G_XcOxtdFrDDmZWr7Fu"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
DAMAGE_MODES = {
    "necrotic": "Pontos necróticos",
    "necrotic_chlorotic": "Pontos necróticos e cloróticos",
}
DEFAULT_DAMAGE_MODE = "necrotic_chlorotic"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
# Bump when inference or pixel-to-mask alignment changes so stored results are recomputed.
PROCESSING_VERSION = 2


def ensure_data_dirs():
    for path in (DATA_DIR, CACHE_DIR, RESULTS_DIR):
        path.mkdir(parents=True, exist_ok=True)
