"""Grid de resultados de SELECT com paginação (FIRST/SKIP) e exportação XLSX/CSV."""
import logging

from PyQt6.QtCore import QAbstractTableModel, Qt
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                             QMessageBox, QPushButton, QTableView, QVBoxLayout,
                             QWidget)

log = logging.getLogger(__name__)

PAGE_SIZES = [100, 250, 500, 1000, 5000]


class ResultModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.headers: list[str] = []
        self.rows: list = []

    def load(self, headers, rows):
        self.beginResetModel()
        self.headers, self.rows = headers, rows
        self.endResetModel()

    def rowCount(self, parent=None):
        return len(self.rows)

    def columnCount(self, parent=None):
        return len(self.headers)

    def data(self, idx, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            v = self.rows[idx.row()][idx.column()]
            return "" if v is None else str(v)
        return None

    def headerData(self, sec, orient, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return self.headers[sec] if orient == Qt.Orientation.Horizontal else sec + 1
        return None


class ResultsView(QWidget):
    def __init__(self, query_ctrl, parent=None):
        super().__init__(parent)
        self.query_ctrl = query_ctrl
        self.model = ResultModel()
        self.base_sql: str | None = None
        self.page = 1
        self.has_next = False
        self.last_export: str | None = None

        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.lbl = QLabel("Nenhum resultado.")
        bar.addWidget(self.lbl)
        bar.addStretch()
        b_xlsx = QPushButton("Exportar XLSX")
        b_csv = QPushButton("Exportar CSV")
        b_xlsx.clicked.connect(lambda: self._export("xlsx"))
        b_csv.clicked.connect(lambda: self._export("csv"))
        bar.addWidget(b_xlsx)
        bar.addWidget(b_csv)
        lay.addLayout(bar)

        self.grid = QTableView()
        self.grid.setModel(self.model)
        self.grid.setAlternatingRowColors(True)
        lay.addWidget(self.grid)

        pag = QHBoxLayout()
        pag.addWidget(QLabel("Linhas/página:"))
        self.cb_size = QComboBox()
        self.cb_size.addItems([str(s) for s in PAGE_SIZES])
        self.cb_size.setCurrentText("500")
        self.cb_size.currentTextChanged.connect(self._size_changed)
        pag.addWidget(self.cb_size)
        self.b_prev = QPushButton("◀ Anterior")
        self.b_next = QPushButton("Próxima ▶")
        self.b_prev.clicked.connect(lambda: self._go(self.page - 1))
        self.b_next.clicked.connect(lambda: self._go(self.page + 1))
        pag.addWidget(self.b_prev)
        self.lbl_page = QLabel("Página —")
        pag.addWidget(self.lbl_page)
        pag.addWidget(self.b_next)
        pag.addStretch()
        hint = QLabel("Exportação salva a página exibida.")
        hint.setObjectName("hint")
        pag.addWidget(hint)
        lay.addLayout(pag)
        self._update_nav()

    # ---------------- paginação ----------------
    @property
    def page_size(self) -> int:
        return int(self.cb_size.currentText())

    def run_query(self, sql: str):
        """Define o SELECT base e carrega a primeira página."""
        self.base_sql = sql
        self._go(1)

    def _size_changed(self, _):
        if self.base_sql:
            self._go(1)

    def _go(self, page: int):
        if not self.base_sql or page < 1:
            return
        try:
            headers, rows, self.has_next = self.query_ctrl.execute_select_page(
                self.base_sql, page, self.page_size)
            if not rows and page > 1:  # passou do fim
                self.has_next = False
                self._update_nav()
                return
            self.page = page
            self.model.load(headers, rows)
            first = (page - 1) * self.page_size + 1
            last = first + len(rows) - 1
            self.lbl.setText((f"Linhas {first}–{last}" if rows else "0 linha(s)")
                             + f" · {len(headers)} coluna(s).")
            self.grid.resizeColumnsToContents()
            self._update_nav()
        except Exception as e:
            log.exception("Falha ao carregar página %d", page)
            QMessageBox.critical(self, "Paginação", str(e))

    def _update_nav(self):
        self.b_prev.setEnabled(self.page > 1 and self.base_sql is not None)
        self.b_next.setEnabled(self.has_next)
        self.lbl_page.setText(f"Página {self.page}" if self.base_sql else "Página —")

    # ---------------- exportação ----------------
    def _export(self, kind: str):
        if not self.model.rows:
            QMessageBox.information(self, "Exportar", "Execute um SELECT antes de exportar.")
            return
        flt = "Planilha Excel (*.xlsx)" if kind == "xlsx" else "CSV (*.csv)"
        path, _ = QFileDialog.getSaveFileName(self, "Salvar resultado",
                                              f"resultado_p{self.page}.{kind}", flt)
        if not path:
            return
        try:
            self.query_ctrl.export_result(self.model.headers, self.model.rows, path)
            self.last_export = path
            QMessageBox.information(self, "Exportar", f"Arquivo salvo:\n{path}")
        except Exception as e:
            log.exception("Exportação falhou")
            QMessageBox.critical(self, "Erro na exportação", str(e))
