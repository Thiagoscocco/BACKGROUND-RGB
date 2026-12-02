import os
from pathlib import Path

APP_NAME = "BackgroundRGB"
AUTHOR_CREDIT = "DEV Thiagoscocco 2026"

# Pastas
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
ASSETS_DIR = PACKAGE_DIR / "assets"
DATA_DIR = PROJECT_ROOT / "data"

# Recursos visuais
LOGO_PATH = ASSETS_DIR / "logo_thiago.png"
ICON_PATH = ASSETS_DIR / "logo_thiago.ico"

# Imagens de entrada
SUPPORTED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
SUPPORTED_IMAGE_FILETYPES = [("Imagens", "*.jpg *.jpeg *.png *.JPG *.JPEG *.PNG")]

# Tamanho máximo usado pela opção "Reduzir qualidade da imagem"
REFERENCE_MAX_WIDTH = 1024
REFERENCE_MAX_HEIGHT = 768

# Configuração do usuário, fora do projeto (no Windows: %APPDATA%\BackgroundRGB)
USER_CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home() / ".config") / APP_NAME

# Google Drive: login próprio, somente leitura
GOOGLE_CLIENT_SECRET_PATH = USER_CONFIG_DIR / "google_client_secret.json"
DRIVE_TOKEN_PATH = USER_CONFIG_DIR / "google_token.json"
DRIVE_CACHE_DIR = DATA_DIR / "drive_cache"
# Caminho, a partir de "Meu Drive", até a pasta que o app do celular alimenta
DRIVE_APP_FOLDER_PATH = ("Field Collector v1", "BackgroundRGB")

# Banco de resultados: o arquivo oficial fica na pasta BackgroundRGB do Drive;
# o software trabalha numa cópia local e a envia ao Drive a cada gravação.
RESULTS_DB_NAME = "backgroundrgb_dados.db"
LOCAL_DATA_DIR = USER_CONFIG_DIR / "dados"
LOCAL_RESULTS_DB_PATH = LOCAL_DATA_DIR / RESULTS_DB_NAME
RESULTS_SYNC_STATE_PATH = LOCAL_DATA_DIR / "sincronizacao.json"

# Preferências do usuário (calibrações recentes etc.)
USER_SETTINGS_PATH = USER_CONFIG_DIR / "preferencias.json"
RECENT_CALIBRATIONS_LIMIT = 8

# Colunas dos arquivos de resultado (CSV e planilha)
RESULT_COLUMNS = ("Imagem", "Planta (%)", "Palhada (%)", "Solo (%)", "Descarte (%)")
RESULT_SHEET_NAME = "Classificação"
