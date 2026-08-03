"""Construtor visual de ORDER BY."""
from PyQt6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                             QTableWidget, QVBoxLayout, QWidget)

from ...models.query_generator import (OrderItem)
from .common import make_identifier_combo, fit_cell_combo


class OrderByBuilder(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._columns: list[str] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel("ORDER BY"))
        top.addStretch()
        b_add = QPushButton("+ Ordenação")
        b_del = QPushButton("− Remover")
        b_add.clicked.connect(self.add_row)
        b_del.clicked.connect(self.remove_row)
        top.addWidget(b_add)
        top.addWidget(b_del)
        lay.addLayout(top)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Coluna", "Direção"])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setStretchLastSection(False)
        self.table.setColumnWidth(0, 220)
        self.table.setColumnWidth(1, 90)
        self.table.verticalHeader().setVisible(False)
        self.table.setMaximumHeight(110)
        lay.addWidget(self.table)

    def set_columns(self, columns: list[str]):
        self._columns = columns
        self.table.setRowCount(0)

    def add_row(self):
        r = self.table.rowCount()
        self.table.insertRow(r)
        col = make_identifier_combo()
        col.addItems(self._columns)
        d = QComboBox()
        d.addItems(["ASC", "DESC"])
        fit_cell_combo(d)
        self.table.setCellWidget(r, 0, col)
        self.table.setCellWidget(r, 1, d)

    def remove_row(self):
        r = self.table.currentRow()
        self.table.removeRow(r if r >= 0 else self.table.rowCount() - 1)

    def items(self) -> list[OrderItem]:
        return [OrderItem(self.table.cellWidget(r, 0).currentText().strip(),
                          self.table.cellWidget(r, 1).currentText())
                for r in range(self.table.rowCount())
                if self.table.cellWidget(r, 0).currentText().strip()]


