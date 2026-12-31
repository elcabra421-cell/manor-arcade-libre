"""
profile_screen.py — Pantalla de perfil del jugador.
Diseño moderno alineado con el resto de la UI.
Gamepad: Up/Down entre secciones, A=confirmar, B=cerrar/salir selector.
"""
import json
import sys
import os
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QLineEdit, QGridLayout, QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QPainterPath, QPen

from system_carousel import _SIDEBAR_ORDER_DEFAULT
from theme_manager import THEME
import stats_tracker
from virtual_keyboard import VirtualKeyboard


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


PROFILE_FILE = _base_dir() / "data" / "profile.json"

AVATAR_OPTIONS = [
    "🎮", "👾", "🕹️", "🦊", "🐉", "⚔️", "🏆", "🌟",
    "🎯", "💎", "🔥", "🎲", "🦁", "🐺", "🐼", "👻",
    "🤖", "🧙", "🦸", "🥷", "🎸", "🚀", "🌈", "⚡",
]
_COLS = 8


def load_profile() -> dict:
    if PROFILE_FILE.exists():
        try:
            return json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"name": "Jugador", "avatar": "🎮"}


def save_profile(data: dict):
    PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# ─────────────────────────────────────────────────────────────────────────────
#  COMPONENTES
# ─────────────────────────────────────────────────────────────────────────────

class _Card(QWidget):
    def __init__(self, radius=14, parent=None):
        super().__init__(parent)
        self._radius = radius

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),
                            self._radius, self._radius)
        p.fillPath(path, THEME.qcolor("bg_card"))
        p.setPen(QPen(QColor(255, 255, 255, 14), 1))
        p.drawPath(path)
        p.end()


class _AvatarBtn(QPushButton):
    """Botón circular de avatar con estado de foco por mando."""
    def __init__(self, emoji: str, parent=None):
        super().__init__(emoji, parent)
        self._focused = False
        self.setFixedSize(72, 72)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply()

    def set_focused(self, v: bool):
        self._focused = v
        self._apply()

    def _apply(self):
        ac = THEME['accent']
        if self._focused:
            self.setStyleSheet(f"""
                QPushButton {{
                    font-size:36px;
                    background: rgba(255,255,255,0.06);
                    border: 2px solid {ac};
                    border-radius: 36px;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    font-size:36px;
                    background: rgba(255,255,255,0.05);
                    border: 1px solid rgba(255,255,255,0.10);
                    border-radius: 36px;
                }}
                QPushButton:hover {{
                    background: rgba(255,255,255,0.10);
                    border-color: rgba(255,255,255,0.25);
                }}
            """)


class _EmojiCell(QPushButton):
    """Celda del selector de avatar con soporte de foco por mando."""
    def __init__(self, emoji: str, parent=None):
        super().__init__(emoji, parent)
        self._focused = False
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply()

    def set_focused(self, v: bool):
        self._focused = v
        self._apply()

    def _apply(self):
        if self._focused:
            ac = THEME['accent']
            self.setStyleSheet(f"""
                QPushButton {{
                    font-size:20px;
                    background: rgba(255,255,255,0.08);
                    border: 2px solid {ac};
                    border-radius: 10px;
                }}
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    font-size:20px;
                    background: rgba(255,255,255,0.04);
                    border: 1px solid rgba(255,255,255,0.07);
                    border-radius: 10px;
                }
                QPushButton:hover {
                    background: rgba(255,255,255,0.10);
                    border-color: rgba(255,255,255,0.20);
                }
            """)


class _StatMini(_Card):
    """Tarjeta de métrica compacta."""
    def __init__(self, value: str, label: str, parent=None):
        super().__init__(radius=12, parent=parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(70)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(3)

        self._val = QLabel(value)
        self._val.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._val.setStyleSheet(
            f"font-size:20px; font-weight:800; color:{THEME['accent']}; background:transparent;")

        lbl = QLabel(label)
        lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lbl.setStyleSheet(
            "font-size:12px; font-weight:700; "
            "color:rgba(255,255,255,0.58); background:transparent;")

        lay.addWidget(self._val)
        lay.addWidget(lbl)

    def set_value(self, v: str):
        self._val.setText(v)


_SHORT = {name: short for short, _, name in _SIDEBAR_ORDER_DEFAULT}


class _TopRow(QWidget):
    """Fila del top de juegos más jugados."""
    def __init__(self, rank: int, title: str, system: str, time_str: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(44)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(10)

        if rank == 1:
            rank_color = THEME['accent']
        elif rank <= 3:
            rank_color = "rgba(255,255,255,0.65)"
        else:
            rank_color = "rgba(255,255,255,0.25)"

        rank_lbl = QLabel(f"#{rank}")
        rank_lbl.setFixedWidth(24)
        rank_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rank_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        rank_lbl.setStyleSheet(
            f"font-size:13px; font-weight:800; color:{rank_color}; background:transparent;")

        sys_pill = QLabel(_SHORT.get(system, system[:4].upper()))
        sys_pill.setFixedSize(44, 20)
        sys_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sys_pill.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        sys_pill.setStyleSheet(
            f"font-size:12px; font-weight:800; color:{THEME['accent']}; "
            f"background:rgba(255,255,255,0.07); border-radius:9px;")

        title_lbl = QLabel(title)
        title_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        title_lbl.setStyleSheet(
            "font-size:13px; font-weight:600; color:rgba(255,255,255,0.82); background:transparent;")
        title_lbl.setMaximumWidth(240)

        time_lbl = QLabel(time_str)
        time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        time_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        time_lbl.setStyleSheet(
            f"font-size:13px; font-weight:700; color:{THEME['accent']}; background:transparent;")

        lay.addWidget(rank_lbl)
        lay.addWidget(sys_pill)
        lay.addWidget(title_lbl, stretch=1)
        lay.addWidget(time_lbl)


# ─────────────────────────────────────────────────────────────────────────────
#  PANTALLA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

# Secciones de navegación por mando
_SEC_AVATAR  = 0   # botón de avatar
_SEC_NAME    = 1   # campo nombre
_SEC_PICKER  = 2   # grid de avatares (solo cuando está visible)


class ProfileScreen(QWidget):
    close_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._profile     = load_profile()
        self._section     = _SEC_AVATAR
        self._picker_row  = 0
        self._picker_col  = 0
        self._picker_cells: list[_EmojiCell] = []
        self._build_ui()
        self._kb = VirtualKeyboard(self)
        self._kb.text_entered.connect(self._on_kb_text)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(800)
        self._save_timer.timeout.connect(self._save)

    # ─────────────────────────────────────────────────────────────────────────
    #  BUILD UI
    # ─────────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._make_header())

        # Zona scrollable
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background:transparent; border:none; }
            QScrollBar:vertical {
                background:transparent; width:4px; border-radius:2px; margin:4px 2px;
            }
            QScrollBar::handle:vertical {
                background:rgba(255,255,255,0.12); border-radius:2px; min-height:24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
        """)

        content = QWidget()
        content.setStyleSheet("background:transparent;")
        body = QVBoxLayout(content)
        body.setContentsMargins(24, 20, 24, 20)
        body.setSpacing(16)

        # ── Avatar + nombre ───────────────────────────────────────────────────
        body.addWidget(self._section_label("Identidad"))
        id_card = _Card(radius=16)
        id_lay = QHBoxLayout(id_card)
        id_lay.setContentsMargins(20, 18, 20, 18)
        id_lay.setSpacing(20)

        self._avatar_btn = _AvatarBtn(self._profile.get("avatar", "🎮"))
        self._avatar_btn.clicked.connect(self._toggle_picker)
        id_lay.addWidget(self._avatar_btn)

        name_col = QVBoxLayout(); name_col.setSpacing(6)
        hint = QLabel("Pulsa el avatar para cambiarlo")
        hint.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        hint.setStyleSheet(
            "font-size:12px; color:rgba(255,255,255,0.58); background:transparent;")

        self._name_edit = QLineEdit(self._profile.get("name", "Jugador"))
        self._name_edit.setFixedHeight(40)
        self._name_edit.setMaxLength(24)
        self._name_edit.setPlaceholderText("Tu nombre…")
        self._name_edit.setReadOnly(True)
        self._name_edit.setStyleSheet(f"""
            QLineEdit {{
                background: rgba(255,255,255,0.04);
                border: 1px solid rgba(255,255,255,0.09);
                border-radius: 10px;
                color: rgba(255,255,255,0.88);
                font-size:18px; font-weight:700; padding:0 12px;
            }}
        """)
        self._name_edit.textChanged.connect(self._on_name_changed)

        name_col.addWidget(hint)
        name_col.addWidget(self._name_edit)
        id_lay.addLayout(name_col, stretch=1)
        body.addWidget(id_card)

        # ── Selector de avatares (oculto por defecto) ─────────────────────────
        self._picker_wrap = _Card(radius=14)
        picker_body = QVBoxLayout(self._picker_wrap)
        picker_body.setContentsMargins(14, 12, 14, 12)
        picker_body.setSpacing(8)
        picker_body.addWidget(self._section_label("Elegir avatar"))

        grid_w = QWidget(); grid_w.setStyleSheet("background:transparent;")
        grid = QGridLayout(grid_w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)

        for i, emoji in enumerate(AVATAR_OPTIONS):
            cell = _EmojiCell(emoji)
            cell.clicked.connect(lambda _, e=emoji: self._select_avatar(e))
            self._picker_cells.append(cell)
            grid.addWidget(cell, i // _COLS, i % _COLS)

        picker_body.addWidget(grid_w)
        self._picker_wrap.hide()
        body.addWidget(self._picker_wrap)

        # ── Estadísticas ──────────────────────────────────────────────────────
        body.addWidget(self._section_label("Actividad"))
        stats_row = QHBoxLayout(); stats_row.setSpacing(8)
        self._s_total    = _StatMini("—", "Total")
        self._s_today    = _StatMini("—", "Hoy")
        self._s_games    = _StatMini("—", "Juegos")
        self._s_sessions = _StatMini("—", "Sesiones")
        self._s_console  = _StatMini("—", "Consola favorita")
        for w in [self._s_total, self._s_today, self._s_games,
                  self._s_sessions, self._s_console]:
            stats_row.addWidget(w)
        body.addLayout(stats_row)

        # ── Top jugados ───────────────────────────────────────────────────────
        body.addWidget(self._section_label("Más jugados"))
        self._top_card = _Card(radius=14)
        self._top_lay = QVBoxLayout(self._top_card)
        self._top_lay.setContentsMargins(0, 6, 0, 6)
        self._top_lay.setSpacing(0)
        body.addWidget(self._top_card)

        body.addStretch()
        scroll.setWidget(content)
        self._scroll = scroll
        root.addWidget(scroll, stretch=1)
        root.addWidget(self._make_hints())

    def _make_header(self):
        w = QWidget()
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setFixedHeight(78)
        w.setStyleSheet(f"""
            QWidget {{
                background: transparent;
            }}
        """)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(28, 14, 20, 6)
        lay.setSpacing(0)

        col = QVBoxLayout(); col.setSpacing(2)
        t = QLabel("Perfil")
        t.setStyleSheet(
            "font-size:22px; font-weight:700; color:rgba(255,255,255,0.92); "
            " background:transparent;")
        s = QLabel("Identidad y estadísticas del jugador")
        s.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        col.addWidget(t); col.addWidget(s)
        lay.addLayout(col)
        lay.addStretch()

        self._btn_close = QPushButton("Cerrar")
        self._btn_close.setFixedHeight(32)
        self._btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_close.setStyleSheet("""
            QPushButton {
                background: transparent; border: none;
                border-radius: 16px;
                color: rgba(255,255,255,0.72);
                font-size: 13px; font-weight: 600; padding: 0 16px;
            }
            QPushButton:hover {
                background: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.85);
            }
        """)
        self._btn_close.clicked.connect(self.close_requested.emit)
        lay.addWidget(self._btn_close)
        return w

    def _make_hints(self):
        bar = QWidget()
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setFixedHeight(46)
        bar.setStyleSheet(f"""
            QWidget {{
                background: transparent;
            }}
        """)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(28, 0, 28, 0)
        lay.setSpacing(14)
        self._hint_pairs: list[tuple[QLabel,QLabel]] = []
        for _ in range(4):
            sym = QLabel()
            sym.setFixedSize(30, 22)
            sym.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sym.setStyleSheet("""
                background: rgba(255,255,255,0.10);
                color: rgba(255,255,255,0.70);
                border-radius: 5px;
                font-size: 13px; font-weight: 700;
            """)
            txt = QLabel()
            txt.setStyleSheet(
                "color:rgba(255,255,255,0.58); font-size:13px; background:transparent;")
            lay.addWidget(sym); lay.addWidget(txt)
            self._hint_pairs.append((sym, txt))
        lay.addStretch()
        self._hint_bar = bar
        self._refresh_hints()
        return bar

    def _section_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet(
            "color:rgba(255,255,255,0.58); font-size:12px; font-weight:700; "
            " background:transparent; padding:0 2px;")
        return l

    # ─────────────────────────────────────────────────────────────────────────
    #  FOCO
    # ─────────────────────────────────────────────────────────────────────────

    def _refresh_focus(self):
        s = self._section
        self._avatar_btn.set_focused(s == _SEC_AVATAR and not self._picker_wrap.isVisible())

        if s == _SEC_NAME:
            self._name_edit.setStyleSheet(f"""
                QLineEdit {{
                    background: rgba(255,255,255,0.07);
                    border: 1px solid {THEME['accent']};
                    border-radius: 10px;
                    color: rgba(255,255,255,0.92);
                    font-size:18px; font-weight:700; padding:0 12px;
                }}
            """)
        else:
            self._name_edit.setStyleSheet(f"""
                QLineEdit {{
                    background: rgba(255,255,255,0.04);
                    border: 1px solid rgba(255,255,255,0.09);
                    border-radius: 10px;
                    color: rgba(255,255,255,0.88);
                    font-size:18px; font-weight:700; padding:0 12px;
                }}
            """)

        # Celdas del picker
        for i, cell in enumerate(self._picker_cells):
            r, c = i // _COLS, i % _COLS
            cell.set_focused(
                s == _SEC_PICKER and r == self._picker_row and c == self._picker_col)

        self._refresh_hints()

    def _refresh_hints(self):
        if not hasattr(self, "_hint_pairs"):
            return
        picker_open = self._picker_wrap.isVisible()
        if picker_open:
            hints = [("↑↓←→","Navegar"), ("✕","Elegir"), ("○","Cancelar")]
        else:
            hints = [("↑↓","Navegar"), ("✕","Confirmar"), ("○","Cerrar")]
        for i, (sym_l, txt_l) in enumerate(self._hint_pairs):
            if i < len(hints):
                sym_l.setText(hints[i][0])
                sym_l.setFixedSize(50 if "←" in hints[i][0] else 30, 22)
                txt_l.setText(hints[i][1])
                sym_l.show(); txt_l.show()
            else:
                sym_l.hide(); txt_l.hide()

    # ─────────────────────────────────────────────────────────────────────────
    #  GAMEPAD
    # ─────────────────────────────────────────────────────────────────────────

    def handle_gamepad_button(self, button: str):
        if hasattr(self, "_kb") and self._kb.isVisible():
            self._kb.handle_gamepad_button(button); return

        if button in ("BACK", "MENU"):
            if self._picker_wrap.isVisible():
                self._close_picker()
            else:
                self.close_requested.emit()
            return

        if button == "ACCEPT":
            if self._section == _SEC_AVATAR:
                self._toggle_picker()
            elif self._section == _SEC_NAME:
                self._open_kb()
            elif self._section == _SEC_PICKER:
                idx = self._picker_row * _COLS + self._picker_col
                if idx < len(AVATAR_OPTIONS):
                    self._select_avatar(AVATAR_OPTIONS[idx])

    def handle_gamepad_move(self, direction: str):
        if hasattr(self, "_kb") and self._kb.isVisible():
            self._kb.handle_gamepad_move(direction); return

        if self._section == _SEC_PICKER:
            rows = (len(AVATAR_OPTIONS) + _COLS - 1) // _COLS
            if direction == "UP":
                self._picker_row = max(0, self._picker_row - 1)
            elif direction == "DOWN":
                self._picker_row = min(rows - 1, self._picker_row + 1)
            elif direction == "LEFT":
                if self._picker_col > 0:
                    self._picker_col -= 1
                elif self._picker_row > 0:
                    self._picker_row -= 1
                    self._picker_col = _COLS - 1
            elif direction == "RIGHT":
                if self._picker_col < _COLS - 1:
                    self._picker_col += 1
                elif self._picker_row < rows - 1:
                    self._picker_row += 1
                    self._picker_col = 0
            # Scroll para que la celda sea visible
            idx = self._picker_row * _COLS + self._picker_col
            if idx < len(self._picker_cells):
                self._scroll.ensureWidgetVisible(self._picker_cells[idx])
            self._refresh_focus()
            return

        # Navegación entre secciones normales
        if direction == "UP":
            if self._section > _SEC_AVATAR:
                self._section -= 1
                self._refresh_focus()
        elif direction == "DOWN":
            if self._section < _SEC_NAME:
                self._section += 1
                self._refresh_focus()

    # ─────────────────────────────────────────────────────────────────────────
    #  AVATAR PICKER
    # ─────────────────────────────────────────────────────────────────────────

    def _toggle_picker(self):
        if self._picker_wrap.isVisible():
            self._close_picker()
        else:
            self._picker_wrap.show()
            self._section    = _SEC_PICKER
            self._picker_row = 0
            self._picker_col = 0
            self._avatar_btn.set_focused(False)
            self._refresh_focus()

    def _close_picker(self):
        self._picker_wrap.hide()
        self._section = _SEC_AVATAR
        self._refresh_focus()

    def _select_avatar(self, emoji: str):
        self._profile["avatar"] = emoji
        self._avatar_btn.setText(emoji)
        self._close_picker()
        self._save()

    # ─────────────────────────────────────────────────────────────────────────
    #  TECLADO VIRTUAL
    # ─────────────────────────────────────────────────────────────────────────

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "_kb"):
            self._kb.setGeometry(0, 0, self.width(), self.height())

    def _open_kb(self):
        self._kb.setGeometry(0, 0, self.width(), self.height())
        self._kb.open(self._name_edit.text(), "Tu nombre")

    def _on_kb_text(self, text: str):
        self._name_edit.setText(text)

    # ─────────────────────────────────────────────────────────────────────────
    #  DATOS
    # ─────────────────────────────────────────────────────────────────────────

    def _on_name_changed(self, text: str):
        self._profile["name"] = text.strip() or "Jugador"
        self._save_timer.start()

    def _save(self):
        save_profile(self._profile)

    def refresh(self):
        self._profile = load_profile()
        self._avatar_btn.setText(self._profile.get("avatar", "🎮"))
        self._name_edit.blockSignals(True)
        self._name_edit.setText(self._profile.get("name", "Jugador"))
        self._name_edit.blockSignals(False)
        self._close_picker()
        self._section = _SEC_AVATAR
        self._refresh_stats()
        self._refresh_focus()

    def _refresh_stats(self):
        stats = stats_tracker.get_stats()
        self._s_total.set_value(stats_tracker.fmt_time(stats["total_seconds"]))
        self._s_today.set_value(stats_tracker.fmt_time(stats["today_seconds"]))
        self._s_games.set_value(str(stats["unique_games"]))
        self._s_sessions.set_value(str(stats["total_sessions"]))
        self._s_console.set_value(stats.get("favorite_console") or "—")

        # Top jugados
        while self._top_lay.count():
            item = self._top_lay.takeAt(0)
            if item.widget(): item.widget().deleteLater()

        top = stats["most_played"][:5]
        if top:
            for i, entry in enumerate(top):
                row = _TopRow(
                    rank=i + 1,
                    title=entry["title"] or entry["rom"].split("/")[-1],
                    system=entry["system"],
                    time_str=stats_tracker.fmt_time(entry["total_seconds"]),
                )
                self._top_lay.addWidget(row)
                if i < len(top) - 1:
                    sep = QWidget()
                    sep.setFixedHeight(1)
                    sep.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                    sep.setStyleSheet("background:rgba(255,255,255,0.05);")
                    self._top_lay.addWidget(sep)
        else:
            empty = QLabel("Aún no hay sesiones registradas")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            empty.setStyleSheet(
                "font-size:13px; color:rgba(255,255,255,0.58); "
                "padding:20px 0; background:transparent;")
            self._top_lay.addWidget(empty)
