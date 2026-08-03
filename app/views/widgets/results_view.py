"""Grid de resultados de SELECT com paginação (FIRST/SKIP) e exportação XLSX/CSV."""
import logging

from PyQt6.QtCore import QAbstractTableModel, Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout,
                             QLabel, QMessageBox, QPushButton, QTableView,
                             QVBoxLayout, QWidget)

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
    def __init__(self, parent=None):
        """Construtor compatível com promoção no Qt Designer (só parent).
        Injete o controller com set_controller() antes de usar."""
        super().__init__(parent)
        self.query_ctrl = None
        self.model = ResultModel()
        self.base_sql: str | None = None
        self.page = 1
        self.has_next = False
        self.all_mode = False
        self.all_rows: list = []
        self.all_headers: list = []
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
        self.b_all = QPushButton("Carregar tudo")
        self.b_all.setToolTip("Busca o resultado completo em uma única consulta "
                              "(limitado por ALL_ROWS_CAP na configuração)")
        self.b_all.clicked.connect(self._load_all)
        pag.addWidget(self.b_all)
        pag.addStretch()
        hint = QLabel("Exportação: página exibida ou, com tudo carregado, o conjunto completo.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        pag.addWidget(hint)
        lay.addLayout(pag)
        self._update_nav()

    def set_controller(self, query_ctrl):
        self.query_ctrl = query_ctrl

    # ---------------- paginação ----------------
    @property
    def page_size(self) -> int:
        return int(self.cb_size.currentText())

    def run_query(self, sql: str):
        """Define o SELECT base e carrega a primeira página."""
        self.base_sql = sql
        self.all_mode = False
        self.all_rows: list = []
        self.all_headers: list = []
        self._go(1)

    def _size_changed(self, _):
        if self.all_mode:
            self._go_memory(1)
        elif self.base_sql:
            self._go(1)

    def _go(self, page: int):
        if not self.base_sql or page < 1:
            return
        self.all_mode = False
        self.all_rows: list = []
        self.all_headers: list = []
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
            if len(rows) <= 2000:
                self.grid.resizeColumnsToContents()
            self._update_nav()
        except Exception as e:
            log.exception("Falha ao carregar página %d", page)
            QMessageBox.critical(self, "Paginação", str(e))

    def _go_memory(self, page: int):
        """Pagina o resultado completo já em memória (sem novas consultas)."""
        total = len(self.all_rows)
        pages = max(1, -(-total // self.page_size))
        page = min(max(1, page), pages)
        self.page = page
        lo = (page - 1) * self.page_size
        rows = self.all_rows[lo:lo + self.page_size]
        self.model.load(self.all_headers, rows)
        self.lbl.setText(f"Linhas {lo + 1}–{lo + len(rows)} de {total} "
                         f"(tudo em memória) · {len(self.all_headers)} coluna(s).")
        if len(rows) <= 2000:
            self.grid.resizeColumnsToContents()
        self.has_next = page < pages
        self._update_nav()

    def _update_nav(self):
        if self.all_mode:
            pages = max(1, -(-len(self.all_rows) // self.page_size))
            self.b_prev.setEnabled(self.page > 1)
            self.b_next.setEnabled(self.page < pages)
            self.lbl_page.setText(f"Página {self.page}/{pages}")
            return
        self.b_prev.setEnabled(self.page > 1 and self.base_sql is not None)
        self.b_next.setEnabled(self.has_next)
        self.lbl_page.setText(f"Página {self.page}" if self.base_sql else "Página —")

    def _load_all(self):
        if not self.base_sql:
            QMessageBox.information(self, "Carregar tudo",
                                    "Execute um SELECT primeiro.")
            return
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        self.lbl.setText("Carregando resultado completo…")
        QApplication.processEvents()
        try:
            headers, rows, truncated = self.query_ctrl.execute_select_all(self.base_sql)
            self.all_mode = True
            self.all_headers, self.all_rows = headers, rows
            self._go_memory(1)
            if truncated:
                QMessageBox.warning(self, "Carregar tudo",
                                    f"Resultado atingiu o teto de {len(rows)} linhas.\n"
                                    "Pode haver mais dados; refine o filtro ou ajuste "
                                    "ALL_ROWS_CAP em app/config.py.")
        except Exception as e:
            log.exception("Carregar tudo falhou")
            QMessageBox.critical(self, "Carregar tudo", str(e))
        finally:
            QApplication.restoreOverrideCursor()

    # ---------------- exportação ----------------
    def _export(self, kind: str):
        exp_h = self.all_headers if self.all_mode else self.model.headers
        exp_r = self.all_rows if self.all_mode else self.model.rows
        if not exp_r:
            QMessageBox.information(self, "Exportar", "Execute um SELECT antes de exportar.")
            return
        flt = "Planilha Excel (*.xlsx)" if kind == "xlsx" else "CSV (*.csv)"
        sug = f"resultado_completo.{kind}" if self.all_mode else f"resultado_p{self.page}.{kind}"
        path, _ = QFileDialog.getSaveFileName(self, "Salvar resultado", sug, flt)
        if not path:
            return
        try:
            self.query_ctrl.export_result(exp_h, exp_r, path)
            self.last_export = path
            QMessageBox.information(self, "Exportar", f"Arquivo salvo:\n{path}")
        except Exception as e:
            log.exception("Exportação falhou")
            QMessageBox.critical(self, "Erro na exportação", str(e))
