"""Geração de SQL compatível com Firebird 2.5 (FIRST/SKIP, sem BOOLEAN, sem LIMIT)."""
import logging
import re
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
        self._cascade_cache: list[dict] = []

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
        if raw.startswith("("):          # subconsulta/expressão entre parênteses: bruta
            return raw
        if up.startswith("SELECT "):     # subselect sem parênteses: envolve
            return f"({raw})"
        if re.match(r"[A-Za-z_][\w$]*\s*\(", raw):  # função/UDF/procedure: bruta
            return raw
        t = self.tables.get(table)
        col = t.column(column) if t else None
        if col and col.is_numeric:
            return raw.replace(",", ".")
        return "'" + raw.replace("'", "''") + "'"

    def _where_clause(self, table: str, conds: list[Condition]) -> str:
        parts = []
        for c in conds:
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

    def batch_dml(self, base_sql: str, batch_rows: int) -> str:
        """Garante ROWS <lote> no DML (uma única instância; o loop fica no .bat/.sh)."""
        stmt = base_sql.rstrip().rstrip(";")
        if "\nROWS " not in stmt.upper() and " ROWS " not in stmt.upper():
            stmt += f"\nROWS {int(batch_rows)}"
        return stmt

    _PROBE_DEL = re.compile(
        r"^\s*DELETE\s+FROM\s+(\S+)(?:\s+WHERE\s+(.*?))?(?:\s+ROWS\s+\d+)?\s*;?\s*$",
        re.I | re.S)
    _PROBE_UPD = re.compile(
        r"^\s*UPDATE\s+(\S+)\s+SET\s+.*?\s+WHERE\s+(.*?)(?:\s+ROWS\s+\d+)?\s*;?\s*$",
        re.I | re.S)

    def probe_sql(self, dml_sql: str) -> str | None:
        """SELECT FIRST 1 1 com o mesmo WHERE do DML: sonda de parada do loop no .bat.

        Retorna None quando não é derivável (SQL muito editado ou UPDATE sem WHERE,
        cujo predicado não converge) — nesses casos o loop roda o nº fixo de iterações.
        """
        m = self._PROBE_DEL.match(dml_sql)
        if m:
            table, where = m.group(1), (m.group(2) or "").strip()
            sql = f"SELECT FIRST 1 1 FROM {table}"
            return sql + (f" WHERE {where}" if where else "")
        m = self._PROBE_UPD.match(dml_sql)
        if m:
            return f"SELECT FIRST 1 1 FROM {m.group(1)} WHERE {m.group(2).strip()}"
        p = self._parse_subselect_dml(dml_sql)
        if p:
            target, _sets, col, rcol, rt, rw = p
            w = f"{rw} AND " if rw else ""
            return (f"SELECT FIRST 1 1 FROM {rt} WHERE {w}EXISTS "
                    f"(SELECT 1 FROM {target} WHERE {target}.{col} = {rt}.{rcol})")
        return None

    _EB_IN = re.compile(
        r"^\s*(?:DELETE\s+FROM\s+(\w+)|UPDATE\s+(\w+)\s+SET\s+(.*?))\s+"
        r"WHERE\s+(\w+)\s+IN\s*\(\s*SELECT\s+(\w+)\s+FROM\s+(\w+)"
        r"(?:\s+WHERE\s+(.*?))?\s*\)(?:\s+ROWS\s+\d+)?\s*;?\s*$", re.I | re.S)
    _EB_EX = re.compile(
        r"^\s*(?:DELETE\s+FROM\s+(\w+)|UPDATE\s+(\w+)\s+SET\s+(.*?))\s+"
        r"WHERE\s+EXISTS\s*\(\s*SELECT\s+1\s+FROM\s+(\w+)\s+WHERE\s+"
        r"(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)(?:\s+AND\s+\((.*?)\))?\s*\)"
        r"(?:\s+ROWS\s+\d+)?\s*;?\s*$", re.I | re.S)

    def _decl_type(self, table: str, column: str) -> str | None:
        t = self.tables.get(table.upper())
        c = t.column(column) if t else None
        if not c or c.base_type == "BLOB":
            return None
        return c.type

    _BLOCK_RE = re.compile(
        r"FOR\s+SELECT\s+(\w+)\s+FROM\s+(\w+)(?:\s+WHERE\s+(.*?))?\s+"
        r"INTO\s*:V_KEY\s+DO\s+BEGIN\s+"
        r"(?:DELETE\s+FROM\s+(\w+)|UPDATE\s+(\w+)\s+SET\s+(.*?))\s+"
        r"WHERE\s+(\w+)\s*=\s*:V_KEY\s*;", re.I | re.S)

    def _parse_subselect_dml(self, dml_sql: str):
        """Extrai (alvo, sets|None, col, rcol, rt, rw) das formas IN/EXISTS — ou de um
        EXECUTE BLOCK gerado por esta app (parse reverso: torna a conversao idempotente,
        mesmo com o editor ja contendo o bloco de uma geracao anterior)."""
        s = dml_sql.strip()
        if "EXECUTE BLOCK" in s.upper():
            m = self._BLOCK_RE.search(s)
            if not m:
                return None
            rcol, rt, rw, d_tbl, u_tbl, sets, col = m.groups()
            rw = (rw or "").strip()
            # remove particao de um script de worker colado no editor
            rw = re.sub(r"\s*AND\s+MOD\(\w+,\s*\d+\)\s*=\s*\d+\s*$", "", rw, flags=re.I)
            rw = re.sub(r"^\s*MOD\(\w+,\s*\d+\)\s*=\s*\d+\s*$", "", rw, flags=re.I)
            return (d_tbl or u_tbl), sets, col, rcol, rt, rw.strip()
        m = self._EB_IN.match(s)
        if m:
            d_tbl, u_tbl, sets, col, rcol, rt, rw = m.groups()
            return (d_tbl or u_tbl), sets, col, rcol, rt, (rw or "").strip()
        m = self._EB_EX.match(s)
        if not m:
            return None
        d_tbl, u_tbl, sets, rt, rt2, rcol, o_tbl, col, rw = m.groups()
        if rt.upper() != rt2.upper() or (d_tbl or u_tbl).upper() != o_tbl.upper():
            return None
        return (d_tbl or u_tbl), sets, col, rcol, rt, (rw or "").strip()

    def _build_block(self, target, sets, col, rcol, rt, rw, batch,
                     part_expr: str = "", job: str | None = None) -> str | None:
        vtype = self._decl_type(rt, rcol)
        if not vtype:
            return None
        action = (f"UPDATE {target} SET {sets.strip()} WHERE {col} = :V_KEY"
                  if sets else f"DELETE FROM {target} WHERE {col} = :V_KEY")
        conds = [c for c in (rw, part_expr) if c]
        part_note = f" [particao: {part_expr}]" if part_expr else ""
        if not job:
            where = f"\n      WHERE {' AND '.join(conds)}" if conds else ""
            return (f"-- Estrategia EXECUTE BLOCK: dirigida por {rt}{part_note};\n"
                    f"-- processa ate {int(batch)} linhas por execucao e para (LEAVE).\n"
                    f"SET TERM ^ ;\n"
                    f"EXECUTE BLOCK AS\n"
                    f"  DECLARE V_KEY {vtype};\n"
                    f"  DECLARE V_CNT INTEGER = 0;\n"
                    f"BEGIN\n"
                    f"  FOR SELECT {rcol} FROM {rt}"
                    + (f"\n      WHERE {' AND '.join(conds)}" if conds else "")
                    + f"\n      INTO :V_KEY DO\n"
                    f"  BEGIN\n"
                    f"    {action};\n"
                    f"    V_CNT = V_CNT + ROW_COUNT;\n"
                    f"    IF (V_CNT >= {int(batch)}) THEN LEAVE;\n"
                    f"  END\n"
                    f"END^\n"
                    f"SET TERM ; ^\n"
                    f"COMMIT;")
        conds.append(f"{rcol} > :V_LAST")
        where = "\n      WHERE " + " AND ".join(conds)
        return (f"-- EXECUTE BLOCK com CHECKPOINT '{job}'{part_note}: itera {rt} em ordem\n"
                f"-- de {rcol} e retoma da ultima chave gravada em EAGLE_PURGE_CTL —\n"
                f"-- cada lote so visita chaves novas (custo linear, sem re-varredura).\n"
                f"SET TERM ^ ;\n"
                f"EXECUTE BLOCK AS\n"
                f"  DECLARE V_KEY {vtype};\n"
                f"  DECLARE V_LAST BIGINT;\n"
                f"  DECLARE V_CNT INTEGER = 0;\n"
                f"BEGIN\n"
                f"  SELECT LAST_KEY FROM EAGLE_PURGE_CTL WHERE JOB = '{job}'\n"
                f"    INTO :V_LAST;\n"
                f"  IF (V_LAST IS NULL) THEN V_LAST = -9223372036854775807;\n"
                f"  FOR SELECT {rcol} FROM {rt}{where}\n"
                f"      ORDER BY {rcol}\n"
                f"      INTO :V_KEY DO\n"
                f"  BEGIN\n"
                f"    {action};\n"
                f"    V_CNT = V_CNT + ROW_COUNT;\n"
                f"    IF (V_CNT >= {int(batch)}) THEN LEAVE;\n"
                f"  END\n"
                f"  IF (V_KEY IS NOT NULL) THEN\n"
                f"    UPDATE OR INSERT INTO EAGLE_PURGE_CTL (JOB, LAST_KEY)\n"
                f"    VALUES ('{job}', :V_KEY) MATCHING (JOB);\n"
                f"END^\n"
                f"SET TERM ; ^\n"
                f"COMMIT;")

    def dml_to_execute_block(self, dml_sql: str, batch: int,
                             job: str | None = None) -> str | None:
        """Converte DELETE/UPDATE com subselect simples em EXECUTE BLOCK dirigido
        pela tabela do subselect. COMMIT fora do bloco (PSQL nao permite); o loop
        do .bat repete ate a sonda esvaziar. None => fallback ROWS."""
        p = self._parse_subselect_dml(dml_sql)
        if not p:
            return None
        target, sets, col, rcol, rt, rw = p
        return self._build_block(target, sets, col, rcol, rt, rw, batch, job=job)

    def parallel_worker_scripts(self, dml_sql: str, batch: int, workers: int,
                                job_prefix: str | None = None
                                ) -> list[tuple[str, str]] | None:
        """N pares (bloco, sonda) com particao disjunta MOD({chave}, N) = k.

        Cada worker roda em conexao isql propria (no Classic/SuperClassic, nucleo
        proprio). Exige chave inteira (SMALLINT/INTEGER/BIGINT) para o MOD.
        """
        p = self._parse_subselect_dml(dml_sql)
        if not p or workers < 2:
            return None
        target, sets, col, rcol, rt, rw = p
        t = self.tables.get(rt.upper())
        c = t.column(rcol) if t else None
        if not c or c.base_type not in ("SMALLINT", "INTEGER", "BIGINT"):
            return None
        out = []
        for k in range(workers):
            part = f"MOD({rcol}, {workers}) = {k}"
            job = f"{job_prefix}{k + 1}" if job_prefix else None
            blk = self._build_block(target, sets, col, rcol, rt, rw, batch, part, job)
            if not blk:
                return None
            conds = " AND ".join(x for x in (rw, part) if x)
            probe = (f"SELECT FIRST 1 1 FROM {rt} WHERE {conds} AND EXISTS "
                     f"(SELECT 1 FROM {target} WHERE {target}.{col} = {rt}.{rcol})")
            out.append((blk, probe))
        return out

    def parallel_worker_scripts_ranges(self, dml_sql: str, batch: int, bounds: list,
                                       job_prefix: str | None = None
                                       ) -> list[tuple[str, str]] | None:
        """Workers por FAIXAS contiguas de chave (limites pre-calculados por quantis).

        bounds: N-1 valores de corte crescentes; gera N faixas:
        [< b1], [>= b1 e < b2], ..., [>= bN-1]. Contiguidade = localidade de
        paginas (melhor I/O sequencial); quantis = cargas equilibradas.
        """
        p = self._parse_subselect_dml(dml_sql)
        if not p or not bounds:
            return None
        target, sets, col, rcol, rt, rw = p
        cuts = list(bounds)
        parts = []
        for i in range(len(cuts) + 1):
            conds = []
            if i > 0:
                conds.append(f"{rcol} >= {cuts[i-1]}")
            if i < len(cuts):
                conds.append(f"{rcol} < {cuts[i]}")
            parts.append(" AND ".join(conds) if conds else "1 = 1")
        out = []
        for i, part in enumerate(parts):
            job = f"{job_prefix}{i + 1}" if job_prefix else None
            blk = self._build_block(target, sets, col, rcol, rt, rw, batch, part, job)
            if not blk:
                return None
            conds = " AND ".join(x for x in (rw, part) if x)
            probe = (f"SELECT FIRST 1 1 FROM {rt} WHERE {conds} AND EXISTS "
                     f"(SELECT 1 FROM {target} WHERE {target}.{col} = {rt}.{rcol})")
            out.append((blk, probe))
        return out

    def range_bounds_sqls(self, dml_sql: str, workers: int):
        """(sql_count, [sql_corte_1..N-1], rt, rcol) para calcular os quantis.

        Cada corte k: SELECT FIRST 1 SKIP (k*total/N) rcol ... ORDER BY rcol —
        os SKIPs sao resolvidos na geracao do pacote, uma unica vez.
        """
        p = self._parse_subselect_dml(dml_sql)
        if not p or workers < 2:
            return None
        _target, _sets, _col, rcol, rt, rw = p
        w = f" WHERE {rw}" if rw else ""
        count = f"SELECT COUNT(*) FROM {rt}{w}"
        cut_tpl = (f"SELECT FIRST 1 SKIP {{skip}} {rcol} FROM {rt}{w} "
                   f"ORDER BY {rcol}")
        return count, cut_tpl, rt, rcol

    def literal_dml_script(self, dml_sql: str, keys: list, batch: int,
                           chunk: int = 1000) -> str | None:
        """Materializa o select condutor em DML literais: WHERE col IN (k1..kN)
        em blocos de <chunk> chaves (limite do IN no FB 2.5: 1500), com COMMIT a
        cada ~<batch> chaves. Sem subconsulta em tempo de execucao.

        Apos cada COMMIT emite um marcador numerado com CURRENT_TIMESTAMP (via
        SELECT em RDB$DATABASE) — o COMMIT do isql e silencioso, entao e o
        proprio script que narra o progresso no execucao.log. SET COUNT ON
        registra 'Rows affected' de cada comando."""
        p = self._parse_subselect_dml(dml_sql)
        if not p or not keys:
            return None
        target, sets, col, rcol, rt, _rw = p
        c = (self.tables.get(rt.upper()).column(rcol)
             if self.tables.get(rt.upper()) else None)
        numeric = bool(c and c.is_numeric)
        chunk = max(1, min(int(chunk), 1500))
        head = (f"UPDATE {target} SET {sets.strip()}" if sets
                else f"DELETE FROM {target}")
        # total de pontos de commit para numerar o progresso
        n_commits, acc = 0, 0
        for i in range(0, len(keys), chunk):
            acc += len(keys[i:i + chunk])
            if acc >= batch:
                n_commits, acc = n_commits + 1, 0
        if acc:
            n_commits += 1
        lines = [f"-- Snapshot de {len(keys)} chave(s) de {rt} em "
                 f"{(len(keys) + chunk - 1) // chunk} comando(s) literais; "
                 f"{n_commits} COMMIT(s).",
                 "SET HEADING OFF;",
                 "SET COUNT ON;"]
        done, since_commit, cnum = 0, 0, 0

        def marker():
            return (f"SELECT 'PROGRESSO: COMMIT {cnum}/{n_commits} - "
                    f"{done} de {len(keys)} chaves - ' || CURRENT_TIMESTAMP "
                    f"FROM RDB$DATABASE;")
        for i in range(0, len(keys), chunk):
            part = keys[i:i + chunk]
            vals = ", ".join(str(k) if numeric
                             else "'" + str(k).replace("'", "''") + "'"
                             for k in part)
            lines.append(f"{head} WHERE {col} IN ({vals});")
            done += len(part)
            since_commit += len(part)
            if since_commit >= batch:
                cnum += 1
                lines += ["COMMIT;", marker()]
                since_commit = 0
        if since_commit:
            cnum += 1
            lines += ["COMMIT;", marker()]
        return "\n".join(lines)

    def driving_select(self, dml_sql: str) -> str | None:
        """SELECT condutor (chaves do subselect) para o modo snapshot."""
        p = self._parse_subselect_dml(dml_sql)
        if not p:
            return None
        _t, _s, _c, rcol, rt, rw = p
        return f"SELECT {rcol} FROM {rt}" + (f" WHERE {rw}" if rw else "")

    _TARGET_RE = re.compile(r"^\s*(?:DELETE\s+FROM|UPDATE)\s+(\"[^\"]+\"|\w+)", re.I)

    def target_tables(self, dml_sql: str) -> list[str]:
        """Tabelas onde o DML dispara triggers (alvo do DELETE/UPDATE/INSERT).

        Cobre DML puro, EXECUTE BLOCK gerado e snapshot literal. A tabela do
        subselect é apenas lida — triggers dela não disparam."""
        p = self._parse_subselect_dml(dml_sql)
        if p:
            return [p[0].upper()]
        found = []
        for stmt in re.split(r";", dml_sql):
            m = self._TARGET_RE.match(stmt.strip())
            if m:
                t = m.group(1).strip('"').upper()
                if t not in found:
                    found.append(t)
            im = re.match(r"^\s*INSERT\s+INTO\s+(\"[^\"]+\"|\w+)", stmt.strip(), re.I)
            if im:
                t = im.group(1).strip('"').upper()
                if t not in found:
                    found.append(t)
        return found


    # ---------- reconstrução (purge & restore) ----------
    def child_fks(self, target: str) -> list[tuple[str, object]]:
        """[(tabela_filha, fk)] das FKs que apontam PARA target."""
        tu = target.upper()
        return [(n, fk) for n, tb in self.tables.items()
                for fk in tb.fks if fk.ref_table.upper() == tu]

    def rebuild_analysis(self, target: str) -> dict:
        """Riscos da estratégia limpar-tudo/reinserir para a tabela alvo."""
        t = self.tables.get(target.upper())
        kids = self.child_fks(target)
        cascade = [(n, fk) for n, fk in kids if fk.on_delete == "CASCADE"]
        block = [(n, fk) for n, fk in kids if fk.on_delete != "CASCADE"]
        return {
            "table": target.upper(),
            "pk": (t.pk if t else []),
            "columns": [c.name for c in t.columns] if t else [],
            "children": kids, "cascade": cascade, "blocking": block,
            "unnamed_fk": [n for n, fk in kids if not fk.name],
        }

    def rebuild_plan(self, target: str, keep_where: str,
                     protect_blocking: bool = True) -> tuple[list[dict], dict]:
        """Fases do plano: holding -> gate -> drop FK -> purge -> restore -> gate
        -> órfãos -> recria FK -> gate final. Cada fase é um .sql; os 'gate'
        imprimem GATE_OK e o orquestrador aborta se faltar."""
        an = self.rebuild_analysis(target)
        t = self.tables.get(target.upper())
        if not t or not t.columns or not t.pk:
            return [], an
        tgt = an["table"]
        cols = [c.name for c in t.columns]
        keep_tbl = (tgt[:26] + "_KEEP")
        collist = ", ".join(cols)
        # linhas protegidas: referenciadas por filhas sem CASCADE (o DELETE falharia)
        keep = f"({keep_where})" if keep_where else "1 = 1"
        if protect_blocking:
            for n, fk in an["blocking"]:
                keep += (f"\n   OR EXISTS (SELECT 1 FROM {n} WHERE {n}.{fk.columns[0]}"
                         f" = {tgt}.{fk.ref_columns[0]})")
        ddl = ",\n  ".join(f"{c.name} {c.type}" for c in t.columns)
        gate = lambda cond: (f"SET HEADING OFF;\nSELECT CASE WHEN {cond} THEN 'GATE_OK'"
                             f" ELSE 'GATE_FAIL' END FROM RDB$DATABASE;")
        ph = [
            {"name": "01_holding", "gate": False, "tolerant": True,
             "sql": f"-- Tabela de retencao (erro 'ja existe' e tolerado)\n"
                    f"CREATE TABLE {keep_tbl} (\n  {ddl}\n);\nCOMMIT;"},
            {"name": "02_fill", "gate": False, "tolerant": False,
             "sql": f"DELETE FROM {keep_tbl};\nCOMMIT;\n"
                    f"INSERT INTO {keep_tbl} ({collist})\n"
                    f"  SELECT {collist} FROM {tgt}\n  WHERE {keep};\nCOMMIT;"},
            {"name": "03_gate_retencao", "gate": True, "tolerant": False,
             "sql": gate(f"(SELECT COUNT(*) FROM {keep_tbl}) = "
                         f"(SELECT COUNT(*) FROM {tgt} WHERE {keep})")},
        ]
        if an["children"]:
            drops = "\n".join(f"ALTER TABLE {n} DROP CONSTRAINT {fk.name};"
                               for n, fk in an["children"] if fk.name)
            ph.append({"name": "04_fk_drop", "gate": False, "tolerant": False,
                       "sql": f"-- Sem isso: CASCADE apaga filhas e NO ACTION bloqueia\n"
                              f"{drops}\nCOMMIT;"})
        ph += [
            {"name": "05_purge", "gate": False, "tolerant": False,
             "sql": "\n".join(self._self_ref_deletes(tgt, "1 = 1")) + "\nCOMMIT;"},
            {"name": "06_restore", "gate": False, "tolerant": False,
             "sql": f"INSERT INTO {tgt} ({collist})\n"
                    f"  SELECT {collist} FROM {keep_tbl};\nCOMMIT;"},
            {"name": "07_gate_restore", "gate": True, "tolerant": False,
             "sql": gate(f"(SELECT COUNT(*) FROM {tgt}) = "
                         f"(SELECT COUNT(*) FROM {keep_tbl})")},
        ]
        if an["cascade"]:
            orf = "\n".join(
                f"DELETE FROM {n} WHERE {fk.columns[0]} IS NOT NULL AND NOT EXISTS "
                f"(SELECT 1 FROM {tgt} WHERE {tgt}.{fk.ref_columns[0]} = {n}.{fk.columns[0]});"
                for n, fk in an["cascade"])
            ph.append({"name": "08_orfaos", "gate": False, "tolerant": False,
                       "sql": f"-- Replica o ON DELETE CASCADE das filhas\n{orf}\nCOMMIT;"})
        if an["children"]:
            adds = []
            for n, fk in an["children"]:
                if not fk.name:
                    continue
                s = (f"ALTER TABLE {n} ADD CONSTRAINT {fk.name} FOREIGN KEY "
                     f"({', '.join(fk.columns)}) REFERENCES {tgt} "
                     f"({', '.join(fk.ref_columns)})")
                if fk.on_delete and fk.on_delete != "NO ACTION":
                    s += f" ON DELETE {fk.on_delete}"
                if fk.on_update and fk.on_update != "NO ACTION":
                    s += f" ON UPDATE {fk.on_update}"
                adds.append(s + ";")
            names = ", ".join(f"'{fk.name}'" for _n, fk in an["children"] if fk.name)
            ph.append({"name": "09_fk_add", "gate": False, "tolerant": False,
                       "sql": "-- Recriar FKs (revalida as filhas; falha se houver orfao)\n"
                              + "\n".join(adds) + "\nCOMMIT;"})
            ph.append({"name": "10_gate_fk", "gate": True, "tolerant": False,
                       "sql": gate(f"(SELECT COUNT(*) FROM RDB$RELATION_CONSTRAINTS "
                                   f"WHERE RDB$CONSTRAINT_NAME IN ({names})) = "
                                   f"{len([1 for _n, fk in an['children'] if fk.name])}")})
        an["keep_table"] = keep_tbl
        an["keep_where"] = keep
        return ph, an

    def negate_where(self, dml_sql: str) -> str | None:
        """Condição de RETENÇÃO = negação do WHERE do DELETE (formas suportadas)."""
        p = self._parse_subselect_dml(dml_sql)
        if p:
            target, _s, col, rcol, rt, rw = p
            w = f" WHERE {rw}" if rw else ""
            return f"{col} NOT IN (SELECT {rcol} FROM {rt}{w})"
        m = self._PROBE_DEL.match(dml_sql)
        if m and m.group(2):
            return f"NOT ({m.group(2).strip()})"
        return None


    # ---------- motor de cascata (limpezas) ----------
    def cascade_tree(self, root: str, max_depth: int = 3) -> list[dict]:
        """Fecho recursivo de filhas via FK, do nível mais profundo para o mais raso
        (ordem segura de DELETE). Cada nó carrega a CADEIA explícita até a raiz —
        hops (tabela_filha, col_fk, tabela_pai, col_referenciada) — o que evita
        busca por nome e elimina ciclos. FKs SET NULL não entram no DELETE."""
        root = root.upper()
        nodes, seen = [], set()
        frontier = [(root, [])]
        for depth in range(1, max_depth + 1):
            nxt = []
            for parent, chain in frontier:
                for name, tb in self.tables.items():
                    nm = name.upper()
                    if nm == parent:
                        continue
                    for fk in tb.fks:
                        if fk.ref_table.upper() != parent:
                            continue
                        key = (nm, fk.columns[0].upper(), parent)
                        if key in seen:
                            continue
                        # guarda de ciclo: tabela já presente na própria ancestralidade
                        if any(h[0] == nm for h in chain) or nm == root:
                            continue
                        seen.add(key)
                        hop = (nm, fk.columns[0], parent, fk.ref_columns[0])
                        node = {"table": nm, "col": fk.columns[0],
                                "ref_col": fk.ref_columns[0], "parent": parent,
                                "depth": depth, "chain": chain + [hop],
                                "on_delete": fk.on_delete or "NO ACTION",
                                "set_null": (fk.on_delete == "SET NULL")}
                        nodes.append(node)
                        if not node["set_null"]:
                            nxt.append((nm, node["chain"]))
            frontier = nxt
            if not frontier:
                break
        nodes.sort(key=lambda n: -n["depth"])
        return nodes

    def _exists_chain(self, node: dict, root: str, root_filter: str) -> str:
        """EXISTS aninhado da filha até a raiz, montado a partir da cadeia do nó."""
        chain = node["chain"]

        def build(i: int) -> str:
            child, col, parent, ref = chain[i]
            inner = f"SELECT 1 FROM {parent} WHERE {parent}.{ref} = {child}.{col}"
            if i == 0:
                return f"EXISTS ({inner} AND ({root_filter}))"
            return f"EXISTS ({inner} AND {build(i - 1)})"

        return build(len(chain) - 1)

    def self_fks(self, table: str) -> list:
        """Auto-FKs (coluna da própria tabela apontando para a PK dela)."""
        tb = self.tables.get(table.upper())
        return [fk for fk in (tb.fks if tb else []) if fk.ref_table.upper() == table.upper()]

    def _self_ref_deletes(self, table: str, cond: str) -> list[str]:
        """DELETE seguro em tabela com auto-referência (ex.: ARECEBER_ID_MESTRE).

        A FK é ON DELETE SET NULL e a coluna pode ser NOT NULL — a anulação
        estoura o CHECK de nulidade. Hierarquias têm profundidade arbitrária
        (renegociações: 5 -> 2 -> 1), então apagar "dependentes primeiro" em uma
        passada não basta. Estratégia de passe único:

          1) auto-aponta as linhas do filtro (MESTRE = PK): dissolve os vínculos
             INTERNOS ao conjunto que será apagado, sem violar a FK nem o NOT NULL;
          2) apaga com guarda: sobram apenas referências de linhas FORA do filtro,
             e essas linhas-pai são preservadas (carnê com parcela em aberto).
        """
        t = table.upper()
        sfs = self.self_fks(t)
        if not sfs:
            return [f"DELETE FROM {t} WHERE {cond};"]
        pk = self.tables[t].pk[0]
        out = []
        for fk in sfs:
            col = fk.columns[0]
            out.append(
                f"-- {t}.{col}: dissolve a hierarquia interna antes de apagar\n"
                f"UPDATE {t} SET {col} = {pk}\n"
                f" WHERE ({cond}) AND {col} IS NOT NULL AND {col} <> {pk};")
        guard = " AND ".join(
            f"NOT EXISTS (SELECT 1 FROM {t} F WHERE F.{fk.columns[0]} = {t}.{pk}"
            f" AND F.{pk} <> {t}.{pk})" for fk in sfs)
        out.append(
            f"-- apaga o que nao e referenciado por linhas fora do filtro\n"
            f"DELETE FROM {t} WHERE ({cond}) AND {guard};")
        return out

    def cascade_deletes(self, root: str, root_filter: str, max_depth: int = 3,
                        skip: set | None = None) -> tuple[list[str], list[dict]]:
        """DELETEs em cascata na ordem correta (filhas antes do pai)."""
        root = root.upper()
        skip = {s.upper() for s in (skip or set())}
        nodes = self.cascade_tree(root, max_depth)
        out = []
        for n in nodes:
            if n["set_null"] or n["table"] in skip:
                continue
            out += self._self_ref_deletes(n["table"],
                                          self._exists_chain(n, root, root_filter))
        out += self._self_ref_deletes(root, root_filter)
        return out, nodes

    def backup_selects(self, root: str, root_filter: str, nodes: list[dict],
                       skip: set | None = None) -> list[str]:
        """SELECTs espelhando EXATAMENTE os DELETEs (inclui a divisão por
        auto-referência), para conferência/reversão."""
        out = []
        skip = {s.upper() for s in (skip or set())}
        for n in nodes:
            if n["set_null"] or n["table"] in skip:
                continue
            for d in self._self_ref_deletes(n["table"],
                                            self._exists_chain(n, root.upper(), root_filter)):
                out.append(self._del_to_sel(d))
        for d in self._self_ref_deletes(root.upper(), root_filter):
            out.append(self._del_to_sel(d))
        return [s for s in out if s]

    @staticmethod
    def _del_to_sel(stmt: str) -> str:
        """Converte 'DELETE FROM X WHERE ...' em 'SELECT * FROM X WHERE ...'."""
        body = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--"))
        return re.sub(r"^\s*DELETE\s+FROM\s+", "SELECT * FROM ", body.strip(), flags=re.I)

    def count_sql(self, dml_sql: str) -> str | None:
        """SELECT COUNT(*) com o mesmo WHERE do DML — base da calculadora de execucoes."""
        m = self._PROBE_DEL.match(dml_sql)
        if m:
            t, w = m.group(1), (m.group(2) or "").strip()
            return f"SELECT COUNT(*) FROM {t}" + (f" WHERE {w}" if w else "")
        m = self._PROBE_UPD.match(dml_sql)
        if m:
            return f"SELECT COUNT(*) FROM {m.group(1)} WHERE {m.group(2).strip()}"
        p = self._parse_subselect_dml(dml_sql)
        if p:
            target, _sets, col, rcol, rt, rw = p
            w = f" WHERE {rw}" if rw else ""
            return (f"SELECT COUNT(*) FROM {target} WHERE {col} IN "
                    f"(SELECT {rcol} FROM {rt}{w})")
        return None

    def commit_loop_script(self, base_sql: str, batch_rows: int, iterations: int) -> str:
        """Legado: repetição textual do DML. Mantido para scripts avulsos; o fluxo
        principal agora usa batch_dml + loop no executável (ver ScriptPackager)."""
        stmt = self.batch_dml(base_sql, batch_rows)
        block = f"{stmt};\nCOMMIT;\n"
        header = (f"-- Loop de commit: {iterations} iteracoes x {batch_rows} rows/lote\n")
        return header + block * max(1, int(iterations))
