"""Aba LIMPEZAS: fluxos financeiros com cascata, ajuste de caixa e renegociações."""
import logging

from PyQt6.QtWidgets import QMessageBox

from ...models.cleanup_flows import FLOWS
from .base import TabBase

log = logging.getLogger(__name__)

REFS = [("Movimento removido (conservador)", "movimento"),
        ("Saldo da conta (absorve divergência prévia)", "saldo")]


class CleanupTab(TabBase):
    UI_FILE = "cleanup_tab.ui"
    kind = "LIMPEZAS"

    def setup(self):
        self.cbFlow.addItem("COMPLETO")
        self.cbFlow.addItems(list(FLOWS))
        self.cbRef.addItems([r[0] for r in REFS])
        for cb in (self.cbPlano, self.cbPlanoDesp):
            cb.addItem("(não informado — ajuste sai comentado)", 0)
        self.btnPlano.setToolTip("Carregar planos de contas do banco")
        self.cbFlow.currentTextChanged.connect(self._flow_changed)
        self.btnPlano.clicked.connect(self.load_planocontas)
        self.btnPrev.clicked.connect(self.preview)
        self.btnPack.clicked.connect(self.package)
        self.cbPlano.setToolTip(
            "Plano de contas do ajuste (NOT NULL). Lista apenas contas ANALÍTICAS\n"
            "ativas (PLANOCONTA_FILHO=-1) da POSIÇÃO DE CAIXA do fluxo:\n"
            "  ARECEBER/SAIDAS  → 0 = Receitas\n"
            "  APAGAR/ENTRADAS  → 1 = Despesas\n"
            "Ordenada por ID. Requer conexão — use ↻ para carregar.")
        self.flowWhere.setToolTip(
            "Condições extras validadas contra o DDL: colunas da tabela do fluxo e,\n"
            "via Sub…, subconsultas nas tabelas relacionadas por FK.\n"
            "O filtro é propagado para TODA a cascata.")
        self.chkReneg.setToolTip(
            "Renegociadas ficam com saldo > 0 mas não estão mais em aberto.\n"
            "Só entram as origens cujos destinos estão TODOS quitados e cuja\n"
            "renegociação é rastreável. Cadeias A→B→C exigem execuções sucessivas.")
        self._flow_changed(self.cbFlow.currentText())

    # ---------- estado ----------
    def refresh_tables(self):
        self._flow_changed(self.cbFlow.currentText())

    @property
    def is_complete(self) -> bool:
        return self.cbFlow.currentText() == "COMPLETO"

    def _flow_changed(self, key: str):
        completo = key == "COMPLETO"
        flow = None if completo else FLOWS[key]
        self.edDate.setEnabled(completo or bool(flow.date_col))
        self.lblData.setText("Data limite (obrigatória):" if completo
                             else "Data limite:")
        # no COMPLETO as contas sempre entram, então a opção não se aplica
        self.chkContas.setEnabled(not completo and bool(flow.conta_table))
        self.chkReneg.setEnabled(completo or key in ("ARECEBER", "APAGAR"))
        self.chkAvulsos.setVisible(completo)
        # o fluxo COMPLETO gera entradas E saidas: precisa de dois planos
        self.lblPlano.setText("Plano de contas (receita):" if completo
                              else "Plano de contas do ajuste:")
        self.lblPlanoDesp.setVisible(completo)
        self.cbPlanoDesp.setVisible(completo)
        alvo = "ARECEBER" if completo else key
        self.flowWhere.set_context(self.tables.get(alvo), self.tables)
        self.flowWhere.setEnabled(not completo)
        if self.ctx.conn_ctrl.connected:
            self.load_planocontas(silencioso=True)

    def _fill_plano(self, combo, pos: int) -> int:
        """Popula um combo com os planos ANALÍTICOS da posição de caixa dada."""
        itens = self.ctx.query_ctrl.list_planocontas(pos)
        atual = combo.currentData()
        combo.clear()
        combo.addItem("(não informado — ajuste sai comentado)", 0)
        for pid, rot in itens:
            combo.addItem(rot, pid)
        if atual:
            i = combo.findData(atual)
            if i >= 0:
                combo.setCurrentIndex(i)
        return len(itens)

    def load_planocontas(self, silencioso: bool = False):
        try:
            if self.is_complete:      # receitas no 1o combo, despesas no 2o
                n0 = self._fill_plano(self.cbPlano, 0)
                n1 = self._fill_plano(self.cbPlanoDesp, 1)
                self.status(f"{n0} plano(s) de Receitas e {n1} de Despesas "
                            "carregados, ordenados por ID.")
                return
            pos = FLOWS[self.cbFlow.currentText()].plano_posicao
            n = self._fill_plano(self.cbPlano, pos)
            tipo = "Receitas" if pos == 0 else "Despesas"
            self.status(f"{n} plano(s) de {tipo} "
                        f"(POSICAO_CAIXA={pos}) carregados, ordenados por ID.")
        except Exception as e:
            log.exception("Planos de contas")
            if not silencioso:
                QMessageBox.warning(self, "Plano de contas",
                                    f"Não foi possível listar: {e}\n"
                                    "Conecte-se ao banco e tente novamente.")

    def args(self):
        if self.is_complete:
            return dict(date_limit=self.edDate.text().strip(),
                        plano_receita=self.cbPlano.currentData() or 0,
                        plano_despesa=self.cbPlanoDesp.currentData() or 0,
                        adjust_ref=REFS[self.cbRef.currentIndex()][1],
                        include_reneg=self.chkReneg.isChecked(),
                        clean_avulsos=self.chkAvulsos.isChecked())
        extra = self.ctx.query_ctrl.gen.where_sql(self.cbFlow.currentText(),
                                                  self.flowWhere.conditions())
        return dict(flow_key=self.cbFlow.currentText(),
                    date_limit=self.edDate.text().strip(),
                    extra=extra,
                    clean_contas=self.chkContas.isChecked(),
                    planocontas_id=self.cbPlano.currentData() or 0,
                    adjust_ref=REFS[self.cbRef.currentIndex()][1],
                    include_reneg=self.chkReneg.isChecked())

    def preview(self):
        try:
            a = self.args()
            if self.is_complete:
                phases, info = self.ctx.query_ctrl.cleanup_complete_preview(**a)
                out = [f"-- Fluxo COMPLETO — limite {a['date_limit']}",
                       "-- Ordem: contas -> documentos -> orcamentos -> "
                       "lancamentos -> ajuste"]
                out += [f"--   {k}: {v}" for k, v in info["sub"].items()]
                out.append(f"-- Tabelas na cascata: {len(info['nodes'])}")
            else:
                phases, info = self.ctx.query_ctrl.cleanup_preview(**a)
                out = [f"-- Fluxo {a['flow_key']}: {info['flow'].label}",
                       f"-- Filtro da raiz: {info['root_filter']}",
                       f"-- Tabelas na cascata: {len(info['nodes'])}"]
            if info["set_null"]:
                out.append("-- Desvinculadas pelo banco (SET NULL): "
                           + ", ".join(sorted(set(info["set_null"]))))
            out += [f"-- AVISO: {w}" for w in info["warnings"]]
            for ph in phases:
                out += ["", f"/* ===== {ph['name']} ===== */", ph["sql"]]
            self.txtFlow.setPlainText("\n".join(out))
            nome = "COMPLETO" if self.is_complete else a["flow_key"]
            self.status(f"Fluxo {nome}: {len(phases)} fases, "
                        f"{len(info['deletes'])} DELETEs em cascata.")
        except Exception as e:
            log.exception("Preview de limpeza")
            QMessageBox.critical(self, "Limpeza", str(e))

    def package(self):
        try:
            a = self.args()
            if self.is_complete:
                phases, info = self.ctx.query_ctrl.cleanup_complete_preview(**a)
                nome, filtro = "COMPLETO", f"tudo anterior a {a['date_limit']}"
            else:
                phases, info = self.ctx.query_ctrl.cleanup_preview(**a)
                nome, filtro = a["flow_key"], info["root_filter"]
            opts = self.ctx.packaging()
            trigs = (self.ctx.query_ctrl.cleanup_triggers(info)
                     if opts["triggers"] else None)
            msg = [f"Fluxo: {nome}", f"Filtro: {filtro}",
                   f"Cascata: {len(info['deletes'])} DELETEs em "
                   f"{len(info['nodes'])} tabelas dependentes.", ""]
            msg += [f"⚠ {w}" for w in info["warnings"]]
            msg += ["", "O ajuste roda com TRIGGERS ATIVOS (LANCAMENTOSCC_BIUD gera a "
                    "PK, resolve o FLUXOCC e atualiza o saldo).",
                    "Backup .fbk é obrigatório e roda antes de tudo.",
                    "As tabelas EAGLE_LIMPEZA_* ficam no banco para conferência.", "",
                    "Gerar o pacote?"]
            if QMessageBox.warning(
                    self, "Limpeza — confirmação", "\n".join(msg),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            user, pwd = self.ctx.credentials()
            zp = self.ctx.query_ctrl.package_rebuild(
                phases, self.ctx.db_ref(), user, pwd, opts["zip_password"],
                self.ctx.fb_bin(), trigs, opts["do_sweep"])
            self.status(f"Pacote de limpeza {nome} gerado: {zp}")
            QMessageBox.information(self, "Limpeza", f"{len(phases)} fases.\n{zp}")
        except Exception as e:
            log.exception("Pacote de limpeza")
            QMessageBox.critical(self, "Limpeza", str(e))
