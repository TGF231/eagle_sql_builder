# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'dml_tab.ui'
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
    QPlainTextEdit, QPushButton, QSizePolicy, QSpacerItem,
    QSplitter, QVBoxLayout, QWidget)

from app.views.widgets.column_value_mapper import ColumnValueMapper
from app.views.widgets.where_builder import WhereBuilder

class Ui_DmlTab(object):
    def setupUi(self, DmlTab):
        if not DmlTab.objectName():
            DmlTab.setObjectName(u"DmlTab")
        self.layRoot = QVBoxLayout(DmlTab)
        self.layRoot.setObjectName(u"layRoot")
        self.splitter = QSplitter(DmlTab)
        self.splitter.setObjectName(u"splitter")
        self.splitter.setOrientation(Qt.Orientation.Horizontal)
        self.panelEsq = QWidget(self.splitter)
        self.panelEsq.setObjectName(u"panelEsq")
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

        self.mapper = ColumnValueMapper(self.panelEsq)
        self.mapper.setObjectName(u"mapper")

        self.layEsq.addWidget(self.mapper)

        self.whereBuilder = WhereBuilder(self.panelEsq)
        self.whereBuilder.setObjectName(u"whereBuilder")

        self.layEsq.addWidget(self.whereBuilder)

        self.layBotoes = QHBoxLayout()
        self.layBotoes.setObjectName(u"layBotoes")
        self.btnGerar = QPushButton(self.panelEsq)
        self.btnGerar.setObjectName(u"btnGerar")

        self.layBotoes.addWidget(self.btnGerar)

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

        self.lblWarn = QLabel(self.panelDir)
        self.lblWarn.setObjectName(u"lblWarn")
        self.lblWarn.setWordWrap(True)

        self.layDir.addWidget(self.lblWarn)

        self.splitter.addWidget(self.panelDir)

        self.layRoot.addWidget(self.splitter)


        self.retranslateUi(DmlTab)

        QMetaObject.connectSlotsByName(DmlTab)
    # setupUi

    def retranslateUi(self, DmlTab):
        self.lblTabela.setText(QCoreApplication.translate("DmlTab", u"Tabela:", None))
        self.btnGerar.setText(QCoreApplication.translate("DmlTab", u"Gerar SQL \u25b6", None))
        self.lblSql.setText(QCoreApplication.translate("DmlTab", u"SQL (edit\u00e1vel antes de gerar o script):", None))
        self.lblWarn.setText(QCoreApplication.translate("DmlTab", u"\u26a0 DML: use Backup autom\u00e1tico e Loop de Commit em cargas grandes.", None))
        pass
    # retranslateUi

