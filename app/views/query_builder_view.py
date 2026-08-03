"""Widgets do Query Builder visual: WHERE (com subselect por FK), ORDER BY e mapeador coluna->valor."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox,
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QMessageBox, QPlainTextEdit, QPushButton,
                             QSizePolicy, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from ..models.ddl_parser import ForeignKey, Table
from ..models.query_generator import (NO_VALUE_OPS, OPERATORS, SUB_OPS,
                                      Condition, OrderItem, QueryGenerator)

FB_IDENT_LEN = 31  # limite de identificador no Firebird 2.5


def ident_px_width(widget=None) -> int:
    """Largura em pixels de um identificador Firebird completo na fonte atual."""
    font = (widget or QApplication.instance()).font()
    fm = QFontMetrics(font)
    return fm.horizontalAdvance("W" + "N" * (FB_IDENT_LEN - 1)) + 44  # seta + margens


def make_identifier_combo(editable: bool = True) -> QComboBox:
    """Combo para identificadores: a CAIXA acompanha a célula/layout livremente;
    apenas a LISTA suspensa (popup) garante largura para 31 caracteres, então os
    nomes nunca aparecem truncados ao abrir o dropdown."""
    cb = QComboBox()
    cb.setEditable(editable)
    cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    cb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    cb.view().setMinimumWidth(ident_px_width(cb))
    return cb


def _fit_cell_combo(cb: QComboBox) -> QComboBox:
    """Caixa segue a largura da célula (nunca sobrepõe vizinhas); popup abre
    com largura suficiente para o item mais longo."""
    cb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    fm = QFontMetrics(cb.font())
    widest = max((fm.horizontalAdvance(cb.itemText(i)) for i in range(cb.count())),
                 default=0)
    cb.view().setMinimumWidth(widest + 44)
    return cb


class SubselectDialog(QDialog):
    """Subjanela: WHERE na tabela referenciada pela FK, gerando IN/NOT IN/EXISTS/NOT EXISTS."""

    def __init__(self, parent_table: Table, fk: ForeignKey,
                 tables: dict[str, Table], parent=None):
        super().__init__(parent)
        self.parent_table = parent_table
        self.fk = fk
        self.tables = tables
        self.result_op: str | None = None
        self.result_sub: str | None = None
        ref = tables.get(fk.ref_table)
        self.setWindowTitle(f"Subselect: {parent_table.name}.{', '.join(fk.columns)} "
                            f"→ {fk.ref_table}")
        self.resize(760, 520)
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel(f"FK: {parent_table.name}({', '.join(fk.columns)}) → "
                             f"{fk.ref_table}({', '.join(fk.ref_columns)})"))
        top.addStretch()
        top.addWidget(QLabel("Operador:"))
        self.cb_op = QComboBox()
        self.cb_op.addItems(list(SUB_OPS))
        self.cb_op.currentTextChanged.connect(self._refresh_preview)
        top.addWidget(self.cb_op)
        lay.addLayout(top)

        self.where = WhereBuilder()
        self.where.set_context(ref, tables)  # recursivo: FKs da tabela referenciada também abrem subselect
        lay.addWidget(self.where, 1)

        lay.addWidget(QLabel("Prévia da condição:"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(110)
        lay.addWidget(self.preview)

        row = QHBoxLayout()
        b_prev = QPushButton("Atualizar prévia")
        b_prev.clicked.connect(self._refresh_preview)
        row.addWidget(b_prev)
        row.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        lay.addLayout(row)

    def _build(self) -> tuple[str, str]:
        g = QueryGenerator(self.tables)
        w = g.where_sql(self.fk.ref_table, self.where.conditions())
        op = self.cb_op.currentText()
        word = SUB_OPS[op]
        if word in ("IN", "NOT IN"):
            sub = f"SELECT {self.fk.ref_columns[0]} FROM {self.fk.ref_table}"
            if w:
                sub += f" WHERE {w}"
        else:  # EXISTS / NOT EXISTS: subconsulta correlacionada
            corr = " AND ".join(
                f"{self.fk.ref_table}.{rc} = {self.parent_table.name}.{c}"
                for c, rc in zip(self.fk.columns, self.fk.ref_columns))
            sub = f"SELECT 1 FROM {self.fk.ref_table} WHERE {corr}"
            if w:
                sub += f" AND ({w})"
        return op, sub

    def _refresh_preview(self):
        op, sub = self._build()
        word = SUB_OPS[op]
        col = self.fk.columns[0]
        self.preview.setPlainText(f"{col} {word} ({sub})" if word in ("IN", "NOT IN")
                                  else f"{word} ({sub})")

    def _accept(self):
        self.result_op, self.result_sub = self._build()
        self.accept()


class ScalarSubselectDialog(QDialog):
    """Subconsulta escalar para valores de SET/INSERT: qualquer tabela (com ou sem
    FK), coluna de retorno, WHERE visual e correlação manual opcional. Gera
    (SELECT FIRST 1 col FROM tabela WHERE ...)."""

    def __init__(self, tables: dict[str, Table], parent=None):
        super().__init__(parent)
        self.tables = tables
        self.result_sql: str | None = None
        self.setWindowTitle("Subconsulta escalar (valor)")
        self.resize(720, 500)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Tabela:"))
        self.cb_t = make_identifier_combo()
        self.cb_t.addItems(sorted(tables))
        top.addWidget(self.cb_t, 1)
        top.addWidget(QLabel("Coluna retornada:"))
        self.cb_c = make_identifier_combo()
        top.addWidget(self.cb_c, 1)
        lay.addLayout(top)
        self.where = WhereBuilder()
        lay.addWidget(self.where, 1)
        corr = QHBoxLayout()
        corr.addWidget(QLabel("Correlação manual (opcional):"))
        self.ed_corr = QLineEdit()
        self.ed_corr.setPlaceholderText("ex.: PESSOAS.PESSOAS_ID = RECEBIMENTOS.PESSOAS_ID")
        corr.addWidget(self.ed_corr, 1)
        lay.addLayout(corr)
        lay.addWidget(QLabel("Prévia:"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(90)
        lay.addWidget(self.preview)
        row = QHBoxLayout()
        b_prev = QPushButton("Atualizar prévia")
        b_prev.clicked.connect(self._refresh)
        row.addWidget(b_prev)
        row.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        lay.addLayout(row)
        self.cb_t.currentTextChanged.connect(self._table_changed)
        self._table_changed(self.cb_t.currentText())

    def _table_changed(self, name):
        t = self.tables.get(name)
        cols = [c.name for c in t.columns] if t else []
        self.cb_c.clear()
        self.cb_c.addItems(cols)
        self.where.set_context(t, self.tables)

    def _build(self) -> str:
        from ..models.query_generator import QueryGenerator
        t, c = self.cb_t.currentText().strip(), self.cb_c.currentText().strip()
        conds = []
        w = QueryGenerator(self.tables).where_sql(t, self.where.conditions())
        if w:
            conds.append(w)
        if self.ed_corr.text().strip():
            conds.append(self.ed_corr.text().strip())
        sql = f"SELECT FIRST 1 {c} FROM {t}"
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        return f"({sql})"

    def _refresh(self):
        self.preview.setPlainText(self._build())

    def _accept(self):
        if not self.cb_t.currentText().strip() or not self.cb_c.currentText().strip():
            QMessageBox.information(self, "Subconsulta", "Escolha tabela e coluna.")
            return
        self.result_sql = self._build()
        self.accept()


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
        _fit_cell_combo(conn)
        if r == 0:
            conn.setEnabled(False)
        col = make_identifier_combo()
        col.addItems(self._columns)
        op = QComboBox()
        op.addItems(OPERATORS)
        _fit_cell_combo(op)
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
        _fit_cell_combo(op)  # popup acompanha os rótulos atuais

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
        _fit_cell_combo(d)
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
