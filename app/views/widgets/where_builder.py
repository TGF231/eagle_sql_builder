"""Construtor visual de condições WHERE."""
from PyQt6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                             QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from ...models.ddl_parser import ForeignKey, Table
from ...models.query_generator import (NO_VALUE_OPS, OPERATORS, SUB_OPS,
                                       Condition)
from .dialogs import SubselectDialog
from .common import make_identifier_combo, fit_cell_combo


class WhereBuilder(QWidget):
    """Linhas (conector | coluna | operador | valor | valor2 | sub) para montar o WHERE.

    Colunas que participam de FK habilitam o botão Sub…, que abre a subjanela
    de WHERE na tabela referenciada (IN/NOT IN/EXISTS/NOT EXISTS).
    """

    COLS = ["", "Coluna", "Operador", "Valor", "Valor 2 (BETWEEN)", "Sub"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._columns: list[str] = []
        self._table: Table | None = None
        self._tables: dict[str, Table] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel("Condições WHERE"))
        top.addStretch()
        b_add = QPushButton("+ Condição")
        b_del = QPushButton("− Remover")
        b_add.clicked.connect(self.add_row)
        b_del.clicked.connect(self.remove_row)
        top.addWidget(b_add)
        top.addWidget(b_del)
        lay.addLayout(top)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)  # tudo redimensionável
        hdr.setStretchLastSection(False)
        for i, w in enumerate((56, 220, 150, 170, 150, 56)):
            self.table.setColumnWidth(i, w)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table)

    # ---------- contexto/metadados ----------
    def set_context(self, table: Table | None, tables: dict[str, Table]):
        """Define a tabela corrente (para FKs) e o dicionário de metadados."""
        self._table = table
        self._tables = tables or {}
        self._columns = [c.name for c in table.columns] if table else []
        self.table.setRowCount(0)

    def set_columns(self, columns: list[str]):
        """Compatibilidade: só colunas, sem contexto de FK (botão Sub fica inativo)."""
        self._table = None
        self._tables = {}
        self._columns = columns
        self.table.setRowCount(0)

    def _fk_for(self, column: str) -> ForeignKey | None:
        if not self._table or not column:
            return None
        cu = column.upper()
        return next((fk for fk in self._table.fks
                     if cu in (c.upper() for c in fk.columns)), None)

    # ---------- linhas ----------
    def add_row(self):
        r = self.table.rowCount()
        self.table.insertRow(r)
        conn = QComboBox()
        conn.addItems(["AND", "OR"])
        fit_cell_combo(conn)
        if r == 0:
            conn.setEnabled(False)
        col = make_identifier_combo()
        col.addItems(self._columns)
        op = QComboBox()
        op.addItems(OPERATORS)
        fit_cell_combo(op)
        btn = QPushButton("Sub…")
        btn.setToolTip("Subselect na tabela referenciada (habilitado quando a coluna é FK)")
        self.table.setCellWidget(r, 0, conn)
        self.table.setCellWidget(r, 1, col)
        self.table.setCellWidget(r, 2, op)
        self.table.setItem(r, 3, QTableWidgetItem(""))
        self.table.setItem(r, 4, QTableWidgetItem(""))
        self.table.setCellWidget(r, 5, btn)
        col.currentTextChanged.connect(lambda _, w=col: self._sync_row(w))
        btn.clicked.connect(lambda _, w=btn: self._open_sub(w))
        self._sync_row(col)

    def remove_row(self):
        r = self.table.currentRow()
        self.table.removeRow(r if r >= 0 else self.table.rowCount() - 1)

    def _row_of(self, widget, col_idx: int) -> int:
        return next((r for r in range(self.table.rowCount())
                     if self.table.cellWidget(r, col_idx) is widget), -1)

    def _sync_row(self, col_combo):
        """Habilita Sub… e injeta/remove operadores de subselect conforme a coluna é FK."""
        r = self._row_of(col_combo, 1)
        if r < 0:
            return
        fk = self._fk_for(col_combo.currentText().strip())
        op: QComboBox = self.table.cellWidget(r, 2)
        btn: QPushButton = self.table.cellWidget(r, 5)
        btn.setEnabled(fk is not None)
        have = {op.itemText(i) for i in range(op.count())}
        if fk:
            for label in SUB_OPS:
                if label not in have:
                    op.addItem(label)
        else:
            if op.currentText() in SUB_OPS:
                op.setCurrentIndex(0)
            for label in SUB_OPS:
                idx = op.findText(label)
                if idx >= 0:
                    op.removeItem(idx)
        fit_cell_combo(op)  # popup acompanha os rótulos atuais

    def _open_sub(self, btn):
        r = self._row_of(btn, 5)
        if r < 0:
            return
        colname = self.table.cellWidget(r, 1).currentText().strip()
        fk = self._fk_for(colname)
        if not fk:
            QMessageBox.information(self, "Subselect", f"{colname} não é FK da tabela atual.")
            return
        if fk.ref_table not in self._tables:
            QMessageBox.warning(self, "Subselect",
                                f"Tabela referenciada {fk.ref_table} não está nos metadados.")
            return
        dlg = SubselectDialog(self._table, fk, self._tables, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            op: QComboBox = self.table.cellWidget(r, 2)
            if op.findText(dlg.result_op) < 0:
                op.addItem(dlg.result_op)
            op.setCurrentText(dlg.result_op)
            self.table.item(r, 3).setText(dlg.result_sub)
            self.table.item(r, 3).setToolTip(dlg.result_sub)

    # ---------- saída ----------
    def conditions(self) -> list[Condition]:
        out = []
        for r in range(self.table.rowCount()):
            col = self.table.cellWidget(r, 1).currentText().strip()
            if not col:
                continue
            op = self.table.cellWidget(r, 2).currentText()
            v1 = (self.table.item(r, 3).text() if self.table.item(r, 3) else "").strip()
            v2 = (self.table.item(r, 4).text() if self.table.item(r, 4) else "").strip()
            if op not in NO_VALUE_OPS and not v1:
                continue
            out.append(Condition(column=col, operator=op, value=v1, value2=v2,
                                 connector=self.table.cellWidget(r, 0).currentText()))
        return out


