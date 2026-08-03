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
    name: str = ""
    on_delete: str = ""
    on_update: str = ""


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
_FK_RE = re.compile(
    r"(?:CONSTRAINT\s+(\"[^\"]+\"|\w+)\s+)?FOREIGN\s+KEY\s*\(([^)]+)\)\s*"
    r"REFERENCES\s+(\"[^\"]+\"|\w+)\s*\(([^)]+)\)"
    r"(?:\s+ON\s+DELETE\s+(CASCADE|SET\s+NULL|SET\s+DEFAULT|NO\s+ACTION))?"
    r"(?:\s+ON\s+UPDATE\s+(CASCADE|SET\s+NULL|SET\s+DEFAULT|NO\s+ACTION))?", re.I)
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
                        columns=[_unquote(c) for c in fm.group(2).split(",")],
                        ref_table=_unquote(fm.group(3)),
                        ref_columns=[_unquote(c) for c in fm.group(4).split(",")],
                        name=_unquote(fm.group(1)) if fm.group(1) else "",
                        on_delete=re.sub(r"\s+", " ", (fm.group(5) or "").upper()),
                        on_update=re.sub(r"\s+", " ", (fm.group(6) or "").upper()),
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


_TRIGGER_RE = re.compile(
    r"^\s*CREATE\s+(?:OR\s+ALTER\s+)?TRIGGER\s+(\"[^\"]+\"|\w+)"
    r"(?:\s+FOR\s+(\"[^\"]+\"|\w+))?", re.I | re.M)


def parse_triggers_text(text: str) -> dict[str, str]:
    """{trigger: tabela}. Triggers de banco (sem FOR) ficam com tabela ''."""
    return {_unquote(m.group(1)): (_unquote(m.group(2)) if m.group(2) else "")
            for m in _TRIGGER_RE.finditer(text)}


def parse_triggers_file(path: str) -> dict[str, str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return parse_triggers_text(f.read())
    except OSError as e:
        log.error("Falha ao ler DDL %s: %s", path, e)
        return {}
