"""
game_card.py — Tarjeta de juego: portada con su título debajo.
"""
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPen, QPixmap,
)
from PyQt6.QtWidgets import QWidget

from theme_manager import THEME

PAD   = 8        # aire alrededor de la portada: ahí crece al seleccionarse
RATIO = 1.36     # alto / ancho de la portada

_SYSTEM_BADGE = {
    "nes":  "NES",  "snes": "SNES", "n64": "N64",  "gamecube": "GCN",
    "wii":  "Wii",  "wiiu": "WiiU", "ps1": "PS1",  "ps2": "PS2", "ps3": "PS3",
    "psp":  "PSP",  "gba":  "GBA",  "nds": "NDS",  "genesis": "GEN",
    "dreamcast": "DC", "gb": "GB",  "xbox": "XBOX",
    "favorites": "FAV", "recent": "REC",
}


class Geometry:
    """Medidas compartidas por todas las tarjetas; las fija la cuadrícula."""

    def __init__(self):
        self.set(186, True)

    def set(self, cover_w: int, titles: bool):
        self.cover_w = cover_w
        self.cover_h = round(cover_w * RATIO)
        self.title_h = 48 if titles else 0
        self.card_w  = cover_w + PAD * 2
        self.card_h  = self.cover_h + self.title_h + PAD * 2
        self.font    = QFont("Segoe UI")
        self.font.setPixelSize(14 if cover_w >= 170 else 13)
        self.font.setWeight(QFont.Weight.DemiBold)
        self.small   = QFont("Segoe UI")
        self.small.setPixelSize(12)
        self._shadow: QPixmap | None = None

    def spec(self, dpr: float) -> tuple:
        return self.cover_w, self.cover_h, THEME.cover_radius, dpr

    def shadow(self) -> QPixmap:
        """Sombra suave común a todas las tarjetas (se dibuja una sola vez)."""
        if self._shadow is None:
            img = QImage(self.card_w, self.cover_h + PAD * 2,
                         QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 16))
            r = THEME.cover_radius
            for i in range(6):
                p.drawRoundedRect(QRectF(PAD - i, PAD - i + 3, self.cover_w + i * 2,
                                         self.cover_h + i * 2 - 1), r + i, r + i)
            p.end()
            self._shadow = QPixmap.fromImage(img)
        return self._shadow


GEOM = Geometry()


class GameCard(QWidget):
    clicked  = pyqtSignal(object)
    launched = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.index      = -1
        self.title_text = ""
        self.rom_path   = ""
        self.cover_path: str | None = None
        self.subtitle   = ""
        self._system    = ""
        self._favorite  = False
        self._selected  = False
        self._hover     = False
        self._grow      = 0.0            # 0-1, animación al seleccionar
        self._pixmap: QPixmap | None = None
        self._lines: list[str] = []
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # ── Contenido ─────────────────────────────────────────────────────────────

    def recycle(self, index: int, title: str, rom_path: str, cover_path: str | None,
                subtitle: str, system: str, favorite: bool, selected: bool):
        self.index      = index
        self.title_text = title
        self.rom_path   = rom_path
        self.cover_path = cover_path
        self.subtitle   = subtitle
        self._system    = system.lower()
        self._favorite  = favorite
        self._selected  = selected
        self._grow      = 1.0 if selected else 0.0
        self._hover     = False
        self._pixmap    = None
        self.setFixedSize(GEOM.card_w, GEOM.card_h)
        self._lines = (_wrap(title, GEOM.font, GEOM.cover_w - 4, 1 if subtitle else 2)
                       if GEOM.title_h else [])

    def set_image(self, img: QImage | None):
        self._pixmap = QPixmap.fromImage(img) if img is not None and not img.isNull() else None
        self.update()

    def set_cover(self, path: str):
        from image_loader import compose_cover
        self.cover_path = path
        self.set_image(compose_cover(path, *GEOM.spec(self.devicePixelRatioF())))

    def set_favorite(self, v: bool):
        if v != self._favorite:
            self._favorite = v
            self.update()

    # ── Estado ────────────────────────────────────────────────────────────────

    def set_selected(self, v: bool):
        self._selected = v
        self._grow = 1.0 if v else 0.0
        self.update()

    def set_grow(self, t: float):
        self._grow = t
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.launched.emit(self)

    # ── Pintura ───────────────────────────────────────────────────────────────

    def paintEvent(self, event):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = THEME.cover_radius
        cover = QRectF(PAD, PAD, GEOM.cover_w, GEOM.cover_h)
        p.drawPixmap(0, 0, GEOM.shadow())

        if self._grow > 0:
            g = 4.0 * self._grow
            cover.adjust(-g, -g, g, g)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if self._pixmap is not None:
            if self._grow > 0:
                p.drawPixmap(cover, self._pixmap, QRectF(self._pixmap.rect()))
            else:
                p.drawPixmap(PAD, PAD, self._pixmap)
        else:
            self._paint_placeholder(p, cover, radius)

        if self._hover and not self._selected:
            p.setPen(QPen(QColor(255, 255, 255, 120), 2))
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(cover.adjusted(1, 1, -1, -1), radius, radius)

        if self._favorite:
            c = QPointF(cover.right() - 18, cover.top() + 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 165))
            p.drawEllipse(c, 13, 13)
            f = QFont("Segoe UI Symbol")
            f.setPixelSize(15)
            p.setFont(f)
            p.setPen(THEME.qcolor("accent"))
            p.drawText(QRectF(c.x() - 13, c.y() - 14, 26, 26),
                       Qt.AlignmentFlag.AlignCenter, "★")

        if self._selected:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(THEME.qcolor("accent", int(255 * max(self._grow, 0.35))), 3))
            p.drawRoundedRect(cover.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)

        if GEOM.title_h:
            y = PAD + GEOM.cover_h + 9
            p.setFont(GEOM.font)
            p.setPen(QColor(255, 255, 255, 255 if self._selected else 205))
            for line in self._lines:
                p.drawText(QRect(PAD + 2, y, GEOM.cover_w, 19),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
                y += 19
            if self.subtitle:
                p.setFont(GEOM.small)
                p.setPen(QColor(255, 255, 255, 135))
                p.drawText(QRect(PAD + 2, y, GEOM.cover_w, 17),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           self.subtitle)
        p.end()

    def _paint_placeholder(self, p: QPainter, r: QRectF, radius: float):
        """Sin portada: una carátula sencilla con el nombre del juego."""
        from system_carousel import SYSTEM_COLORS
        tint = QColor(SYSTEM_COLORS.get(self._system, THEME["accent"]))
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        top = QColor(tint); top.setAlpha(120)
        low = QColor(tint); low.setAlpha(28)
        g.setColorAt(0, top)
        g.setColorAt(1, low)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(THEME.qcolor("bg_card"))
        p.drawRoundedRect(r, radius, radius)
        p.setBrush(g)
        p.drawRoundedRect(r, radius, radius)

        badge = _SYSTEM_BADGE.get(self._system, "")
        if badge and self._system not in ("favorites", "recent"):
            p.setFont(GEOM.small)
            p.setPen(QColor(255, 255, 255, 150))
            p.drawText(r.adjusted(14, 12, -14, 0),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, badge)
        f = QFont(GEOM.font)
        f.setPixelSize(max(16, GEOM.cover_w // 10))
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 225))
        text = "\n".join(_wrap(self.title_text, f, int(r.width()) - 28, 5))
        p.drawText(r.adjusted(14, 14, -14, -14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, text)


def _wrap(text: str, font: QFont, max_w: int, max_lines: int) -> list[str]:
    """Reparte el título en líneas y recorta la última con «…» si no cabe."""
    fm = QFontMetrics(font)
    words, lines = text.split(), []
    while words and len(lines) < max_lines - 1:
        line = words.pop(0)
        while words and fm.horizontalAdvance(f"{line} {words[0]}") <= max_w:
            line += " " + words.pop(0)
        lines.append(line)
    if words:
        lines.append(" ".join(words))
    return [fm.elidedText(l, Qt.TextElideMode.ElideRight, max_w) for l in lines]
