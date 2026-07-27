"""Widgets do Query Builder visual: WHERE, ORDER BY e mapeador coluna->valor."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from ..models.query_generator import NO_VALUE_OPS, OPERATORS, Condition, OrderItem

FB_IDENT_LEN = 31  # limite de identificador no Firebird 2.5


def make_identifier_combo(editable: bool = True) -> QComboBox:
    """Combo cuja largura mínima acomoda um identificador Firebird completo (31 chars)."""
    cb = QComboBox()
    cb.setEditable(editable)
    cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    cb.setMinimumContentsLength(FB_IDENT_LEN)
    cb.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    return cb


class WhereBuilder(QWidget):
    """Linhas (conector | coluna | operador | valor | valor2) para montar o WHERE."""

    COLS = ["", "Coluna", "Operador", "Valor", "Valor 2 (BETWEEN)"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._columns: list[str] = []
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
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table)

    def set_columns(self, columns: list[str]):
        self._columns = columns
        self.table.setRowCount(0)

    def add_row(self):
        r = self.table.rowCount()
        self.table.insertRow(r)
        conn = QComboBox()
        conn.addItems(["AND", "OR"])
        if r == 0:
            conn.setEnabled(False)
        col = make_identifier_combo()
        col.addItems(self._columns)
        op = QComboBox()
        op.addItems(OPERATORS)
        self.table.setCellWidget(r, 0, conn)
        self.table.setCellWidget(r, 1, col)
        self.table.setCellWidget(r, 2, op)
        self.table.setItem(r, 3, QTableWidgetItem(""))
        self.table.setItem(r, 4, QTableWidgetItem(""))

    def remove_row(self):
        r = self.table.currentRow()
        self.table.removeRow(r if r >= 0 else self.table.rowCount() - 1)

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
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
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


class ColumnValueMapper(QWidget):
    """Mapeador visual coluna -> valor para INSERT (todas as colunas) e SET do UPDATE."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(title))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Coluna", "Tipo", "Valor"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table)
        hint = QLabel("Dica: deixe vazio para omitir; digite NULL, CURRENT_TIMESTAMP "
                      "ou GEN_ID(gen,1) quando aplicável. Strings são aspeadas automaticamente.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        lay.addWidget(hint)

    def load_table(self, table):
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

    def values(self) -> dict[str, str]:
        out = {}
        for r in range(self.table.rowCount()):
            col = self.table.item(r, 0).text().replace(" *", "").strip()
            val = (self.table.item(r, 2).text() if self.table.item(r, 2) else "").strip()
            if val:
                out[col] = val
        return out


class LimitBar(QWidget):
    """FIRST/SKIP (equivalente Firebird 2.5 de LIMIT/OFFSET)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel("FIRST (limit):"))
        self.first = QLineEdit()
        self.first.setPlaceholderText("todos")
        self.first.setMaximumWidth(80)
        lay.addWidget(self.first)
        lay.addWidget(QLabel("SKIP (offset):"))
        self.skip = QLineEdit()
        self.skip.setPlaceholderText("0")
        self.skip.setMaximumWidth(80)
        lay.addWidget(self.skip)
        lay.addStretch()

    def get(self):
        def num(le):
            t = le.text().strip()
            return int(t) if t.isdigit() else None
        return num(self.first), num(self.skip)
