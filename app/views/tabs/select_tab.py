"""Aba SELECT: construtor visual, execução paginada e exportação."""
import logging

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidgetItem, QMessageBox

from ...models.query_generator import SelectSpec
from .base import TabBase

log = logging.getLogger(__name__)


class SelectTab(TabBase):
    UI_FILE = "select_tab.ui"
    kind = "SELECT"

    def setup(self):
        self.resultsView.set_controller(self.ctx.query_ctrl)
        self.cbTable.setEditable(True)
        self.cbTable.currentTextChanged.connect(self._table_changed)
        self.btnGerar.clicked.connect(self.preview)
        self.btnExec.clicked.connect(self.execute)
        self.listCols.setSelectionMode(self.listCols.SelectionMode.NoSelection)
        # painel esquerdo é um empilhado de linhas (tabela, WHERE, ORDER BY) —
        # o WhereBuilder sozinho soma ~800px de colunas; o painel direito só
        # tem texto que quebra linha, então ganha menos no arranque
        self.splitter.setSizes([650, 630])

    # ---------- metadados ----------
    def refresh_tables(self):
        nomes = sorted(self.tables)
        cur = self.cbTable.currentText()
        self.cbTable.blockSignals(True)
        self.cbTable.clear()
        self.cbTable.addItems(nomes)
        if cur in nomes:
            self.cbTable.setCurrentText(cur)
        self.cbTable.blockSignals(False)
        self._table_changed(self.cbTable.currentText())

    def _table_changed(self, nome: str):
        t = self.tables.get(nome)
        self.listCols.clear()
        cols = [c.name for c in t.columns] if t else []
        for c in cols:
            it = QListWidgetItem(c)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked)
            self.listCols.addItem(it)
        self.whereBuilder.set_context(t, self.tables)
        self.orderBuilder.set_columns(cols)

    # ---------- SQL ----------
    def spec(self) -> SelectSpec:
        cols = [self.listCols.item(i).text() for i in range(self.listCols.count())
                if self.listCols.item(i).checkState() == Qt.CheckState.Checked]
        first, skip = self.limitBar.get()
        return SelectSpec(table=self.cbTable.currentText(), columns=cols,
                          where=self.whereBuilder.conditions(),
                          order_by=self.orderBuilder.items(), first=first, skip=skip)

    def current_sql(self) -> str:
        return self.txtSql.toPlainText().strip()

    def set_sql(self, sql: str):
        self.txtSql.setPlainText(sql)

    def preview(self):
        try:
            spec = self.spec()
            if not spec.table:
                raise ValueError("Selecione uma tabela.")
            self.set_sql(self.ctx.query_ctrl.build_sql("SELECT", spec))
            self.status("SQL SELECT gerado — edite livremente antes de executar.")
        except Exception as e:
            log.exception("Preview SELECT")
            QMessageBox.critical(self, "Gerar SELECT", str(e))

    def execute(self):
        sql = self.current_sql()
        if not sql:
            self.preview()
            sql = self.current_sql()
            if not sql:
                return
        try:
            self.resultsView.run_query(sql)
            self.status(f"SELECT executado (página {self.resultsView.page}, "
                        f"{self.resultsView.page_size} linhas/página).")
        except Exception as e:
            log.exception("Executar SELECT")
            QMessageBox.critical(self, "Executar SELECT", str(e))
