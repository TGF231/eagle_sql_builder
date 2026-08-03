"""Base das abas: carrega o .ui correspondente e guarda o contexto da aplicação."""
import logging
import os
from dataclasses import dataclass

from PyQt6 import uic
from PyQt6.QtWidgets import QWidget

log = logging.getLogger(__name__)

UI_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui")


@dataclass
class AppContext:
    """Dependências compartilhadas entre as abas (injeção explícita)."""
    cfg: object
    conn_ctrl: object
    query_ctrl: object
    status: object = print          # callable(msg, error=False)
    db_ref: object = lambda: ""     # callable() -> DSN/alias corrente
    fb_bin: object = lambda: None   # callable() -> pasta bin
    credentials: object = lambda: ("", "")   # callable() -> (user, password)


class TabBase(QWidget):
    """Aba que carrega seu layout de um .ui editável no Qt Designer."""
    UI_FILE = ""
    kind = ""

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        uic.loadUi(os.path.join(UI_DIR, self.UI_FILE), self)
        self.setup()

    # --- ganchos ---
    def setup(self):
        """Conecta sinais e ajusta o layout carregado."""

    def refresh_tables(self):
        """Chamado quando os metadados mudam (conexão ou DDL)."""

    def current_sql(self) -> str:
        return ""

    def set_sql(self, sql: str):
        pass

    # --- atalhos ---
    @property
    def tables(self):
        return self.ctx.conn_ctrl.tables

    def status(self, msg, error=False):
        self.ctx.status(msg, error)
