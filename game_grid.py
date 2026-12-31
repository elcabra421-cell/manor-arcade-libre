"""
game_grid.py
Cuadrícula virtual de juegos con búsqueda, orden y portadas en segundo plano.
Sólo existen los widgets que caben en pantalla, sin importar cuántos juegos haya.
Las columnas se calculan según el ancho disponible y el tamaño elegido.
"""
import os
import sys
from pathlib import Path

from PyQt6.QtCore import (
    Qt, pyqtSignal, QTimer, pyqtSlot,
    QPropertyAnimation, QEasingCurve, QVariantAnimation
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea, QLabel, QPushButton
)
from qfluentwidgets import SearchLineEdit, ScrollArea as FluentScrollArea

import ui_kit
from favorites_manager import is_favorite
from game_card import GEOM, GameCard, PAD
from image_loader import ImageLoader, get_cached
from theme_manager import THEME
from virtual_keyboard import VirtualKeyboard


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


_GAP   = 22                                  # espacio visible entre portadas
_MIN_W = {"s": 138, "m": 178, "l": 236}      # ancho mínimo por tamaño


# ── Singleton del loader ──────────────────────────────────────────────────────

_image_loader: ImageLoader | None = None

def _get_loader() -> ImageLoader:
    global _image_loader
    if _image_loader is None:
        _image_loader = ImageLoader()
        _image_loader.start()
    return _image_loader


def shutdown_loader():
    """Detiene el hilo de portadas al cerrar la aplicación."""
    if _image_loader is not None:
        _image_loader.stop()


# ── Contenedor con scroll virtual ────────────────────────────────────────────

class VirtualCardContainer(QWidget):
    """Recicla las tarjetas: su altura simula la lista completa para que la
    barra de desplazamiento sea correcta."""
    cover_needed  = pyqtSignal(int, str)   # game_idx, cover_path
    card_clicked  = pyqtSignal(int)        # game_idx
    card_launched = pyqtSignal(str, str)   # rom_path, system_display

    def __init__(self, scroll_area: "QScrollArea", parent=None):
        super().__init__(parent)
        self._scroll         = scroll_area
        self._games: list[dict]            = []
        self._selected_idx: int            = -1
        self._system_folder: str           = ""
        self._system_display: str          = ""
        self._free: list[GameCard]         = []
        self._visible: dict[int, GameCard] = {}   # game_idx → card
        self.cols = 5

        self._grow = QVariantAnimation(self)
        self._grow.setDuration(120)
        self._grow.setStartValue(0.0)
        self._grow.setEndValue(1.0)
        self._grow.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._grow.valueChanged.connect(self._on_grow)

        scroll_area.verticalScrollBar().valueChanged.connect(
            lambda _: self._update_visible())

    # ── API pública ───────────────────────────────────────────────────────────

    @property
    def row_h(self) -> int:
        return GEOM.card_h + _GAP - PAD * 2

    def configure(self, folder: str, display: str):
        self._system_folder  = folder
        self._system_display = display

    def fit_width(self, width: int) -> bool:
        """Ajusta columnas y tamaño de portada al ancho. True si algo cambió."""
        room  = max(200, width - 12)
        min_w = _MIN_W[THEME.pref("card_size")]
        cols  = max(2, (room + _GAP) // (min_w + _GAP))
        cover = (room - _GAP * (cols - 1)) // cols
        titles = THEME.pref("show_titles")
        if (cols, cover, titles) == (self.cols, GEOM.cover_w, GEOM.title_h > 0):
            return False
        self.cols = cols
        GEOM.set(cover, titles)
        return True

    def set_games(self, games: list[dict], selected: int = -1):
        self._release(list(self._visible))
        self._selected_idx = selected
        self._games = games
        rows = -(-len(games) // self.cols)
        self.setFixedHeight(max(1, rows * self.row_h + PAD * 2))
        self._update_visible()

    def set_selected(self, idx: int):
        old, self._selected_idx = self._selected_idx, idx
        if old == idx:
            return
        self._grow.stop()
        if old in self._visible:
            self._visible[old].set_selected(False)
        if idx in self._visible:
            self._visible[idx].set_selected(True)
            self._visible[idx].set_grow(0.0)
            self._grow.start()

    def _on_grow(self, t):
        card = self._visible.get(self._selected_idx)
        if card is not None:
            card.set_grow(t)

    def get_card(self, idx: int) -> "GameCard | None":
        return self._visible.get(idx)

    def logical_y(self, idx: int) -> int:
        return (idx // self.cols) * self.row_h

    def apply_cover(self, idx: int, img):
        card = self._visible.get(idx)
        if card is not None:
            card.set_image(img)

    def refresh_favorites(self):
        for card in self._visible.values():
            card.set_favorite(is_favorite(card.rom_path))

    # ── Ventana visible ───────────────────────────────────────────────────────

    def _release(self, indexes):
        for idx in indexes:
            card = self._visible.pop(idx)
            card.hide()
            self._free.append(card)

    def _update_visible(self):
        if not self._games:
            return
        top = self._scroll.verticalScrollBar().value()
        vh  = self._scroll.viewport().height() or 600
        first = max(0, top // self.row_h - 1) * self.cols
        last  = min(((top + vh) // self.row_h + 2) * self.cols, len(self._games))

        wanted = range(first, last)
        self._release([i for i in self._visible if i not in wanted])
        for idx in wanted:
            if idx not in self._visible:
                self._show(idx)

    def _show(self, idx: int):
        if self._free:
            card = self._free.pop()
        else:
            card = GameCard(self)
            card.clicked.connect(lambda c: self.card_clicked.emit(c.index))
            card.launched.connect(
                lambda c: self.card_launched.emit(c.rom_path, self._system_display))
        game  = self._games[idx]
        cover = game.get("_cover")
        system = self._system_folder
        if system in ("favorites", "recent"):
            system = Path(game["rom"]).parent.name
        card.recycle(idx, game["title"], game["rom"], cover, game.get("subtitle", ""),
                     system, is_favorite(game["rom"]), idx == self._selected_idx)
        card.move((idx % self.cols) * (GEOM.cover_w + _GAP), self.logical_y(idx))
        self._visible[idx] = card

        if cover:
            cached = get_cached(cover, GEOM.spec(self.devicePixelRatioF()))
            if cached is not None:
                card.set_image(cached)
            else:
                self.cover_needed.emit(idx, cover)
        card.show()


# ── Grid principal ────────────────────────────────────────────────────────────

class GameGrid(QWidget):
    """
    Grid de juegos con búsqueda, sort y carga lazy de portadas.
    Internamente usa VirtualCardContainer para mantener solo ~50 QWidget.
    """
    game_selected  = pyqtSignal(object, str)   # card-like, system_display
    game_launched  = pyqtSignal(str, str)       # rom_path, system_display

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        self._all_games: list[dict] = []
        self._filtered:  list[dict] = []
        self._system_display = ""
        self._system_folder  = ""
        self._sort_mode      = "default"
        self._selected_idx   = -1
        self._current_row    = 0
        self._current_col    = 0
        self._metadata_cache: dict = {}

        # Portadas pendientes: rom_path → game_idx
        self._pending_covers: dict[str, int] = {}
        self._image_buffer: list[tuple[str, object]] = []
        self._img_timer = QTimer()
        self._img_timer.setInterval(16)
        self._img_timer.timeout.connect(self._flush_image_buffer)

        loader = _get_loader()
        loader.image_ready.connect(self._buffer_image)

        self._load_timer = QTimer()
        self._load_timer.setSingleShot(True)
        self._load_timer.timeout.connect(self._do_filter)

        self._build_ui()
        THEME.changed.connect(self._on_prefs)
        self._kb = VirtualKeyboard(self)
        self._kb.text_entered.connect(self._on_kb_text)
        self._kb.text_changed.connect(self._on_kb_text)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # ── Cabecera: consola, cantidad y orden ───────────────────────────────
        header = QWidget()
        header.setStyleSheet("background: transparent;")
        row1 = QHBoxLayout(header)
        row1.setContentsMargins(PAD, 2, 6, 6)
        row1.setSpacing(12)

        self.system_title = QLabel("")
        self.system_title.setStyleSheet(
            "color: #ffffff; font-size: 28px; font-weight: 700; background: transparent;")
        self.system_badge = self.system_title      # alias de compatibilidad

        self.count_label = QLabel()
        self.count_label.setStyleSheet(
            f"color: {THEME['text_dim']}; font-size: 14px; background: transparent; "
            "padding-top: 9px;")
        row1.addWidget(self.system_title)
        row1.addWidget(self.count_label)
        row1.addStretch()

        self._sort_container = QWidget()
        self._sort_container.setFixedHeight(40)
        self._sort_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._sort_container.setStyleSheet(
            "background: rgba(255,255,255,0.07); border-radius: 13px;")
        sort_lay = QHBoxLayout(self._sort_container)
        sort_lay.setContentsMargins(4, 4, 4, 4)
        sort_lay.setSpacing(2)
        self._sort_btns: dict[str, QPushButton] = {}
        for mode, label, tip in [("az", "A–Z", "Nombre de la A a la Z"),
                                 ("za", "Z–A", "Nombre de la Z a la A"),
                                 ("played", "Más jugados", "Por tiempo de juego"),
                                 ("fav", "Favoritos", "Favoritos primero"),
                                 ("year", "Año", "Del más nuevo al más viejo")]:
            btn = QPushButton(label)
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda checked=False, m=mode: self._set_sort(m))
            btn.setStyleSheet(self._sort_btn_style(False))
            sort_lay.addWidget(btn)
            self._sort_btns[mode] = btn
        row1.addWidget(self._sort_container)

        # La barra visible está en la cabecera principal; ésta guarda el texto
        self.search_box = SearchLineEdit(self)
        self.search_box.textChanged.connect(self._on_search_changed)
        self.search_box.hide()
        root.addWidget(header)

        # ── Scroll area con contenedor virtual ────────────────────────────────
        self.scroll = FluentScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("FluentScrollArea { background: transparent; border: none; }")
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setStyleSheet("background: transparent;")
        self.scroll.viewport().setAutoFillBackground(False)

        self._vcontainer = VirtualCardContainer(self.scroll)
        self._vcontainer.setStyleSheet("background: transparent;")
        self._vcontainer.cover_needed.connect(self._on_cover_needed)
        self._vcontainer.card_clicked.connect(self._on_card_clicked)
        self._vcontainer.card_launched.connect(self.game_launched)

        self.scroll.setWidget(self._vcontainer)
        root.addWidget(self.scroll, stretch=1)

        # ── Estado vacío ──────────────────────────────────────────────────────
        empty_container = QWidget()
        empty_container.setStyleSheet("background: transparent;")
        empty_lay = QVBoxLayout(empty_container)
        empty_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_lay.setSpacing(12)

        self._empty_icon = QLabel()
        self._empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_icon.setStyleSheet("background: transparent;")

        self.loading_lbl = QLabel("Aún no hay juegos aquí")
        self.loading_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loading_lbl.setStyleSheet(
            "color: #ffffff; font-size: 22px; font-weight: 700; background: transparent;")

        self._empty_hint = QLabel("")
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setWordWrap(True)
        self._empty_hint.setMinimumWidth(780)
        self._empty_hint.setStyleSheet(
            f"color: {THEME['text_secondary']}; font-size: 14px; background: transparent;")

        self._btn_open_folder = QPushButton("Abrir carpeta de juegos")
        self._btn_open_folder.setFixedSize(250, 46)
        self._btn_open_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_open_folder.setStyleSheet(ui_kit.primary_qss())
        self._btn_open_folder.clicked.connect(self._open_rom_folder)
        self._btn_open_folder.hide()

        empty_lay.addWidget(self._empty_icon)
        empty_lay.addWidget(self.loading_lbl)
        empty_lay.addWidget(self._empty_hint, alignment=Qt.AlignmentFlag.AlignCenter)
        empty_lay.addSpacing(8)
        empty_lay.addWidget(self._btn_open_folder, alignment=Qt.AlignmentFlag.AlignCenter)

        self._empty_container = empty_container
        self._empty_container.hide()
        root.addWidget(self._empty_container, stretch=1)

    # ── Helpers de UI ─────────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_kb"):
            self._kb.setGeometry(0, 0, self.width(), self.height())
        QTimer.singleShot(0, self._relayout)

    def _on_prefs(self, diff):
        if "corners" in diff:
            GEOM.set(GEOM.cover_w, GEOM.title_h > 0)
        if diff & {"accent", "tone"}:
            self._vcontainer.update()
            for card in self._vcontainer._visible.values():
                card.update()
        if diff & {"card_size", "show_titles", "corners"}:
            self._relayout(force=True)

    def _relayout(self, force: bool = False):
        """Recalcula columnas al cambiar el ancho o el tamaño de portada."""
        if not self._vcontainer.fit_width(self.scroll.viewport().width()) and not force:
            self._vcontainer._update_visible()
            return
        if not self._filtered:
            return
        idx = self._selected_idx
        _get_loader().cancel_all()
        self._pending_covers.clear()
        self._vcontainer.set_games(self._filtered, idx)
        if idx >= 0:
            self._current_row, self._current_col = divmod(idx, self._vcontainer.cols)
            self._smooth_scroll_to_idx(idx)

    def _open_kb(self):
        self._kb.setGeometry(0, 0, self.width(), self.height())
        self._kb.open(self.search_box.text(), "Buscar juego...")
        try:
            self.search_box.textChanged.disconnect(self._sync_kb_display)
        except TypeError:
            pass
        self.search_box.textChanged.connect(self._sync_kb_display)

    def _sync_kb_display(self, text: str):
        if hasattr(self, "_kb") and self._kb.isVisible():
            self._kb._text = text
            self._kb.display.setText(text)

    def _on_kb_text(self, text: str):
        self.search_box.blockSignals(True)
        self.search_box.setText(text)
        self.search_box.blockSignals(False)
        self._do_filter()

    def open_keyboard(self):
        self._open_kb()

    def _open_rom_folder(self):
        import subprocess
        folder = _base_dir() / "roms" / self._system_folder
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["explorer", str(folder)])

    def set_search_focused(self, focused: bool):
        pass        # la barra visible vive en la cabecera principal

    def _sort_btn_style(self, active: bool) -> str:
        if active:
            return (f"QPushButton {{ background: {THEME['accent']}; border: none; "
                    f"border-radius: 10px; color: {THEME['on_accent']}; "
                    f"font-size: 13px; font-weight: 700; padding: 0 14px; }}")
        return ("QPushButton { background: transparent; border: none; "
                "border-radius: 10px; color: rgba(255,255,255,0.72); "
                "font-size: 13px; font-weight: 600; padding: 0 14px; }"
                "QPushButton:hover { background: rgba(255,255,255,0.08); color: #ffffff; }")

    # ── API pública ───────────────────────────────────────────────────────────

    def load_games(self, games: list[dict], system_folder: str,
                   system_display: str):
        _get_loader().cancel_all()
        self._pending_covers.clear()
        # Limpiar rutas de portada cacheadas en los dicts — scan_games() retorna
        # los mismos objetos (caché por mtime), así que _cover: None se queda
        # pegado y _populate() nunca vuelve a buscar la imagen recién descargada.
        for g in games:
            g.pop("_cover", None)
        self._all_games      = games
        self._system_folder  = system_folder
        self._system_display = system_display
        self.search_box.blockSignals(True)
        self.search_box.clear()
        self.search_box.blockSignals(False)
        self._selected_idx = -1
        self._current_row  = 0
        self._current_col  = 0
        self.system_title.setText(system_display)
        if self._sort_mode != "default":
            self._sort_btns[self._sort_mode].setStyleSheet(self._sort_btn_style(False))
            self._sort_mode = "default"
        self._sort_container.setVisible(
            system_folder not in ("favorites", "recent"))
        try:
            from scraper import load_metadata
            self._metadata_cache = load_metadata()
        except Exception:
            self._metadata_cache = {}
        self._do_filter()

    def has_games(self) -> bool:
        return bool(self._filtered)

    def move(self, direction: str) -> str:
        """Mueve la selección. Devuelve "moved", "left"/"up" si se salió por ese
        borde, o "" si no hay a dónde ir."""
        n, cols, i = len(self._filtered), self._vcontainer.cols, self._selected_idx
        if not n:
            return ""
        i = max(i, 0)
        if direction == "UP":
            if i < cols:
                return "up"
            i -= cols
        elif direction == "DOWN":
            if i // cols == (n - 1) // cols:
                return ""
            i = min(i + cols, n - 1)
        elif direction == "LEFT":
            if i % cols == 0:
                return "left"
            i -= 1
        elif direction == "RIGHT":
            if i == n - 1:
                return ""
            i += 1
        self.select_card(*divmod(i, cols))
        return "moved"

    def select_random(self):
        """Selecciona un juego al azar y lo devuelve (None si no hay)."""
        import random
        if not self._filtered:
            return None
        self.select_card(*divmod(random.randrange(len(self._filtered)),
                                 self._vcontainer.cols))
        return self.get_current_card()

    def clear_selection(self):
        """Quita el resalte al salir de la cuadrícula, sin perder la posición."""
        self._vcontainer.set_selected(-1)

    def get_current_card(self):
        """Devuelve el GameCard del pool si está visible, o un proxy con rom_path."""
        if self._selected_idx < 0 or self._selected_idx >= len(self._filtered):
            return None
        card = self._vcontainer.get_card(self._selected_idx)
        if card is not None:
            return card
        game = self._filtered[self._selected_idx]
        return _Proxy(game)

    def select_card(self, row: int, col: int):
        idx = row * self._vcontainer.cols + col
        if idx >= len(self._filtered):
            return

        self._current_row = row
        self._current_col = col
        self._selected_idx = idx

        self._vcontainer.set_selected(idx)
        self._smooth_scroll_to_idx(idx)

        # Emitir señal con el card del pool (o proxy si offscreen)
        card = self._vcontainer.get_card(idx)
        if card is None:
            game = self._filtered[idx]
            card = _Proxy(game)
        self.game_selected.emit(card, self._system_display)

    def focus_first(self):
        if self._filtered:
            self.select_card(0, 0)

    def focus_current(self):
        """Vuelve al último juego señalado, o al primero."""
        if self._filtered:
            self.select_card(*divmod(max(0, self._selected_idx), self._vcontainer.cols))

    def set_filter(self, text: str):
        self.search_box.setText(text)

    # ── Búsqueda y sort ───────────────────────────────────────────────────────

    def _set_sort(self, mode: str):
        self._sort_mode = "default" if self._sort_mode == mode else mode
        for m, btn in self._sort_btns.items():
            btn.setStyleSheet(self._sort_btn_style(m == self._sort_mode))
        self._do_filter()

    def _on_search_changed(self, text: str):
        self._load_timer.stop()
        self._load_timer.start(200)

    def _do_filter(self):
        query = self.search_box.text().strip().lower()
        if query:
            self._filtered = [
                g for g in self._all_games if query in g["title"].lower()]
        else:
            self._filtered = list(self._all_games)

        if self._sort_mode == "az":
            self._filtered.sort(key=lambda g: g["title"].lower())
        elif self._sort_mode == "za":
            self._filtered.sort(key=lambda g: g["title"].lower(), reverse=True)
        elif self._sort_mode == "played":
            try:
                import stats_tracker as _st
                _play_order = _st.get_play_times()
                self._filtered.sort(
                    key=lambda g: _play_order.get(g["rom"], 0), reverse=True)
            except Exception:
                pass
        elif self._sort_mode == "fav":
            self._filtered.sort(key=lambda g: not is_favorite(g["rom"]))
        elif self._sort_mode == "year":
            def _year_key(g):
                m = self._metadata_cache.get(g["rom"], {})
                try:
                    return int(str(m.get("year", "0") or "0")[:4])
                except (ValueError, TypeError):
                    return 0
            self._filtered.sort(key=_year_key, reverse=True)

        n = len(self._filtered)
        total = len(self._all_games)
        if query:
            self.count_label.setText(f"{n} resultado{'s' if n!=1 else ''} de {total}")
        else:
            self.count_label.setText(f"{total} juego{'s' if total!=1 else ''}")

        if hasattr(self, "_kb") and self._kb.isVisible():
            self._kb.set_result_count(n if query else -1)

        self._populate()

    # ── Población del grid ────────────────────────────────────────────────────

    def _populate(self):
        _get_loader().cancel_all()
        self._pending_covers.clear()
        self._image_buffer.clear()
        self._img_timer.stop()
        self._selected_idx = -1
        self._current_row  = 0
        self._current_col  = 0

        if not self._filtered:
            if self.search_box.text():
                self._empty_icon.setPixmap(ui_kit.icon_pixmap(ui_kit.Icon.SEARCH, 56))
                self.loading_lbl.setText("Sin resultados")
                self._empty_hint.setText(
                    f'No se encontró ningún juego para\n'
                    f'"{self.search_box.text().strip()}"')
                self._btn_open_folder.hide()
            else:
                special = self._system_folder in ("favorites", "recent")
                self._empty_icon.setPixmap(ui_kit.icon_pixmap(
                    ui_kit.Icon.HEART if special else ui_kit.Icon.FOLDER, 56))
                self.loading_lbl.setText("Aún no hay juegos aquí")
                folder_path = str(_base_dir() / "roms" / self._system_folder)
                self._empty_hint.setText(
                    {"favorites": "Marca un juego con el botón ♡ y aparecerá aquí.",
                     "recent": "Los juegos que abras aparecerán aquí."}.get(
                         self._system_folder,
                         f"Copia tus juegos en esta carpeta y pulsa Actualizar:\n{folder_path}"))
                self._btn_open_folder.setVisible(not special)
            self._empty_container.show()
            self.scroll.hide()
            self._vcontainer.set_games([])
            return

        self._empty_container.hide()
        self.scroll.show()

        # Pre-resolver rutas de portada (operación rápida, sin cargar imágenes)
        missing = [g for g in self._filtered if "_cover" not in g]
        if missing:
            folder = _base_dir() / "assets" / "covers" / self._system_folder
            try:
                files = {e.name.lower(): e.path for e in os.scandir(folder)}
            except OSError:
                files = {}
            for game in missing:
                game["_cover"] = self._resolve_cover(game, files)

        self._vcontainer.configure(self._system_folder, self._system_display)
        self._vcontainer.fit_width(self.scroll.viewport().width())
        self.scroll.verticalScrollBar().setValue(0)
        self._vcontainer.set_games(self._filtered)

    def _resolve_cover(self, game: dict, files: dict) -> str | None:
        if game.get("cover"):
            return game["cover"]
        for ext in (".jpg", ".png"):
            found = files.get(f"{game['title']}{ext}".lower())
            if found:
                return found
        c = self._metadata_cache.get(game["rom"], {}).get("cover")
        return c if c and Path(c).exists() else None

    # ── Portadas ──────────────────────────────────────────────────────────────

    def _on_card_clicked(self, idx: int):
        self.select_card(*divmod(idx, self._vcontainer.cols))

    @pyqtSlot(int, str)
    def _on_cover_needed(self, idx: int, cover_path: str):
        """El VirtualCardContainer pide cargar una portada no cacheada."""
        if idx >= len(self._filtered):
            return
        rom = self._filtered[idx]["rom"]
        if rom not in self._pending_covers:
            self._pending_covers[rom] = idx
            _get_loader().enqueue(
                rom, cover_path, GEOM.spec(self.devicePixelRatioF()))

    @pyqtSlot(str, object)
    def _buffer_image(self, rom_key: str, img):
        self._image_buffer.append((rom_key, img))
        if not self._img_timer.isActive():
            self._img_timer.start()

    def _flush_image_buffer(self):
        buf     = self._image_buffer
        applied = 0
        while buf and applied < 15:
            rom_key, img = buf.pop(0)
            applied += 1
            idx = self._pending_covers.pop(rom_key, None)
            if idx is None:
                continue
            try:
                self._vcontainer.apply_cover(idx, img)
            except RuntimeError:
                pass
        if not buf:
            self._img_timer.stop()

    # ── Scroll ────────────────────────────────────────────────────────────────

    def _smooth_scroll_to_idx(self, idx: int):
        sb = self.scroll.verticalScrollBar()
        vh = self.scroll.viewport().height()
        card_y = self._vcontainer.logical_y(idx)
        target = card_y - (vh - GEOM.card_h) // 2
        target = max(sb.minimum(), min(sb.maximum(), target))
        if hasattr(self, "_scroll_anim") and \
                self._scroll_anim.state() == QPropertyAnimation.State.Running:
            self._scroll_anim.stop()
        anim = QPropertyAnimation(sb, b"value")
        anim.setDuration(180)
        anim.setStartValue(sb.value())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self._scroll_anim = anim


# ── Juego seleccionado fuera de pantalla ──────────────────────────────────────

class _Proxy:
    """Lo mínimo que main.py lee de una GameCard."""
    __slots__ = ("rom_path", "title_text", "cover_path")

    def __init__(self, game: dict):
        self.rom_path   = game["rom"]
        self.title_text = game["title"]
        self.cover_path = game.get("_cover")

    def set_selected(self, _):
        pass

    def set_cover(self, path):
        self.cover_path = path
