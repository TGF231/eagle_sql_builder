"""FIRST/SKIP (equivalente Firebird 2.5 de LIMIT/OFFSET)."""
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit,
                             QWidget)



class LimitBar(QWidget):
    """FIRST/SKIP (equivalente Firebird 2.5 de LIMIT/OFFSET)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel("FIRST (limit):"))
        self.first = QLineEdit()
        self.first.setPlaceholderText("todos")
        self.first.setMaximumWidth(80)
        lay.addWidget(self.first)
        lay.addWidget(QLabel("SKIP (offset):"))
        self.skip = QLineEdit()
        self.skip.setPlaceholderText("0")
        self.skip.setMaximumWidth(80)
        lay.addWidget(self.skip)
        lay.addStretch()

    def get(self):
        def num(le):
            t = le.text().strip()
            return int(t) if t.isdigit() else None
        return num(self.first), num(self.skip)
