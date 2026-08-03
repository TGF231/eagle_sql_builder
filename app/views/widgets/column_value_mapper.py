"""Mapeador visual coluna -> valor (INSERT e SET do UPDATE)."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QHeaderView, QLabel, QPushButton,
                             QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from ...models.ddl_parser import Table
from .dialogs import ScalarSubselectDialog


class ColumnValueMapper(QWidget):
    """Mapeador visual coluna -> valor para INSERT (todas as colunas) e SET do UPDATE."""

    def __init__(self, parent=None):
        """Construtor compatível com promoção no Qt Designer (só parent)."""
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lbl_title = QLabel("Colunas → Valores")
        lay.addWidget(self.lbl_title)
        self._tables: dict[str, Table] = {}
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Coluna", "Tipo", "Valor", "Sub"])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setStretchLastSection(False)
        self.table.setColumnWidth(0, 220)
        self.table.setColumnWidth(1, 150)
        self.table.setColumnWidth(2, 260)
        self.table.setColumnWidth(3, 56)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table)
        hint = QLabel("Dica: deixe vazio para omitir; digite NULL, CURRENT_TIMESTAMP "
                      "GEN_ID(gen,1), funções/procedures como UPPER(...) ou (SELECT ...) — expressões\ne subconsultas entram brutas; strings simples são aspeadas automaticamente.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        lay.addWidget(hint)

    def set_title(self, txt: str):
        self.lbl_title.setText(txt)

    def load_table(self, table, tables: dict[str, Table] | None = None):
        self._tables = tables or {}
        self.table.setRowCount(0)
        if not table:
            return
        for c in table.columns:
            r = self.table.rowCount()
            self.table.insertRow(r)
            name = QTableWidgetItem(c.name + (" *" if not c.nullable and not c.default else ""))
            name.setFlags(Qt.ItemFlag.ItemIsEnabled)
            typ = QTableWidgetItem(c.type)
            typ.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(r, 0, name)
            self.table.setItem(r, 1, typ)
            self.table.setItem(r, 2, QTableWidgetItem(""))
            btn = QPushButton("Sub…")
            btn.setToolTip("Subconsulta escalar: qualquer tabela, com ou sem FK")
            btn.setEnabled(bool(self._tables))
            self.table.setCellWidget(r, 3, btn)
            btn.clicked.connect(lambda _, w=btn: self._open_scalar(w))

    def _open_scalar(self, btn):
        r = next((i for i in range(self.table.rowCount())
                  if self.table.cellWidget(i, 3) is btn), -1)
        if r < 0 or not self._tables:
            return
        dlg = ScalarSubselectDialog(self._tables, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_sql:
            self.table.item(r, 2).setText(dlg.result_sql)
            self.table.item(r, 2).setToolTip(dlg.result_sql)

    def values(self) -> dict[str, str]:
        out = {}
        for r in range(self.table.rowCount()):
            col = self.table.item(r, 0).text().replace(" *", "").strip()
            val = (self.table.item(r, 2).text() if self.table.item(r, 2) else "").strip()
            if val:
                out[col] = val
        return out


