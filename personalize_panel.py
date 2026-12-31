"""
personalize_panel.py — Panel «Personalizar».

Se abre a la derecha y deja a la vista la interfaz, que cambia al momento.
Con mando: ↑↓ cambia de opción, ←→ cambia su valor.
"""
import time
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve, QPropertyAnimation, QRect, QRectF, Qt, QTimer, pyqtSignal,
)
from PyQt6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

import ui_kit
from theme_manager import (
    ACCENTS, BACKGROUNDS, CARD_SIZES, CORNERS, THEME, TONES, _base_dir,
    accent_from_hue, hue_of,
)

PANEL_W = 440


def _font(px: int, weight=QFont.Weight.Normal) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


# ── Controles ─────────────────────────────────────────────────────────────────

class _Row(QWidget):
    """Una opción del panel. Las subclases pintan su control en body()."""
    PAD = 14

    def __init__(self, title: str, height: int):
        super().__init__()
        self._title   = title
        self._focused = False
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_focused(self, v: bool):
        if v != self._focused:
            self._focused = v
            self.update()

    def step(self, delta: int): ...
    def activate(self): ...
    def value_text(self) -> str: return ""

    def body(self) -> QRectF:
        return QRectF(self.PAD, 38, self.width() - self.PAD * 2, self.height() - 50)

    def paint_body(self, p: QPainter): ...

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._focused:
            p.setBrush(QColor(255, 255, 255, 12))
            p.setPen(QPen(THEME.qcolor("accent"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        self.paint_title(p)
        self.paint_body(p)
        p.end()

    def paint_title(self, p: QPainter):
        p.setFont(_font(14, QFont.Weight.DemiBold))
        p.setPen(QColor(255, 255, 255, 235))
        r = QRect(self.PAD, 8, self.width() - self.PAD * 2, 24)
        p.drawText(r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._title)
        if self.value_text():
            p.setFont(_font(13))
            p.setPen(QColor(255, 255, 255, 150))
            p.drawText(r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       self.value_text())


class SwatchRow(_Row):
    """Círculos de color."""
    picked = pyqtSignal(object)

    def __init__(self, title: str, options: list, per_line: int):
        self._opts = options            # [(valor, color | None = rueda, nombre)]
        self._cols = per_line
        lines = -(-len(options) // per_line)
        super().__init__(title, 50 + lines * 52)
        self.value = None

    def set_value(self, v):
        self.value = v
        self.update()

    def _index(self) -> int:
        return next((i for i, o in enumerate(self._opts) if o[0] == self.value), -1)

    def value_text(self) -> str:
        i = self._index()
        return self._opts[i][2] if i >= 0 else ""

    def _cell(self, i: int) -> QRectF:
        b = self.body()
        cw = b.width() / self._cols
        return QRectF(b.x() + (i % self._cols) * cw + (cw - 40) / 2,
                      b.y() + (i // self._cols) * 52 + 4, 40, 40)

    def paint_body(self, p: QPainter):
        cur = self._index()
        for i, (_, color, _name) in enumerate(self._opts):
            r = self._cell(i)
            if i == cur:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255), 2.5))
                p.drawEllipse(r.adjusted(-3, -3, 3, 3))
                r = r.adjusted(3, 3, -3, -3)
            if color is None:
                g = QConicalGradient(r.center(), 0)
                for k in range(7):
                    g.setColorAt(k / 6, QColor(accent_from_hue(k * 60)))
                p.setBrush(g)
            else:
                p.setBrush(QColor(color))
            p.setPen(QPen(QColor(255, 255, 255, 60), 1))
            p.drawEllipse(r)

    def step(self, delta: int):
        i = max(0, min(len(self._opts) - 1, self._index() + delta))
        self.picked.emit(self._opts[i][0])

    def mousePressEvent(self, e):
        for i, o in enumerate(self._opts):
            if self._cell(i).adjusted(-5, -5, 5, 5).contains(e.position()):
                self.picked.emit(o[0])
                return


class SegmentRow(_Row):
    """Opciones en una fila (o cuadrícula de dos columnas si son largas)."""
    picked = pyqtSignal(object)

    def __init__(self, title: str, options: dict, cols: int = 0):
        self._opts = list(options.items())
        self._cols = cols or len(self._opts)
        lines = -(-len(self._opts) // self._cols)
        super().__init__(title, 50 + lines * 44)
        self.value = None

    def set_value(self, v):
        self.value = v
        self.update()

    def _cell(self, i: int) -> QRectF:
        b = self.body()
        cw = (b.width() - 6 * (self._cols - 1)) / self._cols
        return QRectF(b.x() + (i % self._cols) * (cw + 6),
                      b.y() + (i // self._cols) * 44 + 2, cw, 38)

    def paint_body(self, p: QPainter):
        for i, (key, label) in enumerate(self._opts):
            on = key == self.value
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(THEME.qcolor("accent") if on else QColor(255, 255, 255, 18))
            p.drawRoundedRect(self._cell(i), 11, 11)
            p.setFont(_font(13, QFont.Weight.Bold if on else QFont.Weight.Normal))
            p.setPen(THEME.qcolor("on_accent") if on else QColor(255, 255, 255, 215))
            p.drawText(self._cell(i), Qt.AlignmentFlag.AlignCenter, label)

    def step(self, delta: int):
        keys = [k for k, _ in self._opts]
        i = keys.index(self.value) if self.value in keys else 0
        self.picked.emit(keys[max(0, min(len(keys) - 1, i + delta))])

    def mousePressEvent(self, e):
        for i, (key, _) in enumerate(self._opts):
            if self._cell(i).contains(e.position()):
                self.picked.emit(key)
                return


class SliderRow(_Row):
    moved = pyqtSignal(int)

    def __init__(self, title: str, top: int, unit: int, rainbow: bool = False):
        super().__init__(title, 74)
        self._top, self._unit, self._rainbow = top, unit, rainbow
        self.value = 0

    def set_value(self, v: int):
        self.value = v
        self.update()

    def value_text(self) -> str:
        return "" if self._rainbow else f"{self.value} %"

    def paint_body(self, p: QPainter):
        b = self.body()
        y = b.y() + 11
        x = b.x() + 11 + (b.width() - 22) * self.value / self._top
        track = QRectF(b.x(), y - 4, b.width(), 8)
        p.setPen(Qt.PenStyle.NoPen)
        if self._rainbow:
            g = QLinearGradient(track.topLeft(), track.topRight())
            for k in range(13):
                g.setColorAt(k / 12, QColor(accent_from_hue(min(k * 30, 359))))
            p.setBrush(g)
            p.drawRoundedRect(track, 4, 4)
        else:
            p.setBrush(QColor(255, 255, 255, 34))
            p.drawRoundedRect(track, 4, 4)
            p.setBrush(THEME.qcolor("accent"))
            p.drawRoundedRect(QRectF(b.x(), y - 4, x - b.x(), 8), 4, 4)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(x - 10, y - 10, 20, 20))

    def step(self, delta: int):
        self.moved.emit(max(0, min(self._top, self.value + delta * self._unit)))

    def _from_mouse(self, e):
        b = self.body()
        t = (e.position().x() - b.x() - 11) / max(1, b.width() - 22)
        self.moved.emit(round(max(0.0, min(1.0, t)) * self._top))

    mousePressEvent = _from_mouse

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._from_mouse(e)


class ToggleRow(_Row):
    toggled = pyqtSignal(bool)

    def __init__(self, title: str):
        super().__init__(title, 48)
        self.value = False

    def set_value(self, v: bool):
        self.value = v
        self.update()

    def paint_title(self, p: QPainter):
        p.setFont(_font(14))
        p.setPen(QColor(255, 255, 255, 230))
        p.drawText(QRect(self.PAD, 0, self.width() - 80, self.height()),
                   Qt.AlignmentFlag.AlignVCenter, self._title)

    def paint_body(self, p: QPainter):
        r = QRectF(self.width() - self.PAD - 46, (self.height() - 26) / 2, 46, 26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(THEME.qcolor("accent") if self.value else QColor(255, 255, 255, 46))
        p.drawRoundedRect(r, 13, 13)
        p.setBrush(THEME.qcolor("on_accent") if self.value else QColor(255, 255, 255))
        p.drawEllipse(QRectF(r.right() - 23 if self.value else r.x() + 3, r.y() + 3, 20, 20))

    def step(self, delta: int):
        self.toggled.emit(delta > 0)

    def activate(self):
        self.toggled.emit(not self.value)

    def mousePressEvent(self, e):
        self.activate()


class ButtonRow(_Row):
    pressed = pyqtSignal()

    def __init__(self, title: str):
        super().__init__(title, 50)

    def paint_title(self, p: QPainter):
        r = QRectF(self.PAD, 6, self.width() - self.PAD * 2, self.height() - 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 24))
        p.drawRoundedRect(r, 11, 11)
        p.setFont(_font(13, QFont.Weight.DemiBold))
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._title)

    def activate(self):
        self.pressed.emit()

    def mousePressEvent(self, e):
        self.activate()


# ── Imagen propia ─────────────────────────────────────────────────────────────

def import_image(source: str) -> str:
    """Copia la imagen a data/ (reducida) y devuelve su ruta relativa, para que
    siga funcionando aunque se borre la original o se mueva la carpeta."""
    from PIL import Image, ImageOps
    with Image.open(source) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((2560, 2560), Image.LANCZOS)
        rel = f"data/fondo_{int(time.time())}.jpg"
        im.save(_base_dir() / rel, quality=90)
    return rel


# ── Panel ─────────────────────────────────────────────────────────────────────

class PersonalizePanel(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("personalize")
        self.setStyleSheet(f"QWidget#personalize {{ background: {THEME['bg_panel']}; }}")
        self._idx = 0
        self._anim: QPropertyAnimation | None = None

        # El arrastre del color llega muy seguido: se aplica como mucho cada 60 ms
        self._hue_timer = QTimer(self)
        self._hue_timer.setSingleShot(True)
        self._hue_timer.setInterval(60)
        self._hue_timer.timeout.connect(self._apply_hue)

        self._build()
        self._sync()
        THEME.changed.connect(lambda _: self._sync())
        self.hide()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(28, 22, 20, 10)
        title = QLabel("Personalizar")
        title.setStyleSheet("color:#ffffff; font-size:24px; font-weight:700; background:transparent;")
        head.addWidget(title)
        head.addStretch()
        close = QPushButton()
        close.setIcon(ui_kit.icon(ui_kit.Icon.CLOSE))
        close.setFixedSize(38, 38)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.setStyleSheet(ui_kit.round_qss(38))
        close.clicked.connect(self.close_panel)
        head.addWidget(close)
        root.addLayout(head)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollBar:vertical{background:transparent;width:6px;margin:0;}"
            "QScrollBar::handle:vertical{background:rgba(255,255,255,0.22);"
            "border-radius:3px;min-height:40px;}")
        inner = QWidget()
        inner.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(14, 0, 14, 16)
        lay.setSpacing(4)

        self.r_accent = SwatchRow(
            "Color", [(c, c, n) for n, c in ACCENTS] + [("custom", None, "Tu color")], 6)
        self.r_hue   = SliderRow("Elige tu color", 359, 4, rainbow=True)
        self.r_tone  = SwatchRow(
            "Tono", [(k, QColor(c).lighter(210).name(), n) for k, (n, c) in TONES.items()], 7)
        self.r_bg    = SegmentRow("Fondo", BACKGROUNDS, cols=2)
        self.r_image = ButtonRow("Elegir imagen…")
        self.r_dim   = SliderRow("Oscurecer fondo", 100, 5)
        self.r_size  = SegmentRow("Tamaño de portadas", CARD_SIZES)
        self.r_corn  = SegmentRow("Esquinas", CORNERS)
        self.r_det   = ToggleRow("Panel de detalles")
        self.r_tit   = ToggleRow("Títulos bajo las portadas")
        self.r_hint  = ToggleRow("Ayuda de botones")
        self.r_empty = ToggleRow("Ocultar consolas sin juegos")
        self.r_reset = ButtonRow("Restablecer apariencia")
        self._rows = [self.r_accent, self.r_hue, self.r_tone, self.r_bg, self.r_image,
                      self.r_dim, self.r_size, self.r_corn, self.r_det, self.r_tit,
                      self.r_hint, self.r_empty, self.r_reset]
        for r in self._rows:
            lay.addWidget(r)
        lay.addStretch()
        self._scroll.setWidget(inner)
        root.addWidget(self._scroll, stretch=1)

        self.r_accent.picked.connect(self._pick_accent)
        self.r_hue.moved.connect(self._pick_hue)
        self.r_tone.picked.connect(lambda v: THEME.set(tone=v))
        self.r_bg.picked.connect(self._pick_background)
        self.r_image.pressed.connect(self._choose_image)
        self.r_dim.moved.connect(lambda v: THEME.set(dim=v))
        self.r_size.picked.connect(lambda v: THEME.set(card_size=v))
        self.r_corn.picked.connect(lambda v: THEME.set(corners=v))
        for row, name in ((self.r_det, "show_details"), (self.r_tit, "show_titles"),
                          (self.r_hint, "show_hints"), (self.r_empty, "hide_empty")):
            row.toggled.connect(lambda v, n=name: THEME.set(**{n: v}))
        self.r_reset.pressed.connect(THEME.reset)

    # ── Estado → controles ────────────────────────────────────────────────────

    def _sync(self):
        pref = THEME.pref
        preset = pref("accent") in [c for _, c in ACCENTS]
        self.r_accent.set_value(pref("accent") if preset else "custom")
        if not self._hue_timer.isActive():
            self.r_hue.set_value(hue_of(pref("accent")))
        self.r_tone.set_value(pref("tone"))
        self.r_bg.set_value(pref("background"))
        self.r_dim.set_value(pref("dim"))
        self.r_size.set_value(pref("card_size"))
        self.r_corn.set_value(pref("corners"))
        self.r_det.set_value(pref("show_details"))
        self.r_tit.set_value(pref("show_titles"))
        self.r_hint.set_value(pref("show_hints"))
        self.r_empty.set_value(pref("hide_empty"))
        self.r_hue.setVisible(not preset)
        self.r_image.setVisible(pref("background") == "image")
        self.r_dim.setVisible(pref("background") == "cover" or
                              (pref("background") == "image" and bool(pref("image"))))

    # ── Cambios ───────────────────────────────────────────────────────────────

    def _pick_accent(self, v):
        if v == "custom":
            v = accent_from_hue(hue_of(THEME["accent"]))
        THEME.set(accent=v)

    def _pick_hue(self, v: int):
        self.r_hue.set_value(v)
        if not self._hue_timer.isActive():
            self._hue_timer.start()

    def _apply_hue(self):
        THEME.set(accent=accent_from_hue(self.r_hue.value))

    def _pick_background(self, v):
        THEME.set(background=v)

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Elige una imagen de fondo", str(Path.home() / "Pictures"),
            "Imágenes (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not path:
            return
        old = THEME.pref("image")
        try:
            rel = import_image(path)
        except Exception as e:
            print(f"[APARIENCIA] {e}")
            from qfluentwidgets import InfoBar, InfoBarPosition
            InfoBar.error("No se pudo abrir la imagen", "Prueba con otra foto JPG o PNG.",
                          position=InfoBarPosition.BOTTOM, duration=4000, parent=self.window())
            return
        THEME.set(image=rel, background="image")
        THEME.save()
        if old and old != rel and Path(old).name.startswith("fondo_"):
            (_base_dir() / old).unlink(missing_ok=True)

    # ── Abrir / cerrar ────────────────────────────────────────────────────────

    def _rect(self, opened: bool) -> QRect:
        w = self.parentWidget().width()
        return QRect(w - PANEL_W if opened else w, 0, PANEL_W, self.parentWidget().height())

    def fit(self):
        if self.isVisible():
            self.setGeometry(self._rect(True))

    def _slide(self, opened: bool):
        if self._anim:
            self._anim.stop()
        a = QPropertyAnimation(self, b"geometry", self)
        a.setDuration(200)
        a.setStartValue(self.geometry())
        a.setEndValue(self._rect(opened))
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        if not opened:
            a.finished.connect(self.hide)
        a.start()
        self._anim = a

    def open_panel(self):
        self._closing = False
        self.setGeometry(self._rect(False))
        self._scroll.verticalScrollBar().setValue(0)
        self._focus(0)
        self.show()
        self.raise_()
        self._slide(True)

    def close_panel(self):
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        THEME.save()
        self._slide(False)
        self.closed.emit()

    # ── Mando ─────────────────────────────────────────────────────────────────

    def _live(self) -> list[_Row]:
        return [r for r in self._rows if not r.isHidden()]

    def _focus(self, i: int):
        rows = self._live()
        self._idx = max(0, min(len(rows) - 1, i))
        for k, r in enumerate(rows):
            r.set_focused(k == self._idx)
        self._scroll.ensureWidgetVisible(rows[self._idx], 0, 30)

    def handle_gamepad_move(self, direction: str):
        if direction == "UP":
            self._focus(self._idx - 1)
        elif direction == "DOWN":
            self._focus(self._idx + 1)
        else:
            self._live()[self._idx].step(1 if direction == "RIGHT" else -1)

    def handle_gamepad_button(self, button: str):
        if button == "ACCEPT":
            self._live()[self._idx].activate()
        elif button in ("BACK", "MENU"):
            self.close_panel()

    def keyPressEvent(self, e):
        moves = {Qt.Key.Key_Up: "UP", Qt.Key.Key_Down: "DOWN",
                 Qt.Key.Key_Left: "LEFT", Qt.Key.Key_Right: "RIGHT"}
        if e.key() in moves:
            self.handle_gamepad_move(moves[e.key()])
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.handle_gamepad_button("ACCEPT")
        else:
            super().keyPressEvent(e)
