"""
pause_menu.py — Menú lateral, se desliza desde la derecha.
"""
from PyQt6.QtCore import (
    QEasingCurve, QPropertyAnimation, QRect, QRectF, QSize, Qt, QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

import ui_kit
from theme_manager import THEME
from ui_kit import Icon

# (icono, texto, acción) — None = espacio entre grupos
MENU_ITEMS = [
    (Icon.RETURN,       "Volver a los juegos", "resume"),
    None,
    (Icon.PALETTE,      "Personalizar",        "personalize"),
    (Icon.GAME,         "Jugar al azar",       "random"),
    (Icon.PHOTO,        "Descargar portadas",  "scraper"),
    (Icon.PIE_SINGLE,   "Estadísticas",        "stats"),
    (Icon.PEOPLE,       "Perfil",              "profile"),
    None,
    (Icon.VOLUME,       "Sonido",              "sound"),
    (Icon.LIBRARY,      "Ajustes por consola", "console_settings"),
    (Icon.SETTING,      "Ajustes",             "settings"),
    (Icon.UPDATE,       "Novedades",           "updates"),
    None,
    (Icon.POWER_BUTTON, "Salir",               "quit"),
]

PANEL_W         = 360
CONTENT_W       = 920
CONTENT_H_RATIO = 0.86


class ItemButton(QWidget):
    clicked = pyqtSignal()

    def __init__(self, icon: Icon, text: str, action: str):
        super().__init__()
        self.action  = action
        self._icon   = icon
        self._text   = text
        self._active = False
        self._hover  = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(50)

    def set_active(self, v: bool):
        self._active = v
        self.update()

    def setText(self, t: str):
        self._text = t
        self.update()

    def set_icon(self, i: Icon):
        self._icon = i
        self.update()

    def text(self) -> str:
        return self._text

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        danger = self.action == "quit"
        row = QRectF(16, 2, self.width() - 32, self.height() - 4)
        fg = QColor(255, 140, 140) if danger else QColor(255, 255, 255, 215)
        p.setPen(Qt.PenStyle.NoPen)
        if self._active:
            p.setBrush(QColor("#C93C3C") if danger else THEME.qcolor("accent"))
            p.drawRoundedRect(row, 14, 14)
            fg = QColor(255, 255, 255) if danger else THEME.qcolor("on_accent")
        elif self._hover:
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(row, 14, 14)
        self._icon.icon(color=fg).paint(p, QRect(34, (self.height() - 19) // 2, 19, 19))
        f = QFont("Segoe UI")
        f.setPixelSize(15)
        f.setWeight(QFont.Weight.DemiBold if self._active else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(fg)
        p.drawText(QRect(70, 0, self.width() - 90, self.height()),
                   Qt.AlignmentFlag.AlignVCenter, self._text)
        p.end()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        self.clicked.emit()


class _Scrim(QWidget):
    """Oscurece lo que queda detrás del menú."""

    def __init__(self, parent):
        super().__init__(parent)
        self._alpha = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._set)

    def _set(self, v):
        self._alpha = v
        self.update()

    def fade(self, target: float, ms: int):
        self._anim.stop()
        self._anim.setDuration(ms)
        self._anim.setStartValue(float(self._alpha))
        self._anim.setEndValue(float(target))
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, int(165 * self._alpha)))
        p.end()


class PauseMenu(QWidget):
    action = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self._selected   = 0
        self._in_content = False
        self._build_ui()
        self.hide()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.overlay = _Scrim(self)
        self.panel = _PanelWidget(self)

        lay = QVBoxLayout(self.panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self._views = QStackedWidget()
        self._views.setStyleSheet("background: transparent;")
        lay.addWidget(self._views)

        self._build_menu_view()
        self._build_content_view()
        self._select(0)

    def _build_menu_view(self):
        view = QWidget()
        view.setStyleSheet("background: transparent;")
        root = QVBoxLayout(view)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(34, 24, 20, 14)
        title = QLabel("Menú")
        title.setStyleSheet(
            "color:#ffffff; font-size:24px; font-weight:700; background:transparent;")
        head.addWidget(title)
        head.addStretch()
        close_btn = QPushButton()
        close_btn.setIcon(ui_kit.icon(Icon.CLOSE))
        close_btn.setIconSize(QSize(14, 14))
        close_btn.setFixedSize(38, 38)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_btn.setStyleSheet(ui_kit.round_qss(38))
        close_btn.clicked.connect(self.close_menu)
        head.addWidget(close_btn)
        root.addLayout(head)

        self._buttons: list[ItemButton] = []
        for item in MENU_ITEMS:
            if item is None:
                root.addSpacing(16)
                continue
            icon, text, act = item
            btn = ItemButton(icon, text, act)
            btn.clicked.connect(lambda a=act: self._trigger(a))
            self._buttons.append(btn)
            root.addWidget(btn)
        root.addStretch()

        self._views.addWidget(view)

    def _build_content_view(self):
        view = QWidget()
        view.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(view)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        back_bar = QHBoxLayout()
        back_bar.setContentsMargins(16, 12, 16, 8)
        self.btn_content_back = ui_kit.icon_button(Icon.RETURN, "Volver al menú")
        self.btn_content_back.clicked.connect(self.show_menu_view)
        back_bar.addWidget(self.btn_content_back)
        back_bar.addStretch()
        lay.addLayout(back_bar)

        self._content_container = QWidget()
        self._content_container.setStyleSheet("background: transparent;")
        self._content_layout = QVBoxLayout(self._content_container)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._content_container, stretch=1)

        self._views.addWidget(view)
        self._embedded_widget = None

    # ── Posicionamiento ───────────────────────────────────────────────────────

    def _menu_rect(self) -> QRect:
        return QRect(self.width() - PANEL_W, 0, PANEL_W, self.height())

    def _menu_rect_offscreen(self) -> QRect:
        return QRect(self.width(), 0, PANEL_W, self.height())

    def _content_rect(self) -> QRect:
        pw = min(CONTENT_W, self.width() - 64)
        ph = int(self.height() * CONTENT_H_RATIO)
        px = (self.width()  - pw) // 2
        py = (self.height() - ph) // 2
        return QRect(px, py, pw, ph)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay.setGeometry(0, 0, self.width(), self.height())
        if self._in_content:
            self.panel.setGeometry(self._content_rect())
        elif self.isVisible():
            self.panel.setGeometry(self._menu_rect())

    # ── Vistas ────────────────────────────────────────────────────────────────

    def show_content_view(self, widget: QWidget):
        if self._embedded_widget is not None:
            self._content_layout.removeWidget(self._embedded_widget)
            self._embedded_widget.setParent(None)
        if hasattr(widget, "_theme_bg"):
            widget._theme_bg.hide()
        self._content_layout.addWidget(widget)
        self._embedded_widget = widget
        self._in_content = True
        self._views.setCurrentIndex(1)
        self._animate_panel(self._content_rect())

    def show_menu_view(self):
        self._in_content = False
        self._views.setCurrentIndex(0)
        self._animate_panel(self._menu_rect())

    def _animate_panel(self, target: QRect, ms: int = 220, on_end=None):
        if getattr(self, "_geom_anim", None):
            self._geom_anim.stop()
        anim = QPropertyAnimation(self.panel, b"geometry", self)
        anim.setDuration(ms)
        anim.setStartValue(self.panel.geometry())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if on_end:
            anim.finished.connect(on_end)
        anim.start()
        self._geom_anim = anim

    # ── Lógica ────────────────────────────────────────────────────────────────

    def _trigger(self, action: str):
        if action in ("settings", "console_settings", "scraper"):
            self.action.emit(action)
        else:
            self.close_menu()
            self.action.emit(action)

    def _select(self, idx: int):
        for i, btn in enumerate(self._buttons):
            btn.set_active(i == idx)
        self._selected = idx

    def open_menu(self):
        self._in_content = False
        self._select(0)
        self._views.setCurrentIndex(0)
        self.panel.setGeometry(self._menu_rect_offscreen())
        self.show()
        self.raise_()
        self.overlay.fade(1.0, 200)
        self._animate_panel(self._menu_rect())

    def close_menu(self):
        self.overlay.fade(0.0, 180)
        self._animate_panel(self._menu_rect_offscreen(), 180, self.hide)

    show_menu = open_menu
    hide_menu = close_menu

    # ── Gamepad ───────────────────────────────────────────────────────────────

    def navigate(self, direction: str):
        if self._in_content and self._embedded_widget:
            self._embedded_widget.handle_gamepad_move(direction); return
        n = len(self._buttons)
        if direction in ("LEFT", "UP"):
            self._select(max(0, self._selected - 1))
        elif direction in ("RIGHT", "DOWN"):
            self._select(min(n - 1, self._selected + 1))

    def accept(self):
        if self._in_content and self._embedded_widget:
            self._embedded_widget.handle_gamepad_button("ACCEPT")
        else:
            self._trigger(self._buttons[self._selected].action)

    def back(self):
        if self._in_content:
            self._embedded_widget.handle_gamepad_button("BACK")
        else:
            self.close_menu()

    def mousePressEvent(self, event):
        if not self.panel.geometry().contains(event.pos()):
            self.close_menu()
        else:
            super().mousePressEvent(event)


class _PanelWidget(QWidget):
    """Panel del menú: fondo liso con el lado interior redondeado."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        docked = self.geometry().right() >= self.parentWidget().width() - 1
        # Pegado al borde, las esquinas derechas quedan fuera de la pantalla
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, 30 if docked else -0.5, -0.5),
                            26, 26)
        p.fillPath(path, THEME.qcolor("bg_panel"))
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.drawPath(path)
        p.end()
