"""Helpers de layout compartilhados pelos widgets do Query Builder."""
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QApplication, QComboBox, QSizePolicy

FB_IDENT_LEN = 31  # limite de identificador no Firebird 2.5


def ident_px_width(widget=None) -> int:
    """Largura em pixels de um identificador Firebird completo na fonte atual."""
    font = (widget or QApplication.instance()).font()
    fm = QFontMetrics(font)
    return fm.horizontalAdvance("W" + "N" * (FB_IDENT_LEN - 1)) + 44  # seta + margens


def make_identifier_combo(editable: bool = True) -> QComboBox:
    """Combo para identificadores: a CAIXA acompanha a célula/layout livremente;
    apenas a LISTA suspensa (popup) garante largura para 31 caracteres, então os
    nomes nunca aparecem truncados ao abrir o dropdown."""
    cb = QComboBox()
    cb.setEditable(editable)
    cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    cb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    cb.view().setMinimumWidth(ident_px_width(cb))
    return cb


def fit_cell_combo(cb: QComboBox) -> QComboBox:
    """Caixa segue a largura da célula (nunca sobrepõe vizinhas); popup abre
    com largura suficiente para o item mais longo."""
    cb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    fm = QFontMetrics(cb.font())
    widest = max((fm.horizontalAdvance(cb.itemText(i)) for i in range(cb.count())),
                 default=0)
    cb.view().setMinimumWidth(widest + 44)
    return cb


