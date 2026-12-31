"""
exit_dialog.py — Diálogo de salida de Manor Arcade.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
)
from PyQt6.QtCore import Qt, QPropertyAnimation, QEasingCurve, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap, QPainterPath
from PyQt6.QtWidgets import QGraphicsOpacityEffect
from theme_manager import THEME


def _make_power_icon(size: int, color: str) -> QPixmap:
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    qc = QColor(color)
    pen_w = max(2, int(size * 0.10))

    # Glow
    glow = QPen(QColor(qc.red(), qc.green(), qc.blue(), 50), pen_w + 5,
                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(glow)
    m = size * 0.14
    r = QRectF(m, m, size - m*2, size - m*2)
    gap = 40
    p.drawArc(r, int((90 + gap) * 16), int((360 - gap*2) * 16))

    # Arco principal
    p.setPen(QPen(qc, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(r, int((90 + gap) * 16), int((360 - gap*2) * 16))

    # Línea vertical
    cx = size / 2
    p.drawLine(QPointF(cx, m * 0.5), QPointF(cx, size/2 + pen_w * 0.4))
    p.end()
    return px


def _style_btn(btn: QPushButton, kind: str, focused: bool):
    ac = THEME["accent"]

    if kind == "cancel":
        border = f"2px solid {ac}" if focused else "2px solid rgba(255,255,255,0.08)"
        fg     = "rgba(255,255,255,0.88)" if focused else "rgba(255,255,255,0.40)"
        bg     = "rgba(255,255,255,0.07)" if focused else "transparent"
        btn.setStyleSheet(f"""
            QPushButton {{
                background:{bg}; border:{border}; border-radius:20px;
                color:{fg}; font-size:14px; font-weight:{"700" if focused else "600"};
            }}
            QPushButton:hover {{
                background:rgba(255,255,255,0.10); color:rgba(255,255,255,0.90);
            }}
        """)

    elif kind == "minimize":
        border = f"2px solid {ac}" if focused else "2px solid rgba(255,255,255,0.12)"
        fg     = "rgba(255,255,255,0.90)" if focused else "rgba(255,255,255,0.55)"
        bg     = "rgba(255,255,255,0.08)" if focused else "rgba(255,255,255,0.05)"
        btn.setStyleSheet(f"""
            QPushButton {{
                background:{bg}; border:{border}; border-radius:20px;
                color:{fg}; font-size:14px; font-weight:{"700" if focused else "600"};
            }}
            QPushButton:hover {{
                background:rgba(255,255,255,0.12); color:rgba(255,255,255,0.92);
            }}
        """)

    elif kind == "exit":
        if focused:
            btn.setStyleSheet("""
                QPushButton {
                    background: rgba(210,40,36,1.0);
                    border: 2px solid rgba(235,70,65,0.90);
                    border-radius: 20px;
                    color: #fff;
                    font-size: 14px; font-weight: 700;
                   
                }
                QPushButton:hover { background: rgba(228,55,50,1.0); }
            """)
        else:
            btn.setStyleSheet("""
                QPushButton {
                    background: rgba(200,38,34,0.85);
                    border: 2px solid rgba(210,40,36,0.60);
                    border-radius: 20px;
                    color: rgba(255,255,255,0.90);
                    font-size: 14px; font-weight: 800;
                   
                }
                QPushButton:hover { background: rgba(215,45,40,1.0); color: #fff; }
            """)


class ExitDialog(QWidget):
    confirmed = pyqtSignal()
    cancelled = pyqtSignal()
    minimized = pyqtSignal()

    _FOCUS_CANCEL   = 0
    _FOCUS_MINIMIZE = 1
    _FOCUS_EXIT     = 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self._focused = self._FOCUS_CANCEL
        self._build_ui()
        self.hide()

    def _build_ui(self):
        # Scrim
        self.overlay = QWidget(self)
        self.overlay.setStyleSheet("background: rgba(0,0,0,0);")

        # Tarjeta principal
        self.card = QWidget(self)
        self.card.setFixedSize(488, 318)
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.card.setObjectName("exitCard")
        self.card.setStyleSheet(f"""
            QWidget#exitCard {{
                background: {THEME['bg_panel']};
                border-radius: 24px;
                border: 1px solid rgba(255,255,255,0.10);
            }}
        """)

        root = QVBoxLayout(self.card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Franja de acento arriba ────────────────────────────────────────────
        ac = THEME["accent"]
        strip = QWidget()
        strip.setFixedHeight(3)
        strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        strip.setStyleSheet(f"""
            background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0   transparent,
                stop:0.15 {ac},
                stop:0.85 {ac},
                stop:1   transparent);
            border-radius: 1px;
        """)
        root.addWidget(strip)

        # ── Cuerpo central ─────────────────────────────────────────────────────
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(38, 26, 38, 0)
        body_lay.setSpacing(0)
        body_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        # Ícono
        qac = QColor(ac)
        ic = QWidget()
        ic.setFixedSize(68, 68)
        ic.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ic.setStyleSheet(
            f"background: rgba({qac.red()},{qac.green()},{qac.blue()}, 20);"
            " border-radius: 34px;")
        ic_lay = QVBoxLayout(ic); ic_lay.setContentsMargins(0, 0, 0, 0)
        ic_lbl = QLabel(); ic_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic_lbl.setPixmap(_make_power_icon(40, ac))
        ic_lbl.setStyleSheet("background:transparent;")
        ic_lay.addWidget(ic_lbl)
        body_lay.addWidget(ic, alignment=Qt.AlignmentFlag.AlignHCenter)
        body_lay.addSpacing(14)

        title = QLabel("¿Salir de Manor Arcade?")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            "color:rgba(255,255,255,0.94); font-size:19px; font-weight:700;"
            " background:transparent;")
        body_lay.addWidget(title)
        body_lay.addSpacing(7)

        sub = QLabel("Tu sesión de juego se guardará automáticamente.")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet(
            "color:rgba(255,255,255,0.58); font-size:13px; background:transparent;")
        body_lay.addWidget(sub)
        root.addWidget(body)

        # ── Botones ────────────────────────────────────────────────────────────
        btn_area = QWidget(); btn_area.setStyleSheet("background:transparent;")
        btn_lay = QVBoxLayout(btn_area)
        btn_lay.setContentsMargins(38, 22, 38, 0)
        btn_lay.setSpacing(0)

        row = QHBoxLayout(); row.setSpacing(10)

        self.btn_cancel   = QPushButton("Cancelar")
        self.btn_minimize = QPushButton("Minimizar")
        self.btn_exit     = QPushButton("Salir")

        for btn in (self.btn_cancel, self.btn_minimize, self.btn_exit):
            btn.setFixedHeight(42)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_minimize.clicked.connect(self._minimize)
        self.btn_exit.clicked.connect(self._confirm)

        row.addWidget(self.btn_cancel,   stretch=5)
        row.addWidget(self.btn_minimize, stretch=5)
        row.addWidget(self.btn_exit,     stretch=6)
        btn_lay.addLayout(row)
        root.addWidget(btn_area)

        # ── Hints ──────────────────────────────────────────────────────────────
        hints_area = QWidget(); hints_area.setStyleSheet("background:transparent;")
        h_lay = QHBoxLayout(hints_area)
        h_lay.setContentsMargins(38, 16, 38, 20)
        h_lay.setSpacing(12)
        h_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        for sym, txt in [("← →", "Mover"), ("✕", "Confirmar"), ("○", "Cancelar")]:
            s = QLabel(sym)
            s.setFixedSize(24, 18)
            s.setAlignment(Qt.AlignmentFlag.AlignCenter)
            s.setStyleSheet(
                "background:rgba(255,255,255,0.08); color:rgba(255,255,255,0.72);"
                " border-radius:5px; font-size:12px; font-weight:700;")
            t = QLabel(txt)
            t.setStyleSheet(
                "color:rgba(255,255,255,0.58); font-size:13px; background:transparent;")
            h_lay.addWidget(s); h_lay.addWidget(t)

        root.addWidget(hints_area)

        # Efecto de opacidad para la animación
        self._effect = QGraphicsOpacityEffect()
        self._effect.setOpacity(0.0)
        self.card.setGraphicsEffect(self._effect)

        self._refresh_focus()

    def _refresh_focus(self):
        _style_btn(self.btn_cancel,   "cancel",   self._focused == self._FOCUS_CANCEL)
        _style_btn(self.btn_minimize, "minimize", self._focused == self._FOCUS_MINIMIZE)
        _style_btn(self.btn_exit,     "exit",     self._focused == self._FOCUS_EXIT)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay.setGeometry(0, 0, self.width(), self.height())
        x = (self.width()  - self.card.width())  // 2
        y = (self.height() - self.card.height()) // 2
        self.card.move(x, y)

    def show_dialog(self):
        self._focused = self._FOCUS_CANCEL
        self._refresh_focus()
        self.show()
        self.raise_()
        self.overlay.setStyleSheet("background: rgba(0,0,0,180);")
        anim = QPropertyAnimation(self._effect, b"opacity")
        anim.setDuration(170)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self._anim = anim
        self.btn_cancel.setFocus()

    def hide_dialog(self, callback=None):
        anim = QPropertyAnimation(self._effect, b"opacity")
        anim.setDuration(120)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        if callback:
            anim.finished.connect(callback)
        anim.finished.connect(self.hide)
        anim.finished.connect(lambda: self.overlay.setStyleSheet("background: rgba(0,0,0,0);"))
        anim.start()
        self._anim = anim

    def _cancel(self):
        self.hide_dialog()
        self.cancelled.emit()

    def _confirm(self):
        self.hide_dialog(self.confirmed.emit)

    def _minimize(self):
        self.hide_dialog(self.minimized.emit)

    def keyPressEvent(self, event):
        k = event.key()
        if k in (Qt.Key.Key_Escape, Qt.Key.Key_B):
            self._cancel()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_A):
            self._accept_focused()
        elif k == Qt.Key.Key_M:
            self._minimize()
        elif k == Qt.Key.Key_Left:
            self.handle_gamepad_move("LEFT")
        elif k == Qt.Key.Key_Right:
            self.handle_gamepad_move("RIGHT")

    def _accept_focused(self):
        if self._focused == self._FOCUS_CANCEL:
            self._cancel()
        elif self._focused == self._FOCUS_MINIMIZE:
            self._minimize()
        else:
            self._confirm()

    def handle_gamepad_button(self, button: str):
        if button == "BACK":
            self._cancel()
        elif button == "ACCEPT":
            self._accept_focused()
        elif button == "MENU":
            self._minimize()

    def handle_gamepad_move(self, direction: str):
        if direction == "LEFT" and self._focused > 0:
            self._focused -= 1
            self._refresh_focus()
        elif direction == "RIGHT" and self._focused < 2:
            self._focused += 1
            self._refresh_focus()
