"""Orquestra conexão ao FDB e carga de metadados (banco > arquivo DDL)."""
import logging
import os

from ..models.ddl_parser import Table, parse_ddl_file
from ..models.firebird_connection import FirebirdConnection

log = logging.getLogger(__name__)


class ConnectionController:
    def __init__(self, cfg):
        self.cfg = cfg
        self.conn: FirebirdConnection | None = None
        self.tables: dict[str, Table] = {}
        self.source = "nenhuma"

    def load_ddl_file(self, path: str | None = None) -> int:
        path = path or self.cfg.DDL_FILE
        self.tables = parse_ddl_file(path)
        self.source = f"DDL: {os.path.basename(path)}"
        return len(self.tables)

    def connect(self, fdb_path: str, user: str, password: str, host: str | None = None) -> int:
        if not host and not os.path.isfile(fdb_path):
            raise FileNotFoundError(f"Arquivo FDB não encontrado: {fdb_path}")
        self.disconnect()
        self.conn = FirebirdConnection(fdb_path, user, password, self.cfg.CHARSET, host)
        self.conn.connect()
        try:
            self.tables = self.conn.load_metadata()
            self.source = f"Banco: {os.path.basename(fdb_path)}"
        except Exception as e:
            log.warning("Metadados do banco falharam (%s); mantendo DDL.", e)
            if not self.tables:
                raise
        return len(self.tables)

    def disconnect(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    @property
    def connected(self) -> bool:
        return bool(self.conn and self.conn.connected)

    def run_select(self, sql: str, max_rows: int):
        if not self.connected:
            raise RuntimeError("Conecte-se a um banco para executar SELECT. "
                               "Sem conexão só é possível gerar o script.")
        return self.conn.execute_select(sql, max_rows)
