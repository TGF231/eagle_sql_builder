"""Janela principal do Eagle SQL Builder."""
import logging
import os

from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGridLayout,
                             QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMainWindow,
                             QMessageBox, QPlainTextEdit, QPushButton,
                             QSpinBox, QSplitter, QTabWidget, QVBoxLayout,
                             QWidget)
from PyQt6.QtCore import Qt

from ..models.query_generator import DeleteSpec, InsertSpec, SelectSpec, UpdateSpec
from .query_builder_view import (ColumnValueMapper, LimitBar, OrderByBuilder,
                                 WhereBuilder)
from .results_view import ResultsView

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, cfg, conn_ctrl, query_ctrl):
        super().__init__()
        self.cfg = cfg
        self.conn_ctrl = conn_ctrl
        self.query_ctrl = query_ctrl
        self.setWindowTitle(cfg.APP_NAME)
        self.resize(1180, 780)
        self._build_ui()
        self._load_initial_ddl()

    # ---------------- UI ----------------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.addWidget(self._connection_box())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._select_tab(), "SELECT")
        self.tabs.addTab(self._dml_tab("INSERT"), "INSERT")
        self.tabs.addTab(self._dml_tab("UPDATE"), "UPDATE")
        self.tabs.addTab(self._dml_tab("DELETE"), "DELETE")
        lay.addWidget(self.tabs, 1)
        lay.addWidget(self._advanced_box())
        self.status = QLabel("Pronto.")
        self.statusBar().addWidget(self.status)

    def _connection_box(self) -> QGroupBox:
        g = QGroupBox("Conexão Firebird 2.5")
        grid = QGridLayout(g)
        self.ed_fdb = QLineEdit()
        self.ed_fdb.setPlaceholderText(r"C:\dados\EAGLE.FDB")
        b_browse = QPushButton("…")
        b_browse.setMaximumWidth(32)
        b_browse.clicked.connect(self._browse_fdb)
        self.ed_user = QLineEdit(self.cfg.DEFAULT_USER)
        self.ed_pwd = QLineEdit(self.cfg.DEFAULT_PASSWORD)
        self.ed_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_host = QLineEdit()
        self.ed_host.setPlaceholderText("vazio = local")
        b_conn = QPushButton("Conectar")
        b_conn.clicked.connect(self._connect)
        b_ddl = QPushButton("Recarregar DDL (arquivo)")
        b_ddl.clicked.connect(self._reload_ddl)
        self.lbl_meta = QLabel("Metadados: —")
        grid.addWidget(QLabel("Arquivo .FDB:"), 0, 0)
        grid.addWidget(self.ed_fdb, 0, 1)
        grid.addWidget(b_browse, 0, 2)
        grid.addWidget(QLabel("Host:"), 0, 3)
        grid.addWidget(self.ed_host, 0, 4)
        grid.addWidget(QLabel("Usuário:"), 1, 0)
        grid.addWidget(self.ed_user, 1, 1)
        grid.addWidget(QLabel("Senha:"), 1, 3)
        grid.addWidget(self.ed_pwd, 1, 4)
        row = QHBoxLayout()
        row.addWidget(b_conn)
        row.addWidget(b_ddl)
        row.addWidget(self.lbl_meta)
        row.addStretch()
        grid.addLayout(row, 2, 0, 1, 5)
        return g

    def _table_combo(self) -> QComboBox:
        from .query_builder_view import make_identifier_combo
        return make_identifier_combo()

    def _select_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        top = QHBoxLayout()
        top.addWidget(QLabel("Tabela:"))
        self.sel_table = self._table_combo()
        self.sel_table.currentTextChanged.connect(self._select_table_changed)
        top.addWidget(self.sel_table, 1)
        ll.addLayout(top)
        ll.addWidget(QLabel("Colunas (nenhuma marcada = *):"))
        self.sel_cols = QListWidget()
        self.sel_cols.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        ll.addWidget(self.sel_cols, 1)
        self.sel_where = WhereBuilder()
        ll.addWidget(self.sel_where, 1)
        self.sel_order = OrderByBuilder()
        ll.addWidget(self.sel_order)
        self.sel_limit = LimitBar()
        ll.addWidget(self.sel_limit)
        btns = QHBoxLayout()
        b_prev = QPushButton("Gerar SQL ▶")
        b_prev.clicked.connect(lambda: self._preview("SELECT"))
        b_run = QPushButton("Executar SELECT")
        b_run.clicked.connect(self._run_select)
        btns.addWidget(b_prev)
        btns.addWidget(b_run)
        btns.addStretch()
        ll.addLayout(btns)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("SQL (editável antes de executar/gerar script):"))
        self.sel_sql = QPlainTextEdit()
        self.sel_sql.setPlaceholderText("SELECT gerado aparece aqui; edite livremente.")
        rl.addWidget(self.sel_sql, 1)
        self.results = ResultsView(self.query_ctrl)
        rl.addWidget(self.results, 2)

        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([480, 700])
        lay.addWidget(split)
        return w

    def _dml_tab(self, kind: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        top = QHBoxLayout()
        top.addWidget(QLabel("Tabela:"))
        combo = self._table_combo()
        top.addWidget(combo, 1)
        ll.addLayout(top)

        mapper = None
        where = None
        if kind == "INSERT":
            mapper = ColumnValueMapper("Colunas → Valores (INSERT). Campos com * são NOT NULL sem default:")
            ll.addWidget(mapper, 1)
        elif kind == "UPDATE":
            mapper = ColumnValueMapper("SET: colunas → novos valores (preencha só as que mudam):")
            ll.addWidget(mapper, 1)
            where = WhereBuilder()
            ll.addWidget(where, 1)
        else:  # DELETE
            where = WhereBuilder()
            ll.addWidget(where, 1)

        b_prev = QPushButton("Gerar SQL ▶")
        b_prev.clicked.connect(lambda: self._preview(kind))
        row = QHBoxLayout()
        row.addWidget(b_prev)
        row.addStretch()
        ll.addLayout(row)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("SQL (editável antes de gerar o script):"))
        sql_edit = QPlainTextEdit()
        rl.addWidget(sql_edit, 1)
        warn = QLabel("⚠ DML: use Backup automático e Loop de Commit (abaixo) em cargas grandes.")
        warn.setObjectName("warn")
        rl.addWidget(warn)

        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([520, 640])
        lay.addWidget(split)

        combo.currentTextChanged.connect(lambda name, k=kind: self._dml_table_changed(k, name))
        setattr(self, f"w_{kind.lower()}", {"combo": combo, "mapper": mapper,
                                            "where": where, "sql": sql_edit})
        return w

    def _advanced_box(self) -> QGroupBox:
        g = QGroupBox("Parâmetros avançados e geração do pacote")
        grid = QGridLayout(g)
        self.chk_loop = QCheckBox("Loop de Commit (UPDATE/DELETE)")
        self.sp_batch = QSpinBox()
        self.sp_batch.setRange(1, 1_000_000)
        self.sp_batch.setValue(1000)
        self.sp_batch.setEnabled(False)
        self.sp_iter = QSpinBox()
        self.sp_iter.setRange(1, 100_000)
        self.sp_iter.setValue(50)
        self.sp_iter.setEnabled(False)
        self.chk_loop.toggled.connect(self.sp_batch.setEnabled)
        self.chk_loop.toggled.connect(self.sp_iter.setEnabled)
        self.chk_backup = QCheckBox("Backup automático (gbak) antes de DML")
        self.chk_backup.setChecked(True)
        self.chk_zip_pwd = QCheckBox("Compactar com senha")
        self.ed_zip_pwd = QLineEdit()
        self.ed_zip_pwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_zip_pwd.setEnabled(False)
        self.chk_zip_pwd.toggled.connect(self.ed_zip_pwd.setEnabled)
        self.chk_sh = QCheckBox("Gerar também executar.sh (Linux)")
        self.chk_attach = QCheckBox("Incluir último export (xlsx/csv) no zip")
        b_pack = QPushButton("📦 Gerar Pacote .ZIP")
        b_pack.setObjectName("primary")
        b_pack.clicked.connect(self._package)

        grid.addWidget(self.chk_loop, 0, 0)
        grid.addWidget(QLabel("Rows/lote:"), 0, 1)
        grid.addWidget(self.sp_batch, 0, 2)
        grid.addWidget(QLabel("Iterações:"), 0, 3)
        grid.addWidget(self.sp_iter, 0, 4)
        grid.addWidget(self.chk_backup, 1, 0)
        grid.addWidget(self.chk_zip_pwd, 1, 1)
        grid.addWidget(self.ed_zip_pwd, 1, 2)
        grid.addWidget(self.chk_sh, 1, 3)
        grid.addWidget(self.chk_attach, 1, 4)
        grid.addWidget(b_pack, 0, 5, 2, 1)
        return g

    # ---------------- dados/metadados ----------------
    def _load_initial_ddl(self):
        try:
            n = self.conn_ctrl.load_ddl_file()
            self._refresh_tables()
            self._set_status(f"DDL carregado: {n} tabelas ({self.conn_ctrl.source}).")
        except Exception as e:
            log.exception("Falha ao carregar DDL inicial")
            self._set_status(f"DDL não carregado: {e}", error=True)

    def _refresh_tables(self):
        names = sorted(self.conn_ctrl.tables)
        for cb in (self.sel_table, self.w_insert["combo"],
                   self.w_update["combo"], self.w_delete["combo"]):
            cur = cb.currentText()
            cb.blockSignals(True)
            cb.clear()
            cb.addItems(names)
            if cur in names:
                cb.setCurrentText(cur)
            cb.blockSignals(False)
        self.lbl_meta.setText(f"Metadados: {len(names)} tabelas ({self.conn_ctrl.source})")
        if names:
            self._select_table_changed(self.sel_table.currentText())
            for k in ("INSERT", "UPDATE", "DELETE"):
                self._dml_table_changed(k, getattr(self, f"w_{k.lower()}")["combo"].currentText())

    def _select_table_changed(self, name: str):
        t = self.conn_ctrl.tables.get(name)
        self.sel_cols.clear()
        cols = [c.name for c in t.columns] if t else []
        for c in cols:
            it = QListWidgetItem(c)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked)
            self.sel_cols.addItem(it)
        self.sel_where.set_columns(cols)
        self.sel_order.set_columns(cols)

    def _dml_table_changed(self, kind: str, name: str):
        w = getattr(self, f"w_{kind.lower()}")
        t = self.conn_ctrl.tables.get(name)
        cols = [c.name for c in t.columns] if t else []
        if w["mapper"]:
            w["mapper"].load_table(t)
        if w["where"]:
            w["where"].set_columns(cols)

    # ---------------- ações ----------------
    def _browse_fdb(self):
        path, _ = QFileDialog.getOpenFileName(self, "Selecionar banco Firebird", "",
                                              "Firebird (*.fdb *.FDB);;Todos (*)")
        if path:
            self.ed_fdb.setText(path)

    def _connect(self):
        try:
            n = self.conn_ctrl.connect(self.ed_fdb.text().strip(),
                                       self.ed_user.text().strip(),
                                       self.ed_pwd.text(),
                                       self.ed_host.text().strip() or None)
            self._refresh_tables()
            self._set_status(f"Conectado. {n} tabelas mapeadas do banco.")
        except Exception as e:
            log.exception("Falha na conexão")
            QMessageBox.critical(self, "Conexão", f"Falha ao conectar:\n{e}")
            self._set_status("Falha na conexão.", error=True)

    def _reload_ddl(self):
        path, _ = QFileDialog.getOpenFileName(self, "Arquivo DDL", "",
                                              "DDL/SQL (*.txt *.sql);;Todos (*)")
        try:
            n = self.conn_ctrl.load_ddl_file(path or None)
            self._refresh_tables()
            self._set_status(f"DDL recarregado: {n} tabelas.")
        except Exception as e:
            QMessageBox.critical(self, "DDL", str(e))

    def _current_kind(self) -> str:
        return ["SELECT", "INSERT", "UPDATE", "DELETE"][self.tabs.currentIndex()]

    def _sql_editor(self, kind: str) -> QPlainTextEdit:
        return self.sel_sql if kind == "SELECT" else getattr(self, f"w_{kind.lower()}")["sql"]

    def _build_spec(self, kind: str):
        if kind == "SELECT":
            cols = [self.sel_cols.item(i).text() for i in range(self.sel_cols.count())
                    if self.sel_cols.item(i).checkState() == Qt.CheckState.Checked]
            first, skip = self.sel_limit.get()
            return SelectSpec(table=self.sel_table.currentText(), columns=cols,
                              where=self.sel_where.conditions(),
                              order_by=self.sel_order.items(), first=first, skip=skip)
        w = getattr(self, f"w_{kind.lower()}")
        table = w["combo"].currentText()
        if kind == "INSERT":
            return InsertSpec(table=table, values=w["mapper"].values())
        if kind == "UPDATE":
            return UpdateSpec(table=table, set_values=w["mapper"].values(),
                              where=w["where"].conditions())
        return DeleteSpec(table=table, where=w["where"].conditions())

    def _preview(self, kind: str):
        try:
            spec = self._build_spec(kind)
            if not spec.table:
                raise ValueError("Selecione uma tabela.")
            if kind in ("UPDATE", "DELETE") and not spec.where:
                if QMessageBox.warning(
                        self, "Sem WHERE",
                        f"{kind} sem WHERE afeta TODAS as linhas de {spec.table}. Continuar?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
            self._sql_editor(kind).setPlainText(self.query_ctrl.build_sql(kind, spec))
            self._set_status(f"SQL {kind} gerado — edite livremente antes de executar/gerar.")
        except Exception as e:
            log.exception("Preview falhou")
            QMessageBox.critical(self, f"Gerar {kind}", str(e))

    def _run_select(self):
        sql = self.sel_sql.toPlainText().strip()
        if not sql:
            self._preview("SELECT")
            sql = self.sel_sql.toPlainText().strip()
            if not sql:
                return
        try:
            self.results.run_query(sql)
            self._set_status(f"SELECT executado (página {self.results.page}, "
                             f"{self.results.page_size} linhas/página).")
        except Exception as e:
            log.exception("SELECT falhou")
            QMessageBox.critical(self, "Executar SELECT", str(e))

    def _package(self):
        kind = self._current_kind()
        sql = self._sql_editor(kind).toPlainText().strip()
        if not sql:
            QMessageBox.information(self, "Pacote", "Gere/edite o SQL na aba atual primeiro.")
            return
        try:
            if self.chk_loop.isChecked() and kind in ("UPDATE", "DELETE"):
                sql = self.query_ctrl.apply_commit_loop(kind, sql,
                                                        self.sp_batch.value(),
                                                        self.sp_iter.value())
            zip_pwd = self.ed_zip_pwd.text() if self.chk_zip_pwd.isChecked() else None
            if self.chk_zip_pwd.isChecked() and not zip_pwd:
                raise ValueError("Informe a senha do zip ou desmarque a opção.")
            extra = ([self.results.last_export]
                     if self.chk_attach.isChecked() and self.results.last_export else None)
            zip_path = self.query_ctrl.package(
                sql, kind,
                fdb_path=self.ed_fdb.text().strip(),
                user=self.ed_user.text().strip(),
                password=self.ed_pwd.text(),
                do_backup=self.chk_backup.isChecked(),
                zip_password=zip_pwd,
                make_sh=self.chk_sh.isChecked(),
                select_output="resultado_select.txt" if kind == "SELECT" else None,
                extra_files=extra)
            self._set_status(f"Pacote gerado: {zip_path}")
            QMessageBox.information(self, "Pacote gerado",
                                    f"ZIP criado com script.sql + executar.bat:\n{zip_path}")
        except Exception as e:
            log.exception("Empacotamento falhou")
            QMessageBox.critical(self, "Gerar pacote", str(e))

    def _set_status(self, msg: str, error: bool = False):
        self.status.setText(msg)
        self.status.setStyleSheet("color:#c0392b;" if error else "")
        (log.error if error else log.info)(msg)

    def closeEvent(self, ev):
        self.conn_ctrl.disconnect()
        super().closeEvent(ev)
