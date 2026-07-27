"""Fábrica da aplicação Eagle SQL Builder."""
from .config import get_config, setup_logging


def create_app():
    from PyQt6.QtWidgets import QApplication
    import os
    import sys
    from .controllers.connection_controller import ConnectionController
    from .controllers.query_controller import QueryController
    from .views.main_window import MainWindow

    cfg = get_config()
    setup_logging(cfg)
    qapp = QApplication(sys.argv)
    qss = os.path.join(cfg.STATIC_DIR, "style.qss")
    if os.path.isfile(qss):
        with open(qss, encoding="utf-8") as f:
            qapp.setStyleSheet(f.read())
    conn_ctrl = ConnectionController(cfg)
    query_ctrl = QueryController(cfg, conn_ctrl)
    win = MainWindow(cfg, conn_ctrl, query_ctrl)
    return qapp, win
