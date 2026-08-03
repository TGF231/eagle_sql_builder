"""Janela principal: carrega main_window.ui e orquestra conexão, abas e pacotes."""
import logging
import os

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QFileDialog, QMainWindow,
                             QMessageBox, QSizePolicy, QToolButton)

from .tabs import AppContext, CleanupTab, DmlTab, SelectTab
from .tabs.base import UI_DIR
from .widgets import make_identifier_combo

log = logging.getLogger(__name__)

PARTICOES = [("MOD (embaralhado)", "mod"), ("Faixas (sequencial)", "range")]


class MainWindow(QMainWindow):
    def __init__(self, cfg, conn_ctrl, query_ctrl):
        super().__init__()
        self.cfg, self.conn_ctrl, self.query_ctrl = cfg, conn_ctrl, query_ctrl
        uic.loadUi(os.path.join(UI_DIR, "main_window.ui"), self)
        self._aliases = {}
        self._build_tabs()
        self._wire()
        self._init_state()

    # ------------------------------------------------------------------ setup
    def _build_tabs(self):
        ctx = AppContext(cfg=self.cfg, conn_ctrl=self.conn_ctrl,
                         query_ctrl=self.query_ctrl, status=self.set_status,
                         db_ref=self.db_ref, fb_bin=self.fb_bin,
                         credentials=self.credentials)
        ctx.packaging = self.packaging_options   # usado pela aba de limpezas
        self.tab_select = SelectTab(ctx)
        self.tab_insert = DmlTab("INSERT", ctx)
        self.tab_update = DmlTab("UPDATE", ctx)
        self.tab_delete = DmlTab("DELETE", ctx)
        self.tab_cleanup = CleanupTab(ctx)
        self.all_tabs = [self.tab_select, self.tab_insert, self.tab_update,
                         self.tab_delete, self.tab_cleanup]
        for t in self.all_tabs:
            self.tabs.addTab(t, t.kind)

    def _create_floating_theme_button(self):
        """Botão de tema fora de qualquer layout: filho direto da janela, não
        do centralwidget. Assim ele nunca herda margens de layout — é apenas
        posicionado por coordenadas, recalculadas a cada resize."""
        self.btnTheme = QToolButton(self)
        self.btnTheme.setObjectName("btnTheme")
        self.btnTheme.setCheckable(True)
        self.btnTheme.setFixedSize(34, 34)
        self.btnTheme.setIconSize(self.btnTheme.size() * 0.6)
        self.btnTheme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnTheme.clicked.connect(self.actDark.toggle)
        self.btnTheme.raise_()  # sempre acima do centralwidget
        self._position_floating_button()  # resizeEvent só dispara em resize real

    def _position_floating_button(self):
        margem = 12
        self.btnTheme.move(self.width() - self.btnTheme.width() - margem, margem)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "btnTheme"):
            self._position_floating_button()

    def _wire(self):
        self._create_floating_theme_button()
        self.btnBrowse.clicked.connect(self._browse_fdb)
        self.btnConnect.clicked.connect(self._connect)
        self.btnDdl.clicked.connect(self._reload_ddl)
        self.btnAliasReload.clicked.connect(self.load_aliases)
        self.edFbBin.editingFinished.connect(self.load_aliases)
        self.addAction(self.actDark)          # habilita o atalho Ctrl+D
        self.actDark.toggled.connect(self.apply_theme)
        self.btnCalc.clicked.connect(self._calc_iterations)
        self.btnPack.clicked.connect(self._package)
        self.btnSnap.clicked.connect(self._package_snapshot)
        self.btnRebuild.clicked.connect(self._package_rebuild)
        self.chkLoop.toggled.connect(self.spBatch.setEnabled)
        self.chkLoop.toggled.connect(self.spIter.setEnabled)
        self.chkLoop.toggled.connect(self.chkBlock.setEnabled)
        self.chkLoop.toggled.connect(self.btnCalc.setEnabled)
        self.chkBlock.toggled.connect(self.spWorkers.setEnabled)
        self.chkBlock.toggled.connect(self.cbPart.setEnabled)
        self.chkBlock.toggled.connect(self.chkCkpt.setEnabled)
        self.chkZipPwd.toggled.connect(self.edZipPwd.setEnabled)

    def _init_state(self):
        # combo de alias: popup com largura de identificador (make_identifier_combo),
        # mas a CAIXA precisa de Expanding — fora de célula de tabela, a política
        # Ignored do helper trava a largura e quebra a proporção com Host/.FDB
        # (mesma armadilha do bug original do combo "sumindo"; ver ARQUITETURA.md).
        alias_pai = self.cbAlias.parentWidget().layout()
        novo = make_identifier_combo()
        novo.setObjectName("cbAlias")
        novo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        # piso em código: o Designer pode não preservar minimumWidth no .ui
        novo.setMinimumWidth(max(170, self.cbAlias.minimumWidth()))
        alias_pai.replaceWidget(self.cbAlias, novo)
        self.cbAlias.deleteLater()
        self.cbAlias = novo
        self.cbPart.addItems([p[0] for p in PARTICOES])
        self.edFbBin.setText(self.cfg.FB_BIN)
        self.edPwd.setText(self.cfg.DEFAULT_PASSWORD)
        for w in (self.spBatch, self.spIter, self.btnCalc, self.chkBlock,
                  self.spWorkers, self.cbPart, self.chkCkpt, self.edZipPwd):
            w.setEnabled(False)
        self.btnPack.setObjectName("primary")
        self.actDark.setChecked(bool(getattr(self.cfg, "DARK_THEME", False)))
        self.apply_theme(self.actDark.isChecked())
        self._tooltips()
        self._load_initial_ddl()
        self.load_aliases()

    def _tooltips(self):
        self.chkBlock.setToolTip(
            "Converte DML com subselect em EXECUTE BLOCK iterando a tabela do "
            "subselect — contorna o plano ruim do FB 2.5 para EXISTS/IN em massa.")
        self.chkCkpt.setToolTip(
            "Itera as chaves em ORDER BY e grava a última em EAGLE_PURGE_CTL: cada "
            "lote retoma de onde parou, eliminando o custo quadrático do loop.")
        self.spWorkers.setToolTip(
            "Conexões isql simultâneas, cada uma numa partição disjunta. No FB 2.5 "
            "um comando usa sempre 1 CPU; paralelismo real exige várias conexões.")
        self.cbPart.setToolTip(
            "MOD: sem preparação, carga equilibrada, I/O disperso.\n"
            "Faixas: cortes por quantis — contíguas e equilibradas, melhor em disco "
            "mecânico. Requer conexão ao gerar.")
        self.chkTrig.setToolTip(
            "Identifica a(s) tabela(s) alvo do DML e inativa SOMENTE os triggers "
            "delas; reativação garantida inclusive nos caminhos de erro.")
        self.chkSweep.setToolTip(
            "Após o expurgo, força a coleta das versões mortas de uma vez. É online "
            "e pode demorar em base grande; falha no sweep é apenas aviso.")
        self.chkPs.setToolTip(
            "Lógica em executar.ps1 (tee console+log, duração por lote, workers via "
            "Start-Process). executar.bat vira launcher; executar_cmd.bat é o "
            "fallback 100% cmd.")
        self.cbAlias.setToolTip(
            "Alias do aliases.conf do Firebird local. Tem prioridade sobre o campo "
            "Arquivo .FDB. Para servidor remoto, preencha o Host e digite o alias.")

    # -------------------------------------------------------------- utilidades
    def set_status(self, msg: str, error: bool = False):
        self.statusbar.showMessage(msg)
        self.statusbar.setStyleSheet("color:#c0392b;" if error else "")
        (log.error if error else log.info)(msg)

    def db_ref(self) -> str:
        """DSN para os scripts: alias > caminho, prefixado pelo host quando houver."""
        db = self.cbAlias.currentText().strip() or self.edFdb.text().strip()
        host = self.edHost.text().strip()
        return f"{host}:{db}" if host and db else db

    def fb_bin(self):
        return self.edFbBin.text().strip() or None

    def credentials(self):
        return self.edUser.text().strip(), self.edPwd.text()

    def apply_theme(self, dark: bool):
        """Aplica o QSS e atualiza o botão. O ícone mostra o destino da ação:
        lua = 'ir para o escuro', sol = 'voltar ao claro'."""
        qss = os.path.join(self.cfg.STATIC_DIR, "dark.qss" if dark else "style.qss")
        try:
            with open(qss, encoding="utf-8") as f:
                QApplication.instance().setStyleSheet(f.read())
        except OSError as e:
            log.warning("Tema não aplicado: %s", e)
        self._update_theme_button(dark)

    def _update_theme_button(self, dark: bool):
        nome = "sun" if dark else "moon"
        caminho = os.path.join(self.cfg.STATIC_DIR, "icons", f"{nome}.svg")
        icone = QIcon(caminho)
        if icone.isNull():                    # sem o arquivo, cai para o símbolo
            self.btnTheme.setText("☀" if dark else "☾")
            log.warning("Ícone não encontrado: %s", caminho)
        else:
            self.btnTheme.setIcon(icone)
            self.btnTheme.setText("")
        self.btnTheme.setChecked(dark)        # mantém o botão em sincronia
        self.btnTheme.setToolTip(
            ("Voltar ao tema claro (Ctrl+D)" if dark
             else "Usar tema escuro (Ctrl+D)"))

    def current_tab(self):
        return self.tabs.currentWidget()

    # ------------------------------------------------------------- metadados
    def _load_initial_ddl(self):
        try:
            n = self.conn_ctrl.load_ddl_file()
            self.refresh_tables()
            self.set_status(f"DDL carregado: {n} tabelas ({self.conn_ctrl.source}).")
        except Exception as e:
            log.exception("DDL inicial")
            self.set_status(f"DDL não carregado: {e}", error=True)

    def refresh_tables(self):
        for t in self.all_tabs:
            t.refresh_tables()
        self.lblMeta.setText(f"Metadados: {len(self.conn_ctrl.tables)} tabelas "
                             f"({self.conn_ctrl.source})")

    def load_aliases(self):
        from ..models.fb_aliases import read_aliases
        cur = self.cbAlias.currentText()
        self._aliases = read_aliases(self.fb_bin() or self.cfg.FB_BIN)
        self.cbAlias.blockSignals(True)
        self.cbAlias.clear()
        self.cbAlias.addItem("")
        for nome, caminho in sorted(self._aliases.items()):
            self.cbAlias.addItem(nome)
            self.cbAlias.setItemData(self.cbAlias.count() - 1, caminho, 3)
        if cur:
            self.cbAlias.setCurrentText(cur)
        self.cbAlias.blockSignals(False)
        if self._aliases:
            self.set_status(f"{len(self._aliases)} alias(es) do aliases.conf.")

    def _browse_fdb(self):
        p, _ = QFileDialog.getOpenFileName(self, "Selecionar banco Firebird", "",
                                           "Firebird (*.fdb *.FDB);;Todos (*)")
        if p:
            self.edFdb.setText(p)

    def _connect(self):
        try:
            n = self.conn_ctrl.connect(self.edFdb.text().strip(),
                                       self.edUser.text().strip(), self.edPwd.text(),
                                       self.edHost.text().strip() or None,
                                       self.cbAlias.currentText().strip() or None)
            self.refresh_tables()
            self.set_status(f"Conectado. {n} tabelas mapeadas do banco.")
        except Exception as e:
            log.exception("Conexão")
            QMessageBox.critical(self, "Conexão", f"Falha ao conectar:\n{e}")
            self.set_status("Falha na conexão.", error=True)

    def _reload_ddl(self):
        p, _ = QFileDialog.getOpenFileName(self, "Arquivo DDL", "",
                                           "DDL/SQL (*.txt *.sql);;Todos (*)")
        try:
            n = self.conn_ctrl.load_ddl_file(p or None)
            self.refresh_tables()
            self.set_status(f"DDL recarregado: {n} tabelas.")
        except Exception as e:
            QMessageBox.critical(self, "DDL", str(e))

    # ------------------------------------------------------- pacotes / opções
    def packaging_options(self) -> dict:
        pwd = self.edZipPwd.text() if self.chkZipPwd.isChecked() else None
        if self.chkZipPwd.isChecked() and not pwd:
            raise ValueError("Informe a senha do zip ou desmarque a opção.")
        return {"zip_password": pwd, "make_sh": self.chkSh.isChecked(),
                "do_backup": self.chkBackup.isChecked(),
                "do_sweep": self.chkSweep.isChecked(),
                "use_powershell": self.chkPs.isChecked(),
                "triggers": self.chkTrig.isChecked()}

    def _triggers_arg(self, dml_sql: str):
        if not self.chkTrig.isChecked():
            return None
        trigs, alvos = self.query_ctrl.triggers_for(dml_sql)
        if not alvos:
            QMessageBox.warning(self, "Triggers",
                                "Não foi possível identificar a tabela alvo do DML; "
                                "nenhum trigger será inativado.")
            return None
        if not trigs:
            self.set_status(f"Tabela(s) {', '.join(alvos)} sem triggers — "
                            "nada a inativar.")
            return None
        self.set_status(f"Triggers a inativar ({', '.join(alvos)}): "
                        f"{len(trigs)} — {', '.join(trigs)}")
        return trigs

    def _calc_iterations(self):
        tab = self.current_tab()
        if tab.kind not in ("UPDATE", "DELETE"):
            QMessageBox.information(self, "Calcular iterações",
                                    "Abra a aba UPDATE ou DELETE.")
            return
        sql = tab.current_sql() or (tab.preview() or tab.current_sql())
        if not sql:
            return
        try:
            total, iters = self.query_ctrl.estimate_iterations(
                tab.kind, sql, self.spBatch.value())
            self.spIter.setValue(min(iters, self.spIter.maximum()))
            self.set_status(f"Calculadora: {total:n} registro(s) no WHERE ÷ "
                            f"{self.spBatch.value():n}/lote = {iters} iteração(ões) "
                            "(com margem; a sonda encerra antes se sobrar).")
        except Exception as e:
            log.exception("Calculadora")
            QMessageBox.critical(self, "Calcular iterações", str(e))

    def _package(self):
        tab = self.current_tab()
        kind = tab.kind
        if kind == "LIMPEZAS":
            tab.package()
            return
        sql = tab.current_sql()
        if not sql:
            QMessageBox.information(self, "Pacote", "Gere/edite o SQL primeiro.")
            return
        try:
            o = self.packaging_options()
            dml_original = sql
            loop_iters = probe = None
            loop_mode = ""
            if self.chkLoop.isChecked() and kind in ("UPDATE", "DELETE"):
                sql, probe, loop_mode = self.query_ctrl.prepare_commit_loop(
                    kind, sql, self.spBatch.value(), self.chkBlock.isChecked(),
                    self.chkBlock.isChecked() and self.chkCkpt.isChecked())
                loop_iters = self.spIter.value()
                tab.set_sql(sql)
                if self.chkBlock.isChecked() and loop_mode != "block":
                    QMessageBox.information(
                        self, "EXECUTE BLOCK",
                        "O SQL atual não tem a forma 'DML ... WHERE col IN/EXISTS "
                        "(subselect simples)'; gerado com a estratégia ROWS.")
            user, pwd = self.credentials()
            trigs = self._triggers_arg(dml_original)
            nw = self.spWorkers.value()
            if (nw > 1 and loop_iters and self.chkBlock.isChecked()
                    and kind in ("UPDATE", "DELETE")):
                modo = PARTICOES[self.cbPart.currentIndex()][1]
                ws = self.query_ctrl.prepare_parallel(
                    kind, dml_original, self.spBatch.value(), nw, modo,
                    self.chkCkpt.isChecked())
                if not ws:
                    raise ValueError(
                        "Paralelismo indisponível: o SQL precisa da forma "
                        "'DML ... WHERE col IN/EXISTS (subselect)' com chave inteira.")
                zp = self.query_ctrl.package_parallel(
                    ws, self.db_ref(), user, pwd, o["do_backup"], o["zip_password"],
                    self.fb_bin(), loop_iters, self.chkCkpt.isChecked(),
                    o["use_powershell"], trigs, o["do_sweep"])
                self.set_status(f"Pacote PARALELO ({nw} workers): {zp}")
                QMessageBox.information(
                    self, "Pacote paralelo",
                    f"{nw} workers com partições {modo}.\n{zp}")
                return
            extra = ([self.tab_select.resultsView.last_export]
                     if self.chkAttach.isChecked()
                     and self.tab_select.resultsView.last_export else None)
            zp = self.query_ctrl.package(
                sql, kind, fdb_path=self.db_ref(), user=user, password=pwd,
                do_backup=o["do_backup"], zip_password=o["zip_password"],
                make_sh=o["make_sh"],
                select_output="resultado_select.txt" if kind == "SELECT" else None,
                extra_files=extra, loop_iterations=loop_iters, probe_sql=probe,
                fb_bin=self.fb_bin(),
                with_checkpoint=(loop_mode == "block" and self.chkCkpt.isChecked()),
                use_powershell=o["use_powershell"], triggers=trigs,
                do_sweep=o["do_sweep"])
            msg = f"Pacote gerado: {zp}"
            if loop_iters:
                estr = "EXECUTE BLOCK" if loop_mode == "block" else "ROWS"
                msg += (f" — loop no executável ({estr}): até {loop_iters}x, "
                        + ("com parada automática (sonda)." if probe
                           else "sem sonda (WHERE não derivável)."))
            self.set_status(msg)
            QMessageBox.information(self, "Pacote gerado", f"{zp}")
        except Exception as e:
            log.exception("Empacotamento")
            QMessageBox.critical(self, "Gerar pacote", str(e))

    def _package_snapshot(self):
        tab = self.current_tab()
        if tab.kind not in ("UPDATE", "DELETE"):
            QMessageBox.information(self, "Snapshot", "Abra a aba UPDATE ou DELETE.")
            return
        sql = tab.current_sql()
        if not sql:
            QMessageBox.information(self, "Snapshot", "Gere o SQL primeiro.")
            return
        try:
            o = self.packaging_options()
            script, total = self.query_ctrl.prepare_snapshot(
                tab.kind, sql, self.spBatch.value())
            user, pwd = self.credentials()
            zp = self.query_ctrl.package(
                script, tab.kind, fdb_path=self.db_ref(), user=user, password=pwd,
                do_backup=o["do_backup"], zip_password=o["zip_password"],
                make_sh=o["make_sh"], fb_bin=self.fb_bin(),
                use_powershell=o["use_powershell"],
                triggers=self._triggers_arg(sql), do_sweep=o["do_sweep"])
            self.set_status(f"Snapshot: {total} chave(s) materializadas. {zp}")
            QMessageBox.information(
                self, "Pacote Snapshot",
                f"{total} chave(s) viraram DML literais.\n{zp}")
        except Exception as e:
            log.exception("Snapshot")
            QMessageBox.critical(self, "Snapshot", str(e))

    def _package_rebuild(self):
        tab = self.current_tab()
        if tab.kind != "DELETE":
            QMessageBox.information(self, "Reconstruir",
                                    "Disponível na aba DELETE.")
            return
        sql = tab.current_sql()
        if not sql:
            QMessageBox.information(self, "Reconstruir", "Gere o SQL primeiro.")
            return
        try:
            o = self.packaging_options()
            phases, an, keep = self.query_ctrl.rebuild_preview(sql)
            msg = [f"Tabela: {an['table']}  |  PK: {', '.join(an['pk'])}",
                   f"Retenção: {keep[:300]}", ""]
            if an["cascade"]:
                msg.append("⚠ FKs filhas com ON DELETE CASCADE — o plano remove a FK "
                           "antes e apaga só os órfãos:")
                msg += [f"   • {n} ({fk.name})" for n, fk in an["cascade"]]
            if an["blocking"]:
                msg.append("⚠ FKs filhas sem CASCADE — o plano protege os pais "
                           "referenciados e recria a FK:")
                msg += [f"   • {n} ({fk.name})" for n, fk in an["blocking"]]
            if not self.conn_ctrl.connected:
                msg.append("⚠ SEM CONEXÃO: colunas vêm do DDL; colunas novas do banco "
                           "NÃO seriam preservadas.")
            msg += ["", f"Fases: {', '.join(p['name'] for p in phases)}",
                    f"Retenção em {an['keep_table']}", "", "Gerar o pacote?"]
            if QMessageBox.warning(
                    self, "Reconstrução — análise de risco", "\n".join(msg),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            user, pwd = self.credentials()
            zp = self.query_ctrl.package_rebuild(
                phases, self.db_ref(), user, pwd, o["zip_password"], self.fb_bin(),
                self._triggers_arg(sql), o["do_sweep"])
            self.set_status(f"Pacote de reconstrução: {zp}")
            QMessageBox.information(self, "Reconstrução",
                                    f"{len(phases)} fases com verificações.\n{zp}")
        except Exception as e:
            log.exception("Reconstrução")
            QMessageBox.critical(self, "Reconstruir", str(e))

    def closeEvent(self, ev):
        self.conn_ctrl.disconnect()
        super().closeEvent(ev)
