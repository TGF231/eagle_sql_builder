import logging
import os
import sys
from pathlib import Path

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


class Config:
    APP_NAME = "Eagle SQL Builder - Firebird 2.5"
    DDL_FILES = [str(BASE_DIR / "diagrama_completo_eagle.txt"),
                 str(BASE_DIR / "diagrama_tables_eagle.txt")]
    DDL_FILE = DDL_FILES[0]  # compat
    STATIC_DIR = str(BASE_DIR / "app" / "static")
    OUTPUT_DIR = str(Path.home() / "eagle_scripts")
    FB_BIN = r"C:\Program Files\Firebird\Firebird_2_5\bin"
    # Candidatos testados pelo executar.bat em tempo de execução, nesta ordem
    FB_BIN_CANDIDATES = [
        r"%ProgramFiles%\Firebird\Firebird_2_5\bin",
        r"%ProgramFiles(x86)%\Firebird\Firebird_2_5\bin",
        r"C:\Firebird\Firebird_2_5\bin",
    ]
    ISQL_EXE = "isql.exe"
    GBAK_EXE = "gbak.exe"
    DEFAULT_USER = "SYSDBA"
    DEFAULT_PASSWORD = "masterkey"
    CHARSET = "WIN1252"
    LOG_LEVEL = logging.INFO
    MAX_GRID_ROWS = 5000
    DARK_THEME = False
    ALL_ROWS_CAP = 2_000_000  # teto de segurança do "Carregar tudo" (memória)


class DevConfig(Config):
    LOG_LEVEL = logging.DEBUG


class ProdConfig(Config):
    pass


def get_config():
    return DevConfig if os.environ.get("EAGLE_ENV") == "dev" else ProdConfig


def setup_logging(cfg):
    os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
    logging.basicConfig(
        level=cfg.LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(os.path.join(cfg.OUTPUT_DIR, "eagle_builder.log"), encoding="utf-8"),
        ],
    )
