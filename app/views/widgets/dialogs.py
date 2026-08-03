"""Diálogos de subconsulta (por FK e escalar)."""
from PyQt6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                             QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPlainTextEdit, QPushButton,
                             QVBoxLayout)

from ...models.ddl_parser import ForeignKey, Table
from ...models.query_generator import (SUB_OPS,
                                       QueryGenerator)
from .common import make_identifier_combo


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
        from .where_builder import WhereBuilder  # import diferido: evita ciclo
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
        from ...models.query_generator import QueryGenerator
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

        from .where_builder import WhereBuilder  # import diferido: evita ciclo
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


