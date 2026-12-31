"""
system_carousel.py — Barra lateral con las colecciones y consolas.
"""
from PyQt6.QtCore import QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget
from qfluentwidgets import FluentIcon as Icon

from theme_manager import THEME

SIDEBAR_W = 236

# Color de identidad de cada consola
SYSTEM_COLORS = {
    "ps2":       "#3B82F6", "ps1":     "#7C8CF0", "ps3":       "#2563EB",
    "n64":       "#E0453A", "snes":    "#9B5DE5", "nes":       "#E5484D",
    "gamecube":  "#7C5CFC", "wii":     "#5FA8C4", "wiiu":      "#14A9D8",
    "psp":       "#12A594", "gba":     "#A855F7", "nds":       "#F2762E",
    "gb":        "#7FA650", "genesis": "#3E7BFA", "dreamcast": "#F5853F",
    "xbox":      "#3FA34D",
}

# (sigla, carpeta, nombre)
_SIDEBAR_ORDER_DEFAULT = [
    ("",     "favorites", "Favoritos"),
    ("",     "recent",    "Recientes"),
    ("PS2",  "ps2",       "PlayStation 2"),
    ("WII",  "wii",       "Wii"),
    ("PS1",  "ps1",       "PlayStation"),
    ("NDS",  "nds",       "Nintendo DS"),
    ("GBA",  "gba",       "Game Boy Advance"),
    ("PSP",  "psp",       "PSP"),
    ("SNES", "snes",      "Super Nintendo"),
    ("N64",  "n64",       "Nintendo 64"),
    ("GCN",  "gamecube",  "GameCube"),
    ("PS3",  "ps3",       "PlayStation 3"),
    ("XBOX", "xbox",      "Xbox"),
    ("WIIU", "wiiu",      "Wii U"),
    ("DC",   "dreamcast", "Dreamcast"),
    ("GEN",  "genesis",   "Sega Genesis"),
    ("NES",  "nes",       "Nintendo"),
    ("GB",   "gb",        "Game Boy"),
]

COLLECTIONS = ("favorites", "recent")

# (nombre, carpeta) de las consolas, para la pantalla de orden
CONSOLES = [(name, folder) for _, folder, name in _SIDEBAR_ORDER_DEFAULT
            if folder not in COLLECTIONS]


def _get_sidebar_order() -> list:
    """Orden de la barra, respetando el que guardó el usuario."""
    try:
        from settings_screen import load_settings
        saved = load_settings().get("console_order", [])
    except Exception:
        saved = []
    if not saved:
        return _SIDEBAR_ORDER_DEFAULT
    by_key  = {e[1]: e for e in _SIDEBAR_ORDER_DEFAULT}
    fixed   = [by_key[f] for f in COLLECTIONS]
    ordered = [by_key[f] for f in saved if f in by_key and f not in COLLECTIONS]
    rest    = [e for e in _SIDEBAR_ORDER_DEFAULT if e not in fixed and e not in ordered]
    return fixed + ordered + rest


def _font(px: int, weight=QFont.Weight.Normal) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


class _SidebarBtn(QWidget):
    clicked = pyqtSignal()

    def __init__(self, short: str, folder: str, display_name: str, count: int):
        super().__init__()
        self.folder       = folder
        self.display_name = display_name
        self._short       = short
        self._count       = count
        self._selected    = False
        self._focused     = False
        self._hover       = False
        self.setFixedHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def set_selected(self, v: bool):
        self._selected = v
        self.update()

    def set_focused(self, v: bool):
        if v != self._focused:
            self._focused = v
            self.update()

    def update_count(self, count: int):
        if count != self._count:
            self._count = count
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        row = QRectF(10, 2, w - 20, h - 4)

        # Fila: rellena si está elegida; con borde si además la señala el mando
        if self._selected:
            p.setBrush(THEME.qcolor("accent", 46))
            p.setPen(QPen(THEME.qcolor("accent"), 2) if self._focused
                     else Qt.PenStyle.NoPen)
            p.drawRoundedRect(row.adjusted(1, 1, -1, -1), 12, 12)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawRoundedRect(row, 12, 12)

        quiet = self._count == 0 and not self._selected
        p.setOpacity(0.45 if quiet else 1.0)

        # Icono
        box = QRect(18, (h - 30) // 2, 38, 30)
        if self.folder in COLLECTIONS:
            icon = Icon.HEART if self.folder == "favorites" else Icon.HISTORY
            icon.icon(color=THEME.qcolor("accent")).paint(
                p, box.adjusted(9, 5, -9, -5))
        else:
            c = QColor(SYSTEM_COLORS.get(self.folder, "#7A8499"))
            c.setAlpha(255 if self._selected else 190)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(box), 9, 9)
            p.setPen(QColor(255, 255, 255))
            p.setFont(_font(10 if len(self._short) > 3 else 12, QFont.Weight.Bold))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, self._short)

        # Cantidad
        right = w - 22
        if self._count:
            p.setFont(_font(12, QFont.Weight.DemiBold))
            p.setPen(QColor(255, 255, 255, 220 if self._selected else 120))
            text = f"{self._count}"
            tw = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QRect(right - tw, 0, tw, h), Qt.AlignmentFlag.AlignVCenter, text)
            right -= tw + 8

        # Nombre
        p.setFont(_font(14, QFont.Weight.DemiBold if self._selected else QFont.Weight.Normal))
        p.setPen(QColor(255, 255, 255, 255 if self._selected else 205))
        name = p.fontMetrics().elidedText(
            self.display_name, Qt.TextElideMode.ElideRight, right - 68)
        p.drawText(QRect(68, 0, right - 68, h), Qt.AlignmentFlag.AlignVCenter, name)
        p.end()

    def mousePressEvent(self, e):
        self.clicked.emit()


class SystemSidebar(QWidget):
    system_changed = pyqtSignal(str)   # nombre visible de la consola

    def __init__(self, game_counts: dict = None, active_folders: list = None):
        super().__init__()
        counts  = game_counts or {}
        active  = active_folders or []
        hide_empty = THEME.pref("hide_empty")

        self.setFixedWidth(SIDEBAR_W)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"background: {THEME.rgba('bg_panel', 0.88)};")

        self._items: list[_SidebarBtn] = []
        self._current_index = 0

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area = scroll

        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 14, 0, 14)
        lay.setSpacing(2)

        order = _get_sidebar_order()
        for title, group in (
                ("Tu colección", [e for e in order if e[1] in COLLECTIONS]),
                ("Consolas", [e for e in order if e[1] in active and
                              (counts.get(e[1], 0) or not hide_empty)])):
            lbl = QLabel(title)
            lbl.setFixedHeight(30)
            lbl.setStyleSheet(f"color: {THEME['text_dim']}; font-size: 12px; "
                              "font-weight: 600; background: transparent; "
                              "padding-left: 22px;")
            if self._items:
                lay.addSpacing(10)
            lay.addWidget(lbl)
            for short, folder, name in group:
                btn = _SidebarBtn(short, folder, name, counts.get(folder, 0))
                btn.clicked.connect(lambda f=folder: self._select_by_folder(f))
                lay.addWidget(btn)
                self._items.append(btn)
        lay.addStretch()
        scroll.setWidget(inner)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self._items[0].set_selected(True)
        THEME.changed.connect(self._on_prefs)

    def _on_prefs(self, diff):
        if diff & {"accent", "tone"}:
            for item in self._items:
                item.update()

    # ── API pública ───────────────────────────────────────────────────────────

    @property
    def _cards(self):
        return self._items

    def current_folder(self) -> str:
        return self._items[self._current_index].folder

    def current_system(self) -> str:
        return self._items[self._current_index].display_name

    def set_game_count(self, folder: str, count: int):
        for item in self._items:
            if item.folder == folder:
                item.update_count(count)
                break

    def _select(self, idx: int, emit: bool = True):
        if not 0 <= idx < len(self._items):
            return
        old = self._items[self._current_index]
        focused = old._focused
        old.set_selected(False)
        old.set_focused(False)
        self._current_index = idx
        self._items[idx].set_selected(True)
        self._items[idx].set_focused(focused)
        self._scroll_area.ensureWidgetVisible(self._items[idx], 0, 60)
        if emit:
            self.system_changed.emit(self._items[idx].display_name)

    def _select_by_folder(self, folder: str, emit: bool = True):
        for i, item in enumerate(self._items):
            if item.folder == folder and i != self._current_index:
                self._select(i, emit)
                return

    def move_left(self):
        self._select(self._current_index - 1)

    def move_right(self):
        self._select(self._current_index + 1)

    def set_focused(self, focused: bool):
        self._items[self._current_index].set_focused(focused)
