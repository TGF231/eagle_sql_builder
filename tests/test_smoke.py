"""Smoke tests: parser do DDL Eagle + geração SQL FB 2.5 + empacotamento."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.models.ddl_parser import parse_ddl_file
from app.models.query_generator import (QueryGenerator, SelectSpec, InsertSpec,
                                        UpdateSpec, DeleteSpec, Condition, OrderItem)
from app.models.script_packager import ScriptPackager, PackageOptions

tables = parse_ddl_file("diagrama_tables_eagle.txt")
assert len(tables) > 300, len(tables)
cfop = tables.get("CFOP"); assert cfop and cfop.pk == ["CFOP_ID"], cfop
cat = tables["CATEGORIAS_MOVIMENTACOES_FIN"]
assert cat.column("DESCRICAO") and not cat.column("DESCRICAO").nullable
apu = tables["APURACAO_FINANCEIRA_MENSAL"]
assert apu.column("AREA").is_numeric and apu.column("DATA_PAGAMENTO").is_date
fk_total = sum(len(t.fks) for t in tables.values())
assert fk_total > 500, fk_total

g = QueryGenerator(tables)
sql = g.select_sql(SelectSpec(table="CFOP", columns=["CFOP_ID", "CFOP_NOME"],
    where=[Condition("CFOP_INATIVO", "=", "0"),
           Condition("CFOP_NOME", "CONTAINING", "venda", connector="AND")],
    order_by=[OrderItem("CFOP_ID", "DESC")], first=20, skip=40))
assert sql.startswith("SELECT FIRST 20 SKIP 40 "), sql
assert "LIMIT" not in sql and "CONTAINING 'venda'" in sql and "CFOP_INATIVO = 0" in sql
print(sql, "\n---")

ins = g.insert_sql(InsertSpec(table="BANCOS", values={"BANCOS_ID": "001", "BANCO_NOME": "Banco d'Agua"}))
assert "VALUES ('001', 'Banco d''Agua')" in ins, ins   # BANCOS_ID é VARCHAR -> aspeado
print(ins, "\n---")

upd = g.update_sql(UpdateSpec(table="CENTROCUSTOS",
    set_values={"CENTROCUSTO_INATIVO": "1", "MODIFICADO": "CURRENT_TIMESTAMP"},
    where=[Condition("CENTROCUSTOS_ID", "=", "10")]))
assert "SET CENTROCUSTO_INATIVO = 1, MODIFICADO = CURRENT_TIMESTAMP" in upd, upd
loop = g.commit_loop_script(upd, 1000, 3)
assert loop.count("COMMIT;") == 3 and "ROWS 1000" in loop
print(loop[:300], "\n---")

dl = g.delete_sql(DeleteSpec(table="CEST", where=[Condition("CEST_TERMINO_VAL", "IS NOT NULL")]))
assert dl == "DELETE FROM CEST\nWHERE CEST_TERMINO_VAL IS NOT NULL", dl

p = ScriptPackager("/tmp/out_pkg")
opts = PackageOptions(fdb_path=r"C:\dados\EAGLE.FDB", user="SYSDBA", password="masterkey",
                      fb_bin=r"C:\Program Files (x86)\Firebird\Firebird_2_5\bin",
                      do_backup=True, make_sh=True)
z = p.build_package(loop, True, opts)
import zipfile
names = zipfile.ZipFile(z).namelist()
assert {"script.sql", "executar.bat", "executar.sh"} <= set(names), names
bat = zipfile.ZipFile(z).read("executar.bat").decode("cp1252")
assert "gbak" in bat and "isql.exe" in bat and "_%TS%.gbak" in bat
sqltxt = zipfile.ZipFile(z).read("script.sql").decode("cp1252")
assert "SET NAMES WIN1252;" in sqltxt and "COMMIT;" in sqltxt
print("ZIP:", z, names)
print("TODOS OS TESTES PASSARAM ✓")

# Paginação: SQL embrulhado com FIRST/SKIP em derived table
class _FakeConn:
    def run_select(self, sql, max_rows):
        assert sql.startswith("SELECT FIRST 101 SKIP 200 x.*"), sql
        assert "FROM (\nSELECT * FROM CFOP\n) x" in sql, sql
        return ["A"], [(i,) for i in range(101)]

import app.controllers.query_controller as qc
class _Cfg:
    OUTPUT_DIR = "/tmp/out_pkg"; MAX_GRID_ROWS = 5000
    DEFAULT_USER = "SYSDBA"; DEFAULT_PASSWORD = "masterkey"
    FB_BIN = "."; CHARSET = "WIN1252"
ctrl = qc.QueryController(_Cfg, type("C", (), {"tables": tables, "run_select": _FakeConn().run_select})())
h, r, has_next = ctrl.execute_select_page("SELECT * FROM CFOP;", page=3, page_size=100)
assert len(r) == 100 and has_next
print("PAGINACAO OK ✓")
