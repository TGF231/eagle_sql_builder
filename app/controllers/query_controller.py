"""Gera SQL a partir dos specs visuais e monta o pacote final."""
import logging

from ..models.query_generator import (DeleteSpec, InsertSpec, QueryGenerator,
                                      SelectSpec, UpdateSpec)
from ..models.script_packager import PackageOptions, ScriptPackager, export_rows

log = logging.getLogger(__name__)


class QueryController:
    def __init__(self, cfg, conn_ctrl):
        self.cfg = cfg
        self.conn_ctrl = conn_ctrl
        self.packager = ScriptPackager(cfg.OUTPUT_DIR)

    @property
    def gen(self) -> QueryGenerator:
        return QueryGenerator(self.conn_ctrl.tables)

    def build_sql(self, kind: str, spec) -> str:
        g = self.gen
        if kind == "SELECT":
            return g.select_sql(spec)
        if kind == "INSERT":
            return g.insert_sql(spec)
        if kind == "UPDATE":
            return g.update_sql(spec)
        if kind == "DELETE":
            return g.delete_sql(spec)
        raise ValueError(f"Tipo de query inválido: {kind}")

    def apply_commit_loop(self, kind: str, sql: str, batch: int, iterations: int) -> str:
        if kind not in ("UPDATE", "DELETE"):
            raise ValueError("Loop de commit aplica-se a UPDATE/DELETE (usa ROWS + COMMIT).")
        return self.gen.commit_loop_script(sql, batch, iterations)

    def execute_select(self, sql: str):
        return self.conn_ctrl.run_select(sql, self.cfg.MAX_GRID_ROWS)

    def execute_select_page(self, sql: str, page: int, page_size: int):
        """Pagina qualquer SELECT embrulhando-o em derived table com FIRST/SKIP (FB 2.5).

        Busca page_size+1 linhas para detectar existência de próxima página.
        """
        base = sql.rstrip().rstrip(";")
        wrapped = (f"SELECT FIRST {page_size + 1} SKIP {(page - 1) * page_size} x.*\n"
                   f"FROM (\n{base}\n) x")
        headers, rows = self.conn_ctrl.run_select(wrapped, page_size + 1)
        has_next = len(rows) > page_size
        return headers, rows[:page_size], has_next

    def export_result(self, headers, rows, path: str):
        export_rows(headers, rows, path)

    def package(self, sql: str, kind: str, fdb_path: str, user: str, password: str,
                do_backup: bool, zip_password: str | None, make_sh: bool,
                select_output: str | None = None, extra_files=None) -> str:
        is_dml = kind in ("INSERT", "UPDATE", "DELETE")
        opts = PackageOptions(
            fdb_path=fdb_path or "CAMINHO\\DO\\BANCO.FDB",
            user=user or self.cfg.DEFAULT_USER,
            password=password or self.cfg.DEFAULT_PASSWORD,
            fb_bin=self.cfg.FB_BIN,
            charset=self.cfg.CHARSET,
            do_backup=do_backup,
            zip_password=zip_password or None,
            make_sh=make_sh,
        )
        return self.packager.build_package(sql, is_dml, opts, select_output, extra_files)
