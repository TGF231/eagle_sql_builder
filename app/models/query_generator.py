"""Geração de SQL compatível com Firebird 2.5 (FIRST/SKIP, sem BOOLEAN, sem LIMIT)."""
import logging
from dataclasses import dataclass, field

from .ddl_parser import Table

log = logging.getLogger(__name__)

OPERATORS = ["=", "<>", ">", "<", ">=", "<=", "LIKE", "STARTING WITH", "CONTAINING",
             "IN", "BETWEEN", "IS NULL", "IS NOT NULL"]
NO_VALUE_OPS = {"IS NULL", "IS NOT NULL"}
# Operadores de subconsulta (FK): rótulo na UI -> palavra-chave SQL.
# O valor da condição contém o SELECT interno já montado.
SUB_OPS = {"IN (SUBSELECT)": "IN", "NOT IN (SUBSELECT)": "NOT IN",
           "EXISTS (SUBSELECT)": "EXISTS", "NOT EXISTS (SUBSELECT)": "NOT EXISTS"}


@dataclass
class Condition:
    column: str
    operator: str
    value: str = ""
    value2: str = ""      # BETWEEN
    connector: str = "AND"  # conector com a condição anterior


@dataclass
class OrderItem:
    column: str
    direction: str = "ASC"  # ASC | DESC


@dataclass
class SelectSpec:
    table: str
    columns: list[str] = field(default_factory=list)  # vazio => *
    where: list[Condition] = field(default_factory=list)
    order_by: list[OrderItem] = field(default_factory=list)
    first: int | None = None   # LIMIT => FIRST no FB 2.5
    skip: int | None = None


@dataclass
class InsertSpec:
    table: str
    values: dict[str, str] = field(default_factory=dict)  # coluna -> valor bruto digitado


@dataclass
class UpdateSpec:
    table: str
    set_values: dict[str, str] = field(default_factory=dict)
    where: list[Condition] = field(default_factory=list)


@dataclass
class DeleteSpec:
    table: str
    where: list[Condition] = field(default_factory=list)


class QueryGenerator:
    def __init__(self, tables: dict[str, Table]):
        self.tables = tables

    # ---------- helpers ----------
    def _literal(self, table: str, column: str, raw: str) -> str:
        """Formata valor conforme o tipo da coluna. Aceita NULL e funções nativas sem aspas."""
        raw = raw.strip()
        up = raw.upper()
        if up == "NULL" or not raw:
            return "NULL"
        if up in ("CURRENT_DATE", "CURRENT_TIME", "CURRENT_TIMESTAMP", "CURRENT_USER"):
            return up
        if up.startswith("GEN_ID("):
            return raw
        t = self.tables.get(table)
        col = t.column(column) if t else None
        if col and col.is_numeric:
            return raw.replace(",", ".")
        return "'" + raw.replace("'", "''") + "'"

    def _where_clause(self, table: str, conds: list[Condition]) -> str:
        parts = []
        for i, c in enumerate(conds):
            if not c.column:
                continue
            op = c.operator.upper()
            if op in SUB_OPS:
                if not c.value.strip():
                    continue
                word = SUB_OPS[op]
                sub = c.value.strip().rstrip(";")
                expr = (f"{c.column} {word} ({sub})" if word in ("IN", "NOT IN")
                        else f"{word} ({sub})")
            elif op in NO_VALUE_OPS:
                expr = f"{c.column} {op}"
            elif op == "BETWEEN":
                expr = (f"{c.column} BETWEEN {self._literal(table, c.column, c.value)}"
                        f" AND {self._literal(table, c.column, c.value2)}")
            elif op == "IN":
                items = [self._literal(table, c.column, v) for v in c.value.split(",") if v.strip()]
                if not items:
                    continue
                expr = f"{c.column} IN ({', '.join(items)})"
            elif op in ("LIKE", "STARTING WITH", "CONTAINING"):
                expr = f"{c.column} {op} '" + c.value.replace("'", "''") + "'"
            else:
                expr = f"{c.column} {op} {self._literal(table, c.column, c.value)}"
            parts.append(expr if not parts else f"{c.connector} {expr}")
        return " ".join(parts)

    def where_sql(self, table: str, conds: list[Condition]) -> str:
        """API pública do construtor de WHERE (usada pelo diálogo de subselect)."""
        return self._where_clause(table, conds)

    # ---------- geradores ----------
    def select_sql(self, s: SelectSpec) -> str:
        limits = ""
        if s.first is not None:
            limits += f"FIRST {int(s.first)} "
        if s.skip:
            limits += f"SKIP {int(s.skip)} "
        cols = ", ".join(s.columns) if s.columns else "*"
        sql = f"SELECT {limits}{cols}\nFROM {s.table}"
        w = self._where_clause(s.table, s.where)
        if w:
            sql += f"\nWHERE {w}"
        if s.order_by:
            sql += "\nORDER BY " + ", ".join(f"{o.column} {o.direction}" for o in s.order_by)
        return sql

    def insert_sql(self, s: InsertSpec) -> str:
        pairs = {c: v for c, v in s.values.items() if v.strip() or v.strip().upper() == "NULL"}
        if not pairs:
            raise ValueError("INSERT sem valores informados.")
        cols = ", ".join(pairs)
        vals = ", ".join(self._literal(s.table, c, v) for c, v in pairs.items())
        return f"INSERT INTO {s.table} ({cols})\nVALUES ({vals})"

    def update_sql(self, s: UpdateSpec, rows: int | None = None) -> str:
        pairs = {c: v for c, v in s.set_values.items() if v.strip()}
        if not pairs:
            raise ValueError("UPDATE sem cláusula SET.")
        sets = ", ".join(f"{c} = {self._literal(s.table, c, v)}" for c, v in pairs.items())
        sql = f"UPDATE {s.table}\nSET {sets}"
        w = self._where_clause(s.table, s.where)
        if w:
            sql += f"\nWHERE {w}"
        if rows:
            sql += f"\nROWS {int(rows)}"
        return sql

    def delete_sql(self, s: DeleteSpec, rows: int | None = None) -> str:
        sql = f"DELETE FROM {s.table}"
        w = self._where_clause(s.table, s.where)
        if w:
            sql += f"\nWHERE {w}"
        if rows:
            sql += f"\nROWS {int(rows)}"
        return sql

    def commit_loop_script(self, base_sql: str, batch_rows: int, iterations: int) -> str:
        """Loop de commit para ISQL: repete DML com ROWS <n> + COMMIT.

        Firebird 2.5 não permite COMMIT dentro de EXECUTE BLOCK; a estratégia
        segura em isql é repetir o comando com ROWS limitando o lote.
        """
        stmt = base_sql.rstrip().rstrip(";")
        if "\nROWS " not in stmt:
            stmt += f"\nROWS {int(batch_rows)}"
        block = f"{stmt};\nCOMMIT;\n"
        header = (f"-- Loop de commit: {iterations} iteracoes x {batch_rows} rows/lote\n"
                  f"-- Iteracoes sem linhas afetadas sao inofensivas (no-op).\n")
        return header + block * max(1, int(iterations))
