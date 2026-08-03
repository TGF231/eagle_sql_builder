"""Abas INSERT / UPDATE / DELETE — mesmo .ui, comportamento por tipo."""
import logging

from PyQt6.QtWidgets import QMessageBox

from ...models.query_generator import DeleteSpec, InsertSpec, UpdateSpec
from .base import TabBase

log = logging.getLogger(__name__)

TITULOS = {
    "INSERT": "Colunas → Valores (INSERT). Campos com * são NOT NULL sem default:",
    "UPDATE": "SET: colunas → novos valores (preencha só as que mudam):",
}


class DmlTab(TabBase):
    UI_FILE = "dml_tab.ui"

    def __init__(self, kind: str, ctx, parent=None):
        self.kind = kind
        super().__init__(ctx, parent)

    def setup(self):
        self.cbTable.setEditable(True)
        self.cbTable.currentTextChanged.connect(self._table_changed)
        self.btnGerar.clicked.connect(self.preview)
        self.splitter.setSizes([520, 640])
        # o mesmo .ui serve aos três tipos: esconde o que não se aplica
        if self.kind == "DELETE":
            self.mapper.hide()
        else:
            self.mapper.set_title(TITULOS[self.kind])
        if self.kind == "INSERT":
            self.whereBuilder.hide()

    @property
    def has_mapper(self) -> bool:
        return self.kind in ("INSERT", "UPDATE")

    @property
    def has_where(self) -> bool:
        return self.kind in ("UPDATE", "DELETE")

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
        if self.has_mapper:
            self.mapper.load_table(t, self.tables)
        if self.has_where:
            self.whereBuilder.set_context(t, self.tables)

    def spec(self):
        tabela = self.cbTable.currentText()
        if self.kind == "INSERT":
            return InsertSpec(table=tabela, values=self.mapper.values())
        if self.kind == "UPDATE":
            return UpdateSpec(table=tabela, set_values=self.mapper.values(),
                              where=self.whereBuilder.conditions())
        return DeleteSpec(table=tabela, where=self.whereBuilder.conditions())

    def current_sql(self) -> str:
        return self.txtSql.toPlainText().strip()

    def set_sql(self, sql: str):
        self.txtSql.setPlainText(sql)

    def preview(self):
        try:
            spec = self.spec()
            if not spec.table:
                raise ValueError("Selecione uma tabela.")
            if self.has_where and not spec.where:
                if QMessageBox.warning(
                        self, "Sem WHERE",
                        f"{self.kind} sem WHERE afeta TODAS as linhas de "
                        f"{spec.table}. Continuar?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
            self.set_sql(self.ctx.query_ctrl.build_sql(self.kind, spec))
            self.status(f"SQL {self.kind} gerado — edite antes de gerar o pacote.")
        except Exception as e:
            log.exception("Preview %s", self.kind)
            QMessageBox.critical(self, f"Gerar {self.kind}", str(e))
