# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'cleanup_tab.ui'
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSizePolicy, QSpacerItem,
    QVBoxLayout, QWidget)

from app.views.widgets.where_builder import WhereBuilder

class Ui_CleanupTab(object):
    def setupUi(self, CleanupTab):
        if not CleanupTab.objectName():
            CleanupTab.setObjectName(u"CleanupTab")
        self.layRoot = QVBoxLayout(CleanupTab)
        self.layRoot.setObjectName(u"layRoot")
        self.grpFluxo = QGroupBox(CleanupTab)
        self.grpFluxo.setObjectName(u"grpFluxo")
        self.layForm = QFormLayout(self.grpFluxo)
        self.layForm.setObjectName(u"layForm")
        self.lblFluxo = QLabel(self.grpFluxo)
        self.lblFluxo.setObjectName(u"lblFluxo")

        self.layForm.setWidget(0, QFormLayout.ItemRole.LabelRole, self.lblFluxo)

        self.cbFlow = QComboBox(self.grpFluxo)
        self.cbFlow.setObjectName(u"cbFlow")

        self.layForm.setWidget(0, QFormLayout.ItemRole.FieldRole, self.cbFlow)

        self.lblData = QLabel(self.grpFluxo)
        self.lblData.setObjectName(u"lblData")

        self.layForm.setWidget(1, QFormLayout.ItemRole.LabelRole, self.lblData)

        self.edDate = QLineEdit(self.grpFluxo)
        self.edDate.setObjectName(u"edDate")

        self.layForm.setWidget(1, QFormLayout.ItemRole.FieldRole, self.edDate)

        self.lblFiltro = QLabel(self.grpFluxo)
        self.lblFiltro.setObjectName(u"lblFiltro")

        self.layForm.setWidget(2, QFormLayout.ItemRole.LabelRole, self.lblFiltro)

        self.flowWhere = WhereBuilder(self.grpFluxo)
        self.flowWhere.setObjectName(u"flowWhere")

        self.layForm.setWidget(2, QFormLayout.ItemRole.FieldRole, self.flowWhere)

        self.chkContas = QCheckBox(self.grpFluxo)
        self.chkContas.setObjectName(u"chkContas")

        self.layForm.setWidget(3, QFormLayout.ItemRole.FieldRole, self.chkContas)

        self.lblPlano = QLabel(self.grpFluxo)
        self.lblPlano.setObjectName(u"lblPlano")

        self.layForm.setWidget(4, QFormLayout.ItemRole.LabelRole, self.lblPlano)

        self.layPlano = QHBoxLayout()
        self.layPlano.setObjectName(u"layPlano")
        self.cbPlano = QComboBox(self.grpFluxo)
        self.cbPlano.setObjectName(u"cbPlano")

        self.layPlano.addWidget(self.cbPlano)

        self.btnPlano = QPushButton(self.grpFluxo)
        self.btnPlano.setObjectName(u"btnPlano")
        self.btnPlano.setMaximumWidth(28)

        self.layPlano.addWidget(self.btnPlano)


        self.layForm.setLayout(4, QFormLayout.ItemRole.FieldRole, self.layPlano)

        self.lblPlanoDesp = QLabel(self.grpFluxo)
        self.lblPlanoDesp.setObjectName(u"lblPlanoDesp")

        self.layForm.setWidget(5, QFormLayout.ItemRole.LabelRole, self.lblPlanoDesp)

        self.layPlanoDesp = QHBoxLayout()
        self.layPlanoDesp.setObjectName(u"layPlanoDesp")
        self.cbPlanoDesp = QComboBox(self.grpFluxo)
        self.cbPlanoDesp.setObjectName(u"cbPlanoDesp")

        self.layPlanoDesp.addWidget(self.cbPlanoDesp)


        self.layForm.setLayout(5, QFormLayout.ItemRole.FieldRole, self.layPlanoDesp)

        self.lblRef = QLabel(self.grpFluxo)
        self.lblRef.setObjectName(u"lblRef")

        self.layForm.setWidget(6, QFormLayout.ItemRole.LabelRole, self.lblRef)

        self.cbRef = QComboBox(self.grpFluxo)
        self.cbRef.setObjectName(u"cbRef")

        self.layForm.setWidget(6, QFormLayout.ItemRole.FieldRole, self.cbRef)

        self.chkReneg = QCheckBox(self.grpFluxo)
        self.chkReneg.setObjectName(u"chkReneg")

        self.layForm.setWidget(7, QFormLayout.ItemRole.FieldRole, self.chkReneg)

        self.chkAvulsos = QCheckBox(self.grpFluxo)
        self.chkAvulsos.setObjectName(u"chkAvulsos")
        self.chkAvulsos.setChecked(True)

        self.layForm.setWidget(8, QFormLayout.ItemRole.FieldRole, self.chkAvulsos)


        self.layRoot.addWidget(self.grpFluxo)

        self.layBotoes = QHBoxLayout()
        self.layBotoes.setObjectName(u"layBotoes")
        self.btnPrev = QPushButton(CleanupTab)
        self.btnPrev.setObjectName(u"btnPrev")

        self.layBotoes.addWidget(self.btnPrev)

        self.btnPack = QPushButton(CleanupTab)
        self.btnPack.setObjectName(u"btnPack")

        self.layBotoes.addWidget(self.btnPack)

        self.spBotoes = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.layBotoes.addItem(self.spBotoes)


        self.layRoot.addLayout(self.layBotoes)

        self.txtFlow = QPlainTextEdit(CleanupTab)
        self.txtFlow.setObjectName(u"txtFlow")

        self.layRoot.addWidget(self.txtFlow)


        self.retranslateUi(CleanupTab)

        QMetaObject.connectSlotsByName(CleanupTab)
    # setupUi

    def retranslateUi(self, CleanupTab):
        self.grpFluxo.setTitle(QCoreApplication.translate("CleanupTab", u"Fluxo de limpeza financeira", None))
        self.lblFluxo.setText(QCoreApplication.translate("CleanupTab", u"Fluxo:", None))
        self.lblData.setText(QCoreApplication.translate("CleanupTab", u"Data limite:", None))
        self.edDate.setPlaceholderText(QCoreApplication.translate("CleanupTab", u"AAAA-MM-DD (obrigat\u00f3rio em SAIDAS/ENTRADAS)", None))
        self.lblFiltro.setText(QCoreApplication.translate("CleanupTab", u"Filtro adicional:", None))
        self.chkContas.setText(QCoreApplication.translate("CleanupTab", u"Limpar tamb\u00e9m as contas vinculadas (sen\u00e3o apenas desvincula)", None))
        self.lblPlano.setText(QCoreApplication.translate("CleanupTab", u"Plano de contas do ajuste:", None))
        self.btnPlano.setText(QCoreApplication.translate("CleanupTab", u"\u21bb", None))
        self.lblPlanoDesp.setText(QCoreApplication.translate("CleanupTab", u"Plano de contas (despesa):", None))
        self.lblRef.setText(QCoreApplication.translate("CleanupTab", u"Refer\u00eancia do ajuste:", None))
        self.chkReneg.setText(QCoreApplication.translate("CleanupTab", u"Incluir contas RENEGOCIADAS cujos destinos j\u00e1 est\u00e3o quitados", None))
        self.chkAvulsos.setText(QCoreApplication.translate("CleanupTab", u"Apagar tamb\u00e9m lan\u00e7amentos avulsos (manuais e transfer\u00eancias) do per\u00edodo", None))
        self.btnPrev.setText(QCoreApplication.translate("CleanupTab", u"Pr\u00e9-visualizar fases \u25b6", None))
        self.btnPack.setText(QCoreApplication.translate("CleanupTab", u"\U0001f4e6 Gerar pacote de limpeza", None))
        self.txtFlow.setPlaceholderText(QCoreApplication.translate("CleanupTab", u"As fases geradas aparecem aqui para revis\u00e3o.", None))
        pass
    # retranslateUi

