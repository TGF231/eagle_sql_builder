"""Parse do DDL (diagrama_tables_eagle.txt) para metadados: tabelas, colunas, tipos, PK e FK."""
import logging
import re
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

NUMERIC_TYPES = {"INTEGER", "SMALLINT", "BIGINT", "FLOAT", "DOUBLE", "NUMERIC", "DECIMAL"}
DATE_TYPES = {"DATE", "TIME", "TIMESTAMP"}


@dataclass
class Column:
    name: str
    type: str
    nullable: bool = True
    default: str | None = None

    @property
    def base_type(self) -> str:
        return self.type.split("(")[0].split()[0].upper()

    @property
    def is_numeric(self) -> bool:
        return self.base_type in NUMERIC_TYPES

    @property
    def is_date(self) -> bool:
        return self.base_type in DATE_TYPES


@dataclass
class ForeignKey:
    columns: list[str]
    ref_table: str
    ref_columns: list[str]


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    pk: list[str] = field(default_factory=list)
    fks: list[ForeignKey] = field(default_factory=list)

    def column(self, name: str) -> Column | None:
        u = name.upper()
        return next((c for c in self.columns if c.name.upper() == u), None)


_CREATE_RE = re.compile(r"CREATE\s+TABLE\s+(\"[^\"]+\"|\w+)\s*\((.*)\)\s*;?\s*$", re.I | re.S)
_PK_RE = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.I)
_FK_RE = re.compile(r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+(\"[^\"]+\"|\w+)\s*\(([^)]+)\)", re.I)
_TYPE_RE = re.compile(
    r"^(\"[^\"]+\"|\w+)\s+"
    r"((?:VARCHAR|CHAR|NUMERIC|DECIMAL)\s*\(\s*\d+\s*(?:,\s*\d+)?\s*\)"
    r"|BLOB\s+SUB_TYPE\s+\w+(?:\s+SEGMENT\s+SIZE\s+\d+)?"
    r"|DOUBLE\s+PRECISION|TIMESTAMP|INTEGER|SMALLINT|BIGINT|FLOAT|DATE|TIME|BLOB)"
    r"(.*)$",
    re.I,
)


def _unquote(ident: str) -> str:
    ident = ident.strip()
    return ident[1:-1] if ident.startswith('"') else ident.upper()


def _split_defs(body: str) -> list[str]:
    """Divide o corpo do CREATE TABLE por vírgulas de nível 0 (fora de parênteses/aspas)."""
    parts, buf, depth, quoted = [], [], 0, False
    for ch in body:
        if ch == '"':
            quoted = not quoted
        elif not quoted:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
                continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _parse_column(defn: str) -> Column | None:
    m = _TYPE_RE.match(defn.strip())
    if not m:
        return None
    name, ctype, rest = _unquote(m.group(1)), re.sub(r"\s+", " ", m.group(2).upper()), m.group(3)
    rest_u = rest.upper()
    default = None
    dm = re.search(r"DEFAULT\s+((?:'[^']*')|[\w.]+)", rest, re.I)
    if dm:
        default = dm.group(1)
    return Column(name=name, type=ctype, nullable="NOT NULL" not in rest_u, default=default)


def parse_ddl_text(text: str) -> dict[str, Table]:
    tables: dict[str, Table] = {}
    for stmt in re.split(r";\s*(?:\r?\n|$)", text):
        stmt = stmt.strip()
        if not stmt.upper().startswith("CREATE TABLE"):
            continue
        m = _CREATE_RE.match(stmt + ";")
        if not m:
            log.warning("CREATE TABLE não reconhecido: %.80s", stmt)
            continue
        tbl = Table(name=_unquote(m.group(1)))
        for d in _split_defs(m.group(2)):
            du = d.upper()
            if "PRIMARY KEY" in du:
                pm = _PK_RE.search(d)
                if pm:
                    tbl.pk = [_unquote(c) for c in pm.group(1).split(",")]
                continue
            if "FOREIGN KEY" in du:
                fm = _FK_RE.search(d)
                if fm:
                    tbl.fks.append(ForeignKey(
                        columns=[_unquote(c) for c in fm.group(1).split(",")],
                        ref_table=_unquote(fm.group(2)),
                        ref_columns=[_unquote(c) for c in fm.group(3).split(",")],
                    ))
                continue
            if du.startswith(("CONSTRAINT", "UNIQUE", "CHECK")):
                continue
            col = _parse_column(d)
            if col:
                tbl.columns.append(col)
        if tbl.columns:
            tables[tbl.name] = tbl
    log.info("DDL: %d tabelas mapeadas", len(tables))
    return tables


def parse_ddl_file(path: str) -> dict[str, Table]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return parse_ddl_text(f.read())
    except OSError as e:
        log.error("Falha ao ler DDL %s: %s", path, e)
        raise
