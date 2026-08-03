"""Conexão direta ao .FDB via biblioteca fdb e leitura de metadados pelas tabelas RDB$."""
import logging

from .ddl_parser import Column, ForeignKey, Table

log = logging.getLogger(__name__)

try:
    import fdb
except ImportError:  # app segue funcional só com o DDL
    fdb = None
    log.warning("Biblioteca 'fdb' ausente; metadados apenas via arquivo DDL.")

_FIELD_TYPES = {
    7: "SMALLINT", 8: "INTEGER", 10: "FLOAT", 12: "DATE", 13: "TIME",
    14: "CHAR", 16: "BIGINT", 27: "DOUBLE PRECISION", 35: "TIMESTAMP",
    37: "VARCHAR", 261: "BLOB",
}

_META_COLS = """
SELECT TRIM(rf.RDB$FIELD_NAME), f.RDB$FIELD_TYPE, f.RDB$FIELD_SUB_TYPE,
       f.RDB$FIELD_LENGTH, f.RDB$FIELD_PRECISION, f.RDB$FIELD_SCALE,
       COALESCE(rf.RDB$NULL_FLAG, 0)
FROM RDB$RELATION_FIELDS rf
JOIN RDB$FIELDS f ON f.RDB$FIELD_NAME = rf.RDB$FIELD_SOURCE
WHERE rf.RDB$RELATION_NAME = ?
ORDER BY rf.RDB$FIELD_POSITION
"""

_META_PK = """
SELECT TRIM(sg.RDB$FIELD_NAME)
FROM RDB$RELATION_CONSTRAINTS rc
JOIN RDB$INDEX_SEGMENTS sg ON sg.RDB$INDEX_NAME = rc.RDB$INDEX_NAME
WHERE rc.RDB$RELATION_NAME = ? AND rc.RDB$CONSTRAINT_TYPE = 'PRIMARY KEY'
ORDER BY sg.RDB$FIELD_POSITION
"""

_META_FK = """
SELECT TRIM(rc.RDB$CONSTRAINT_NAME), TRIM(sg.RDB$FIELD_NAME),
       TRIM(rc2.RDB$RELATION_NAME), TRIM(sg2.RDB$FIELD_NAME)
FROM RDB$RELATION_CONSTRAINTS rc
JOIN RDB$REF_CONSTRAINTS ref ON ref.RDB$CONSTRAINT_NAME = rc.RDB$CONSTRAINT_NAME
JOIN RDB$RELATION_CONSTRAINTS rc2 ON rc2.RDB$CONSTRAINT_NAME = ref.RDB$CONST_NAME_UQ
JOIN RDB$INDEX_SEGMENTS sg ON sg.RDB$INDEX_NAME = rc.RDB$INDEX_NAME
JOIN RDB$INDEX_SEGMENTS sg2 ON sg2.RDB$INDEX_NAME = rc2.RDB$INDEX_NAME
  AND sg2.RDB$FIELD_POSITION = sg.RDB$FIELD_POSITION
WHERE rc.RDB$RELATION_NAME = ? AND rc.RDB$CONSTRAINT_TYPE = 'FOREIGN KEY'
ORDER BY rc.RDB$CONSTRAINT_NAME, sg.RDB$FIELD_POSITION
"""


class FirebirdConnection:
    def __init__(self, fdb_path: str, user: str, password: str, charset: str = "WIN1252",
                 host: str | None = None):
        self.fdb_path = fdb_path
        self.user = user
        self.password = password
        self.charset = charset
        self.host = host  # None => conexão local direta ao arquivo
        self._con = None

    @property
    def dsn(self) -> str:
        return f"{self.host}:{self.fdb_path}" if self.host else self.fdb_path

    def connect(self):
        if fdb is None:
            raise RuntimeError("Biblioteca 'fdb' não instalada (pip install fdb).")
        try:
            self._con = fdb.connect(dsn=self.dsn, user=self.user,
                                    password=self.password, charset=self.charset)
            log.info("Conectado: %s (ODS %s)", self.dsn, self._con.ods)
            return self._con
        except Exception as e:
            log.error("Falha de conexão em %s: %s", self.dsn, e)
            raise

    def close(self):
        if self._con:
            try:
                self._con.close()
            except Exception as e:
                log.warning("Erro ao fechar conexão: %s", e)
            self._con = None

    @property
    def connected(self) -> bool:
        return self._con is not None and not self._con.closed

    def execute_select(self, sql: str, max_rows: int = 5000):
        """Executa SELECT e retorna (headers, rows). Somente leitura."""
        if not self.connected:
            raise RuntimeError("Sem conexão ativa.")
        cur = self._con.cursor()
        try:
            cur.execute(sql)
            headers = [d[0].strip() for d in cur.description]
            rows = []
            while len(rows) < max_rows:
                chunk = cur.fetchmany(min(50_000, max_rows - len(rows)))
                if not chunk:
                    break
                rows.extend(chunk)
            return headers, rows
        finally:
            cur.close()
            self._con.rollback()  # nunca persiste nada pela conexão da UI

    def _type_str(self, ftype, subtype, length, precision, scale) -> str:
        base = _FIELD_TYPES.get(ftype, f"TYPE_{ftype}")
        if ftype in (7, 8, 16) and (subtype or 0) in (1, 2) and scale:
            return f"NUMERIC({precision or 18},{abs(scale)})"
        if base in ("CHAR", "VARCHAR"):
            return f"{base}({length})"
        if base == "BLOB":
            return "BLOB SUB_TYPE TEXT" if subtype == 1 else "BLOB"
        return base

    def load_triggers(self) -> dict[str, str]:
        """{trigger: tabela} de usuário ativos (RDB$SYSTEM_FLAG=0, não inativos)."""
        if not self.connected:
            raise RuntimeError("Sem conexão ativa.")
        cur = self._con.cursor()
        try:
            cur.execute("""SELECT TRIM(RDB$TRIGGER_NAME),
                                  TRIM(COALESCE(RDB$RELATION_NAME, ''))
                           FROM RDB$TRIGGERS
                           WHERE COALESCE(RDB$SYSTEM_FLAG,0)=0
                             AND COALESCE(RDB$TRIGGER_INACTIVE,0)=0
                           ORDER BY 1""")
            return {r[0]: r[1] for r in cur.fetchall()}
        finally:
            cur.close()
            self._con.rollback()

    def load_metadata(self) -> dict[str, Table]:
        """Metadados reais do banco via RDB$ (fonte primária quando conectado)."""
        if not self.connected:
            raise RuntimeError("Sem conexão ativa.")
        cur = self._con.cursor()
        tables: dict[str, Table] = {}
        try:
            cur.execute("""SELECT TRIM(RDB$RELATION_NAME) FROM RDB$RELATIONS
                           WHERE RDB$SYSTEM_FLAG = 0 AND RDB$VIEW_BLR IS NULL
                           ORDER BY 1""")
            names = [r[0] for r in cur.fetchall()]
            for name in names:
                t = Table(name=name)
                cur.execute(_META_COLS, (name,))
                for cn, ft, st, ln, pr, sc, nn in cur.fetchall():
                    t.columns.append(Column(name=cn, type=self._type_str(ft, st, ln, pr, sc),
                                            nullable=(nn == 0)))
                cur.execute(_META_PK, (name,))
                t.pk = [r[0] for r in cur.fetchall()]
                cur.execute(_META_FK, (name,))
                fk_map: dict[str, ForeignKey] = {}
                for cname, col, rtable, rcol in cur.fetchall():
                    fk = fk_map.setdefault(cname, ForeignKey([], rtable, []))
                    fk.columns.append(col)
                    fk.ref_columns.append(rcol)
                t.fks = list(fk_map.values())
                tables[name] = t
            log.info("Metadados do banco: %d tabelas", len(tables))
            return tables
        finally:
            cur.close()
            self._con.rollback()
