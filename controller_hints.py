"""
controller_hints.py
Barra de ayuda con los botones del mando, en la parte inferior.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget

# símbolo, color, ¿redondo?
BTN_STYLES = {
    # Botones de cara
    "X": ("✕", "#7DB9F2", True),  "✕": ("✕", "#7DB9F2", True),
    "O": ("○", "#F28080", True),  "○": ("○", "#F28080", True),
    "T": ("△", "#6FD9A5", True),  "△": ("△", "#6FD9A5", True),
    "S": ("□", "#C4A2EA", True),  "□": ("□", "#C4A2EA", True),
    # Palancas y cruceta
    "LS": ("L", "#FFFFFF", True), "L3": ("L", "#FFFFFF", True),
    "RS": ("R", "#FFFFFF", True), "R3": ("R", "#FFFFFF", True),
    "DPAD": ("✛", "#FFFFFF", False),
    "↕":  ("↑ ↓", "#FFFFFF", False),
    "←→": ("← →", "#FFFFFF", False),
    # Sistema
    "OPTIONS": ("☰", "#FFFFFF", False), "START": ("☰", "#FFFFFF", False),
    "SELECT":  ("⊟", "#FFFFFF", False), "CREATE": ("—", "#FFFFFF", False),
}


def make_hint_badge(btn_key: str) -> QLabel:
    sym, color, circular = BTN_STYLES.get(btn_key, (btn_key, "#FFFFFF", False))
    badge = QLabel(sym)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setFixedHeight(24)
    if circular:
        badge.setFixedWidth(24)
    else:
        badge.setMinimumWidth(28)
    badge.setStyleSheet(
        f"background: rgba(255,255,255,0.13); color: {color}; border: none; "
        f"border-radius: {12 if circular else 8}px; font-size: 12px; font-weight: 700; "
        f"padding: 0 {0 if circular else 7}px;")
    return badge


class ControllerHints(QWidget):
    def __init__(self, hints: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setFixedHeight(44)
        self.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 0, 24, 8)
        lay.setSpacing(8)
        self._fill(hints)

    def _fill(self, hints):
        lay = self.layout()
        lay.addStretch()
        for btn_key, label in hints:
            txt = QLabel(label)
            txt.setStyleSheet("color: rgba(255,255,255,0.72); font-size: 13px; "
                              "background: transparent; padding-right: 14px;")
            lay.addWidget(make_hint_badge(btn_key))
            lay.addWidget(txt)
        lay.addStretch()

    def update_hints(self, hints: list[tuple[str, str]]):
        while self.layout().count():
            item = self.layout().takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self._fill(hints)
