# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'main_window.ui'
##
## Created by: Qt User Interface Compiler version 6.11.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient,
    QCursor, QFont, QFontDatabase, QGradient,
    QIcon, QImage, QKeySequence, QLinearGradient,
    QPainter, QPalette, QPixmap, QRadialGradient,
    QTransform)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGridLayout,
    QGroupBox, QLabel, QLineEdit, QMainWindow,
    QPushButton, QSizePolicy, QSpacerItem, QSpinBox,
    QStatusBar, QTabWidget, QVBoxLayout, QWidget)

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1280, 860)
        self.actDark = QAction(MainWindow)
        self.actDark.setObjectName(u"actDark")
        self.actDark.setCheckable(True)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.layMain = QVBoxLayout(self.centralwidget)
        self.layMain.setObjectName(u"layMain")
        self.horizontalSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.layMain.addItem(self.horizontalSpacer)

        self.grpConexao = QGroupBox(self.centralwidget)
        self.grpConexao.setObjectName(u"grpConexao")
        self.layConexao = QGridLayout(self.grpConexao)
        self.layConexao.setObjectName(u"layConexao")
        self.lblFdb = QLabel(self.grpConexao)
        self.lblFdb.setObjectName(u"lblFdb")

        self.layConexao.addWidget(self.lblFdb, 0, 0, 1, 1)

        self.edFdb = QLineEdit(self.grpConexao)
        self.edFdb.setObjectName(u"edFdb")

        self.layConexao.addWidget(self.edFdb, 0, 1, 1, 1)

        self.btnBrowse = QPushButton(self.grpConexao)
        self.btnBrowse.setObjectName(u"btnBrowse")

        self.layConexao.addWidget(self.btnBrowse, 0, 2, 1, 1)

        self.lblHost = QLabel(self.grpConexao)
        self.lblHost.setObjectName(u"lblHost")

        self.layConexao.addWidget(self.lblHost, 0, 3, 1, 1)

        self.edHost = QLineEdit(self.grpConexao)
        self.edHost.setObjectName(u"edHost")

        self.layConexao.addWidget(self.edHost, 0, 4, 1, 1)

        self.lblAlias = QLabel(self.grpConexao)
        self.lblAlias.setObjectName(u"lblAlias")

        self.layConexao.addWidget(self.lblAlias, 0, 5, 1, 1)

        self.cbAlias = QComboBox(self.grpConexao)
        self.cbAlias.setObjectName(u"cbAlias")
        self.cbAlias.setEditable(True)
        self.cbAlias.setMinimumWidth(170)

        self.layConexao.addWidget(self.cbAlias, 0, 6, 1, 1)

        self.btnAliasReload = QPushButton(self.grpConexao)
        self.btnAliasReload.setObjectName(u"btnAliasReload")

        self.layConexao.addWidget(self.btnAliasReload, 0, 7, 1, 1)

        self.lblUser = QLabel(self.grpConexao)
        self.lblUser.setObjectName(u"lblUser")

        self.layConexao.addWidget(self.lblUser, 1, 0, 1, 1)

        self.edUser = QLineEdit(self.grpConexao)
        self.edUser.setObjectName(u"edUser")

        self.layConexao.addWidget(self.edUser, 1, 1, 1, 1)

        self.lblPwd = QLabel(self.grpConexao)
        self.lblPwd.setObjectName(u"lblPwd")

        self.layConexao.addWidget(self.lblPwd, 1, 3, 1, 1)

        self.edPwd = QLineEdit(self.grpConexao)
        self.edPwd.setObjectName(u"edPwd")
        self.edPwd.setEchoMode(QLineEdit.EchoMode.Password)

        self.layConexao.addWidget(self.edPwd, 1, 4, 1, 4)

        self.lblFbBin = QLabel(self.grpConexao)
        self.lblFbBin.setObjectName(u"lblFbBin")

        self.layConexao.addWidget(self.lblFbBin, 2, 0, 1, 1)

        self.edFbBin = QLineEdit(self.grpConexao)
        self.edFbBin.setObjectName(u"edFbBin")

        self.layConexao.addWidget(self.edFbBin, 2, 1, 1, 7)

        self.btnConnect = QPushButton(self.grpConexao)
        self.btnConnect.setObjectName(u"btnConnect")

        self.layConexao.addWidget(self.btnConnect, 3, 0, 1, 1)

        self.btnDdl = QPushButton(self.grpConexao)
        self.btnDdl.setObjectName(u"btnDdl")

        self.layConexao.addWidget(self.btnDdl, 3, 1, 1, 1)

        self.lblMeta = QLabel(self.grpConexao)
        self.lblMeta.setObjectName(u"lblMeta")

        self.layConexao.addWidget(self.lblMeta, 3, 2, 1, 6)

        self.layConexao.setColumnStretch(1, 4)
        self.layConexao.setColumnStretch(4, 2)
        self.layConexao.setColumnStretch(6, 2)

        self.layMain.addWidget(self.grpConexao)

        self.tabs = QTabWidget(self.centralwidget)
        self.tabs.setObjectName(u"tabs")

        self.layMain.addWidget(self.tabs)

        self.grpAvancado = QGroupBox(self.centralwidget)
        self.grpAvancado.setObjectName(u"grpAvancado")
        self.layAvancado = QGridLayout(self.grpAvancado)
        self.layAvancado.setObjectName(u"layAvancado")
        self.chkLoop = QCheckBox(self.grpAvancado)
        self.chkLoop.setObjectName(u"chkLoop")

        self.layAvancado.addWidget(self.chkLoop, 0, 0, 1, 1)

        self.lblBatch = QLabel(self.grpAvancado)
        self.lblBatch.setObjectName(u"lblBatch")

        self.layAvancado.addWidget(self.lblBatch, 0, 1, 1, 1)

        self.spBatch = QSpinBox(self.grpAvancado)
        self.spBatch.setObjectName(u"spBatch")
        self.spBatch.setMaximum(1000000)
        self.spBatch.setMinimum(1)
        self.spBatch.setValue(1000)

        self.layAvancado.addWidget(self.spBatch, 0, 2, 1, 1)

        self.lblIter = QLabel(self.grpAvancado)
        self.lblIter.setObjectName(u"lblIter")

        self.layAvancado.addWidget(self.lblIter, 0, 3, 1, 1)

        self.spIter = QSpinBox(self.grpAvancado)
        self.spIter.setObjectName(u"spIter")
        self.spIter.setMaximum(100000)
        self.spIter.setMinimum(1)
        self.spIter.setValue(50)

        self.layAvancado.addWidget(self.spIter, 0, 4, 1, 1)

        self.btnCalc = QPushButton(self.grpAvancado)
        self.btnCalc.setObjectName(u"btnCalc")

        self.layAvancado.addWidget(self.btnCalc, 0, 5, 1, 1)

        self.btnPack = QPushButton(self.grpAvancado)
        self.btnPack.setObjectName(u"btnPack")

        self.layAvancado.addWidget(self.btnPack, 0, 6, 1, 1)

        self.chkBackup = QCheckBox(self.grpAvancado)
        self.chkBackup.setObjectName(u"chkBackup")
        self.chkBackup.setChecked(True)

        self.layAvancado.addWidget(self.chkBackup, 1, 0, 1, 1)

        self.chkZipPwd = QCheckBox(self.grpAvancado)
        self.chkZipPwd.setObjectName(u"chkZipPwd")

        self.layAvancado.addWidget(self.chkZipPwd, 1, 1, 1, 1)

        self.edZipPwd = QLineEdit(self.grpAvancado)
        self.edZipPwd.setObjectName(u"edZipPwd")
        self.edZipPwd.setEchoMode(QLineEdit.EchoMode.Password)
        self.edZipPwd.setEnabled(False)

        self.layAvancado.addWidget(self.edZipPwd, 1, 2, 1, 1)

        self.chkSh = QCheckBox(self.grpAvancado)
        self.chkSh.setObjectName(u"chkSh")

        self.layAvancado.addWidget(self.chkSh, 1, 3, 1, 1)

        self.chkAttach = QCheckBox(self.grpAvancado)
        self.chkAttach.setObjectName(u"chkAttach")

        self.layAvancado.addWidget(self.chkAttach, 1, 4, 1, 2)

        self.btnSnap = QPushButton(self.grpAvancado)
        self.btnSnap.setObjectName(u"btnSnap")

        self.layAvancado.addWidget(self.btnSnap, 1, 6, 1, 1)

        self.chkBlock = QCheckBox(self.grpAvancado)
        self.chkBlock.setObjectName(u"chkBlock")

        self.layAvancado.addWidget(self.chkBlock, 2, 0, 1, 3)

        self.lblWorkers = QLabel(self.grpAvancado)
        self.lblWorkers.setObjectName(u"lblWorkers")

        self.layAvancado.addWidget(self.lblWorkers, 2, 3, 1, 1)

        self.spWorkers = QSpinBox(self.grpAvancado)
        self.spWorkers.setObjectName(u"spWorkers")
        self.spWorkers.setMaximum(8)
        self.spWorkers.setMinimum(1)

        self.layAvancado.addWidget(self.spWorkers, 2, 4, 1, 1)

        self.cbPart = QComboBox(self.grpAvancado)
        self.cbPart.setObjectName(u"cbPart")

        self.layAvancado.addWidget(self.cbPart, 2, 5, 1, 1)

        self.btnRebuild = QPushButton(self.grpAvancado)
        self.btnRebuild.setObjectName(u"btnRebuild")

        self.layAvancado.addWidget(self.btnRebuild, 2, 6, 1, 1)

        self.chkCkpt = QCheckBox(self.grpAvancado)
        self.chkCkpt.setObjectName(u"chkCkpt")
        self.chkCkpt.setChecked(True)

        self.layAvancado.addWidget(self.chkCkpt, 3, 0, 1, 3)

        self.chkPs = QCheckBox(self.grpAvancado)
        self.chkPs.setObjectName(u"chkPs")
        self.chkPs.setChecked(True)

        self.layAvancado.addWidget(self.chkPs, 3, 3, 1, 3)

        self.chkTrig = QCheckBox(self.grpAvancado)
        self.chkTrig.setObjectName(u"chkTrig")

        self.layAvancado.addWidget(self.chkTrig, 4, 0, 1, 3)

        self.chkSweep = QCheckBox(self.grpAvancado)
        self.chkSweep.setObjectName(u"chkSweep")
        self.chkSweep.setChecked(True)

        self.layAvancado.addWidget(self.chkSweep, 4, 3, 1, 3)


        self.layMain.addWidget(self.grpAvancado)

        MainWindow.setCentralWidget(self.centralwidget)
        self.statusbar = QStatusBar(MainWindow)
        self.statusbar.setObjectName(u"statusbar")
        MainWindow.setStatusBar(self.statusbar)

        self.retranslateUi(MainWindow)

        self.tabs.setCurrentIndex(0)


        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"Eagle SQL Builder - Firebird 2.5", None))
        self.actDark.setText(QCoreApplication.translate("MainWindow", u"Tema escuro", None))
#if QT_CONFIG(shortcut)
        self.actDark.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+D", None))
#endif // QT_CONFIG(shortcut)
        self.grpConexao.setTitle(QCoreApplication.translate("MainWindow", u"Conex\u00e3o Firebird 2.5", None))
        self.lblFdb.setText(QCoreApplication.translate("MainWindow", u"Arquivo .FDB:", None))
        self.edFdb.setPlaceholderText(QCoreApplication.translate("MainWindow", u"C:\\dados\\EAGLE.FDB", None))
        self.btnBrowse.setText(QCoreApplication.translate("MainWindow", u"\u2026", None))
        self.lblHost.setText(QCoreApplication.translate("MainWindow", u"Host:", None))
        self.edHost.setPlaceholderText(QCoreApplication.translate("MainWindow", u"vazio = local", None))
        self.lblAlias.setText(QCoreApplication.translate("MainWindow", u"Alias:", None))
        self.btnAliasReload.setText(QCoreApplication.translate("MainWindow", u"\u21bb", None))
        self.lblUser.setText(QCoreApplication.translate("MainWindow", u"Usu\u00e1rio:", None))
        self.edUser.setText(QCoreApplication.translate("MainWindow", u"SYSDBA", None))
        self.lblPwd.setText(QCoreApplication.translate("MainWindow", u"Senha:", None))
        self.lblFbBin.setText(QCoreApplication.translate("MainWindow", u"Firebird bin:", None))
        self.btnConnect.setText(QCoreApplication.translate("MainWindow", u"Conectar", None))
        self.btnDdl.setText(QCoreApplication.translate("MainWindow", u"Recarregar DDL (arquivo)", None))
        self.lblMeta.setText(QCoreApplication.translate("MainWindow", u"Metadados: \u2014", None))
        self.grpAvancado.setTitle(QCoreApplication.translate("MainWindow", u"Par\u00e2metros avan\u00e7ados e gera\u00e7\u00e3o do pacote", None))
        self.chkLoop.setText(QCoreApplication.translate("MainWindow", u"Loop de Commit (UPDATE/DELETE)", None))
        self.lblBatch.setText(QCoreApplication.translate("MainWindow", u"Rows/lote:", None))
        self.lblIter.setText(QCoreApplication.translate("MainWindow", u"Itera\u00e7\u00f5es:", None))
        self.btnCalc.setText(QCoreApplication.translate("MainWindow", u"\U0001f5a9 Calcular", None))
        self.btnPack.setText(QCoreApplication.translate("MainWindow", u"\U0001f4e6 Gerar Pacote .ZIP", None))
        self.chkBackup.setText(QCoreApplication.translate("MainWindow", u"Backup autom\u00e1tico (gbak) antes de DML", None))
        self.chkZipPwd.setText(QCoreApplication.translate("MainWindow", u"Compactar com senha", None))
        self.chkSh.setText(QCoreApplication.translate("MainWindow", u"Gerar tamb\u00e9m executar.sh (Linux)", None))
        self.chkAttach.setText(QCoreApplication.translate("MainWindow", u"Incluir \u00faltimo export no zip", None))
        self.btnSnap.setText(QCoreApplication.translate("MainWindow", u"\U0001f4f8 Snapshot", None))
        self.chkBlock.setText(QCoreApplication.translate("MainWindow", u"EXECUTE BLOCK (dirigido pelo subselect)", None))
        self.lblWorkers.setText(QCoreApplication.translate("MainWindow", u"Workers paralelos:", None))
        self.btnRebuild.setText(QCoreApplication.translate("MainWindow", u"\U0001f501 Reconstruir", None))
        self.chkCkpt.setText(QCoreApplication.translate("MainWindow", u"Checkpoint (retomar da \u00faltima chave)", None))
        self.chkPs.setText(QCoreApplication.translate("MainWindow", u"PowerShell (.ps1 + launcher; cmd puro como fallback)", None))
        self.chkTrig.setText(QCoreApplication.translate("MainWindow", u"Inativar triggers das tabelas afetadas pelo DML", None))
        self.chkSweep.setText(QCoreApplication.translate("MainWindow", u"Sweep (gfix -sweep) ao final", None))
    # retranslateUi

