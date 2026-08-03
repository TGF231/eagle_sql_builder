# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'select_tab.ui'
##
## Created by: Qt User Interface Compiler version 6.11.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
    QSizePolicy, QSpacerItem, QSplitter, QVBoxLayout,
    QWidget)

from app.views.widgets.limit_bar import LimitBar
from app.views.widgets.order_by_builder import OrderByBuilder
from app.views.widgets.results_view import ResultsView
from app.views.widgets.where_builder import WhereBuilder

class Ui_SelectTab(object):
    def setupUi(self, SelectTab):
        if not SelectTab.objectName():
            SelectTab.setObjectName(u"SelectTab")
        self.layRoot = QVBoxLayout(SelectTab)
        self.layRoot.setObjectName(u"layRoot")
        self.splitter = QSplitter(SelectTab)
        self.splitter.setObjectName(u"splitter")
        self.splitter.setOrientation(Qt.Orientation.Horizontal)
        self.panelEsq = QWidget(self.splitter)
        self.panelEsq.setObjectName(u"panelEsq")
        self.panelEsq.setMinimumSize(QSize(420, 0))
        self.layEsq = QVBoxLayout(self.panelEsq)
        self.layEsq.setObjectName(u"layEsq")
        self.layEsq.setContentsMargins(0, 0, 0, 0)
        self.layTabela = QHBoxLayout()
        self.layTabela.setObjectName(u"layTabela")
        self.lblTabela = QLabel(self.panelEsq)
        self.lblTabela.setObjectName(u"lblTabela")

        self.layTabela.addWidget(self.lblTabela)

        self.cbTable = QComboBox(self.panelEsq)
        self.cbTable.setObjectName(u"cbTable")
        self.cbTable.setEditable(True)

        self.layTabela.addWidget(self.cbTable)


        self.layEsq.addLayout(self.layTabela)

        self.lblCols = QLabel(self.panelEsq)
        self.lblCols.setObjectName(u"lblCols")

        self.layEsq.addWidget(self.lblCols)

        self.listCols = QListWidget(self.panelEsq)
        self.listCols.setObjectName(u"listCols")

        self.layEsq.addWidget(self.listCols)

        self.whereBuilder = WhereBuilder(self.panelEsq)
        self.whereBuilder.setObjectName(u"whereBuilder")

        self.layEsq.addWidget(self.whereBuilder)

        self.orderBuilder = OrderByBuilder(self.panelEsq)
        self.orderBuilder.setObjectName(u"orderBuilder")

        self.layEsq.addWidget(self.orderBuilder)

        self.limitBar = LimitBar(self.panelEsq)
        self.limitBar.setObjectName(u"limitBar")

        self.layEsq.addWidget(self.limitBar)

        self.layBotoes = QHBoxLayout()
        self.layBotoes.setObjectName(u"layBotoes")
        self.btnGerar = QPushButton(self.panelEsq)
        self.btnGerar.setObjectName(u"btnGerar")

        self.layBotoes.addWidget(self.btnGerar)

        self.btnExec = QPushButton(self.panelEsq)
        self.btnExec.setObjectName(u"btnExec")

        self.layBotoes.addWidget(self.btnExec)

        self.spBotoes = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.layBotoes.addItem(self.spBotoes)


        self.layEsq.addLayout(self.layBotoes)

        self.splitter.addWidget(self.panelEsq)
        self.panelDir = QWidget(self.splitter)
        self.panelDir.setObjectName(u"panelDir")
        self.layDir = QVBoxLayout(self.panelDir)
        self.layDir.setObjectName(u"layDir")
        self.layDir.setContentsMargins(0, 0, 0, 0)
        self.lblSql = QLabel(self.panelDir)
        self.lblSql.setObjectName(u"lblSql")

        self.layDir.addWidget(self.lblSql)

        self.txtSql = QPlainTextEdit(self.panelDir)
        self.txtSql.setObjectName(u"txtSql")

        self.layDir.addWidget(self.txtSql)

        self.resultsView = ResultsView(self.panelDir)
        self.resultsView.setObjectName(u"resultsView")

        self.layDir.addWidget(self.resultsView)

        self.splitter.addWidget(self.panelDir)

        self.layRoot.addWidget(self.splitter)


        self.retranslateUi(SelectTab)

        QMetaObject.connectSlotsByName(SelectTab)
    # setupUi

    def retranslateUi(self, SelectTab):
        self.lblTabela.setText(QCoreApplication.translate("SelectTab", u"Tabela:", None))
        self.lblCols.setText(QCoreApplication.translate("SelectTab", u"Colunas (nenhuma marcada = *):", None))
        self.btnGerar.setText(QCoreApplication.translate("SelectTab", u"Gerar SQL \u25b6", None))
        self.btnExec.setText(QCoreApplication.translate("SelectTab", u"Executar SELECT", None))
        self.lblSql.setText(QCoreApplication.translate("SelectTab", u"SQL (edit\u00e1vel antes de executar/gerar script):", None))
        self.txtSql.setPlaceholderText(QCoreApplication.translate("SelectTab", u"SELECT gerado aparece aqui; edite livremente.", None))
        pass
    # retranslateUi

