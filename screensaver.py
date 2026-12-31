"""
screensaver.py — Carrusel de portadas a pantalla completa.
Se activa tras inactividad. Cualquier tecla/clic lo cierra.
"""
import random
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPixmap
from PyQt6.QtWidgets import QWidget

from image_loader import compose_cover
from theme_background import blurred
from theme_manager import THEME


def _collect_covers(limit: int = 120) -> list[tuple[str, str, str]]:
    """Devuelve [(cover_path, title, system_display)] de todos los sistemas."""
    from game_scanner import scan_games
    SYSTEMS = [
        ("PlayStation 2", "ps2"), ("PlayStation", "ps1"), ("PlayStation 3", "ps3"),
        ("Nintendo 64", "n64"), ("Super Nintendo", "snes"), ("Nintendo", "nes"),
        ("GameCube", "gamecube"), ("PSP", "psp"), ("Game Boy Advance", "gba"),
        ("Nintendo DS", "nds"), ("Sega Genesis", "genesis"), ("Dreamcast", "dreamcast"),
        ("Xbox", "xbox"), ("Wii", "wii"), ("Wii U", "wiiu"), ("Game Boy", "gb"),
    ]
    try:
        from scraper import load_metadata
        meta_all = load_metadata()
    except Exception:
        meta_all = {}

    entries: list[tuple[str, str, str]] = []
    for display, folder in SYSTEMS:
        games = scan_games(folder)
        for g in games:
            rom = g["rom"]
            cover = None
            # 1. metadatos
            m = meta_all.get(rom, {})
            if m.get("cover") and Path(m["cover"]).exists():
                cover = m["cover"]
            # 2. carpeta estándar
            if not cover:
                for ext in (".jpg", ".png"):
                    p = Path(f"assets/covers/{folder}/{g['title']}{ext}")
                    if p.exists():
                        cover = str(p)
                        break
            if cover:
                entries.append((cover, g["title"], display))

    random.shuffle(entries)
    return entries[:limit]


class ScreensaverOverlay(QWidget):
    """Portadas a pantalla completa. Emite dismissed() cuando el usuario interactúa."""

    dismissed = pyqtSignal()

    _SLIDE_INTERVAL = 7000   # ms entre portadas
    _FADE_DURATION  = 700    # ms del cambio

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._covers: list[tuple[str, str, str]] = []
        self._idx = 0
        self._now: QPixmap | None = None
        self._next: QPixmap | None = None
        self._mix = 0.0

        self._slide_timer = QTimer(self)
        self._slide_timer.setInterval(self._SLIDE_INTERVAL)
        self._slide_timer.timeout.connect(self._next_slide)

        self._fade = QVariantAnimation(self)
        self._fade.setDuration(self._FADE_DURATION)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._fade.valueChanged.connect(self._on_fade)
        self._fade.finished.connect(self._fade_done)

    # ── Dibujo ────────────────────────────────────────────────────────────────

    def _compose(self, path: str, title: str, system: str) -> QPixmap | None:
        """Portada centrada sobre su propio desenfoque, con nombre y consola."""
        w, h = max(1, self.width()), max(1, self.height())
        bg = blurred(path, w, h, 0.45)
        ch = int(h * 0.62)
        cw = int(ch / 1.36)
        cover = compose_cover(path, cw, ch, 22)
        if bg is None or cover is None:
            return None
        px = QPixmap.fromImage(bg)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x, y = (w - cw) // 2, int(h * 0.11)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 14))
        for i in range(12):
            p.drawRoundedRect(QRectF(x - i * 2, y - i * 2 + 10, cw + i * 4, ch + i * 4),
                              22 + i * 2, 22 + i * 2)
        p.drawImage(x, y, cover)

        def text(top, size, weight, color, value):
            f = QFont("Segoe UI")
            f.setPixelSize(size)
            f.setWeight(weight)
            p.setFont(f)
            p.setPen(color)
            line = p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, w - 120)
            p.drawText(QRectF(60, top, w - 120, size * 1.6),
                       Qt.AlignmentFlag.AlignCenter, line)

        text(y + ch + 28, 34, QFont.Weight.Bold, QColor(255, 255, 255), title)
        text(y + ch + 82, 18, QFont.Weight.Normal, THEME.qcolor("accent"), system)
        text(h - 62, 15, QFont.Weight.Normal, QColor(255, 255, 255, 150),
             "Presiona cualquier botón para continuar")
        p.end()
        return px

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        if self._now is not None:
            p.drawPixmap(0, 0, self._now)
        if self._next is not None:
            p.setOpacity(self._mix)
            p.drawPixmap(0, 0, self._next)
        p.end()

    def _on_fade(self, v):
        self._mix = v
        self.update()

    def _fade_done(self):
        self._now, self._next, self._mix = self._next, None, 0.0
        self.update()

    # ── Pase de portadas ──────────────────────────────────────────────────────

    def _next_slide(self):
        for _ in range(len(self._covers)):      # salta imágenes dañadas
            self._idx = (self._idx + 1) % len(self._covers)
            self._next = self._compose(*self._covers[self._idx])
            if self._next is not None:
                self._fade.start()
                return

    def activate(self):
        """Carga portadas y arranca. False si no hay nada que mostrar."""
        self._covers = _collect_covers()
        for i, item in enumerate(self._covers):
            self._now = self._compose(*item)
            if self._now is not None:
                self._idx = i
                break
        else:
            return False
        self._slide_timer.start()
        self.show()
        self.raise_()
        self.setFocus()
        return True

    def deactivate(self):
        self._slide_timer.stop()
        self._fade.stop()
        self._now = self._next = None
        self.hide()

    def _dismiss(self):
        self.deactivate()
        self.dismissed.emit()

    def mousePressEvent(self, event):
        self._dismiss()

    def keyPressEvent(self, event):
        self._dismiss()
