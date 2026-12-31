"""
stats_screen.py — Pantalla de estadísticas de Manor Arcade.
Diseño moderno alineado con el resto de la UI.
Navegación por mando: Left/Right cambia columna, Up/Down navega filas.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QSizePolicy, QPushButton
)
from PyQt6.QtCore import Qt, pyqtSignal, QRectF
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QPen, QLinearGradient

from theme_manager import THEME
import stats_tracker


# ─────────────────────────────────────────────────────────────────────────────
#  COMPONENTES BASE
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


class _StatCard(_Card):
    """Tarjeta de métrica: número grande + etiqueta."""
    def __init__(self, value: str, label: str, parent=None):
        super().__init__(radius=13, parent=parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(80)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(4)

        self._val_lbl = QLabel(value)
        self._val_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._val_lbl.setStyleSheet(
            f"font-size:22px; font-weight:800; color:{THEME['accent']}; "
            "background:transparent;")
        lay.addWidget(self._val_lbl)

        lbl = QLabel(label)
        lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            "font-size:12px; font-weight:700; "
            "color:rgba(255,255,255,0.58); background:transparent;")
        lay.addWidget(lbl)

    def set_value(self, value: str):
        self._val_lbl.setText(value)


class _GameRow(QWidget):
    """Fila de un juego con soporte de foco de mando."""
    def __init__(self, rank: int, title: str, system: str,
                 total_time: str, play_count: int, parent=None):
        super().__init__(parent)
        self._focused = False
        self.setFixedHeight(50)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(12)

        # Número de ranking
        rank_lbl = QLabel(f"#{rank}")
        rank_lbl.setFixedWidth(26)
        rank_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rank_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if rank == 1:
            color = THEME['accent']
        elif rank <= 3:
            color = "rgba(255,255,255,0.70)"
        else:
            color = "rgba(255,255,255,0.28)"
        rank_lbl.setStyleSheet(
            f"font-size:13px; font-weight:800; color:{color}; background:transparent;")
        lay.addWidget(rank_lbl)

        # Info título + sistema
        info = QVBoxLayout(); info.setSpacing(1)
        t = QLabel(title)
        t.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        t.setStyleSheet(
            "font-size:14px; font-weight:600; color:rgba(255,255,255,0.88); background:transparent;")
        t.setMaximumWidth(300)
        s = QLabel(system)
        s.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        s.setStyleSheet(
            "font-size:12px; font-weight:700; "
            "color:rgba(255,255,255,0.58); background:transparent;")
        info.addWidget(t); info.addWidget(s)
        lay.addLayout(info, stretch=1)

        # Tiempo
        time_lbl = QLabel(total_time)
        time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        time_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        time_lbl.setStyleSheet(
            f"font-size:14px; font-weight:700; color:{THEME['accent']}; background:transparent;")
        lay.addWidget(time_lbl)

        # Veces jugado
        count_lbl = QLabel(f"{play_count}×")
        count_lbl.setFixedWidth(32)
        count_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        count_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        count_lbl.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        lay.addWidget(count_lbl)

    def set_focused(self, v: bool):
        self._focused = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ac = QColor(THEME['accent'])
        r, g, b = ac.red(), ac.green(), ac.blue()
        path = QPainterPath()
        path.addRoundedRect(QRectF(4, 2, self.width()-8, self.height()-4), 9, 9)
        if self._focused:
            p.fillPath(path, QColor(r, g, b, 38))
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(4, 8, 3, self.height()-16), 2, 2)
            p.fillPath(bar, QColor(r, g, b, 220))
        else:
            p.fillPath(path, QColor(255, 255, 255, 6))
        p.end()
        super().paintEvent(e)


class _SessionRow(QWidget):
    """Fila de sesión reciente con soporte de foco."""
    def __init__(self, title: str, system: str,
                 duration: str, date_str: str, parent=None):
        super().__init__(parent)
        self._focused = False
        self.setFixedHeight(50)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 14, 0)
        lay.setSpacing(12)

        # Info título + sistema
        info = QVBoxLayout(); info.setSpacing(1)
        t = QLabel(title)
        t.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        t.setStyleSheet(
            "font-size:14px; font-weight:600; color:rgba(255,255,255,0.85); background:transparent;")
        t.setMaximumWidth(280)
        s = QLabel(system)
        s.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        s.setStyleSheet(
            "font-size:12px; font-weight:700; "
            "color:rgba(255,255,255,0.58); background:transparent;")
        info.addWidget(t); info.addWidget(s)
        lay.addLayout(info, stretch=1)

        # Duración
        dur_lbl = QLabel(duration)
        dur_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        dur_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        dur_lbl.setStyleSheet(
            f"font-size:14px; font-weight:700; color:{THEME['accent']}; background:transparent;")
        lay.addWidget(dur_lbl)

        # Fecha
        date_lbl = QLabel(date_str)
        date_lbl.setFixedWidth(84)
        date_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        date_lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        date_lbl.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        lay.addWidget(date_lbl)

    def set_focused(self, v: bool):
        self._focused = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ac = QColor(THEME['accent'])
        r, g, b = ac.red(), ac.green(), ac.blue()
        path = QPainterPath()
        path.addRoundedRect(QRectF(4, 2, self.width()-8, self.height()-4), 9, 9)
        if self._focused:
            p.fillPath(path, QColor(r, g, b, 38))
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(4, 8, 3, self.height()-16), 2, 2)
            p.fillPath(bar, QColor(r, g, b, 220))
        else:
            p.fillPath(path, QColor(255, 255, 255, 6))
        p.end()
        super().paintEvent(e)


def _make_scroll() -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    sa.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setStyleSheet("""
        QScrollArea { border:none; background:transparent; }
        QScrollBar:vertical {
            background:transparent; width:4px; border-radius:2px; margin:4px 2px;
        }
        QScrollBar::handle:vertical {
            background:rgba(255,255,255,0.12); border-radius:2px; min-height:24px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
    """)
    return sa


# ─────────────────────────────────────────────────────────────────────────────
#  PANTALLA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

class StatsScreen(QWidget):
    """Pantalla de estadísticas embebida en un OverlayPanel."""

    close_requested = pyqtSignal()

    # Secciones de gamepad
    _COL_PLAYED  = 0
    _COL_RECENT  = 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")

        # Estado de navegación por mando
        self._col     = self._COL_PLAYED
        self._row_idx = 0
        self._played_rows:  list[_GameRow]    = []
        self._recent_rows:  list[_SessionRow] = []

        self._build_ui()

    # ─────────────────────────────────────────────────────────────────────────
    #  BUILD UI
    # ─────────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._make_header())

        body = QVBoxLayout()
        body.setContentsMargins(24, 18, 24, 16)
        body.setSpacing(14)

        # ── Tarjetas de métricas ──────────────────────────────────────────────
        cards_row = QHBoxLayout(); cards_row.setSpacing(8)
        self._card_time     = _StatCard("—", "Tiempo total")
        self._card_today    = _StatCard("—", "Hoy")
        self._card_sessions = _StatCard("—", "Sesiones")
        self._card_games    = _StatCard("—", "Juegos únicos")
        self._card_console  = _StatCard("—", "Consola favorita")
        for card in [self._card_time, self._card_today,
                     self._card_sessions, self._card_games, self._card_console]:
            cards_row.addWidget(card)
        body.addLayout(cards_row)

        # ── Divisor ───────────────────────────────────────────────────────────
        div = QWidget()
        div.setFixedHeight(1)
        div.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        div.setStyleSheet("background:rgba(255,255,255,0.06);")
        body.addWidget(div)

        # ── Columnas ──────────────────────────────────────────────────────────
        cols = QHBoxLayout(); cols.setSpacing(20)

        left_col = QVBoxLayout(); left_col.setSpacing(10)
        self._lbl_played = self._section_label("Más jugados")
        left_col.addWidget(self._lbl_played)
        self._played_card = _Card(radius=14)
        self._played_card_lay = QVBoxLayout(self._played_card)
        self._played_card_lay.setContentsMargins(0, 4, 0, 4)
        self._played_card_lay.setSpacing(0)
        self._played_scroll = _make_scroll()
        self._played_inner = QWidget()
        self._played_inner.setStyleSheet("background:transparent;")
        self._played_lay = QVBoxLayout(self._played_inner)
        self._played_lay.setContentsMargins(0, 0, 0, 0)
        self._played_lay.setSpacing(2)
        self._played_scroll.setWidget(self._played_inner)
        self._played_card_lay.addWidget(self._played_scroll)
        left_col.addWidget(self._played_card, stretch=1)

        right_col = QVBoxLayout(); right_col.setSpacing(10)
        self._lbl_recent = self._section_label("Últimas sesiones")
        right_col.addWidget(self._lbl_recent)
        self._recent_card = _Card(radius=14)
        self._recent_card_lay = QVBoxLayout(self._recent_card)
        self._recent_card_lay.setContentsMargins(0, 4, 0, 4)
        self._recent_card_lay.setSpacing(0)
        self._recent_scroll = _make_scroll()
        self._recent_inner = QWidget()
        self._recent_inner.setStyleSheet("background:transparent;")
        self._recent_lay = QVBoxLayout(self._recent_inner)
        self._recent_lay.setContentsMargins(0, 0, 0, 0)
        self._recent_lay.setSpacing(2)
        self._recent_scroll.setWidget(self._recent_inner)
        self._recent_card_lay.addWidget(self._recent_scroll)
        right_col.addWidget(self._recent_card, stretch=1)

        cols.addLayout(left_col, stretch=1)
        cols.addLayout(right_col, stretch=1)
        body.addLayout(cols, stretch=1)

        root.addLayout(body, stretch=1)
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
        t = QLabel("Estadísticas")
        t.setStyleSheet(
            "font-size:22px; font-weight:700; color:rgba(255,255,255,0.92); "
            " background:transparent;")
        s = QLabel("Historial de juego · Manor Arcade")
        s.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        col.addWidget(t); col.addWidget(s)
        lay.addLayout(col)
        lay.addStretch()

        btn = QPushButton("Cerrar")
        btn.setFixedHeight(32)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("""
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
        btn.clicked.connect(self.close_requested)
        lay.addWidget(btn)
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
        for sym, txt in [("↑↓","Navegar filas"), ("← →","Cambiar columna"), ("○","Cerrar")]:
            s = QLabel(sym)
            s.setFixedSize(34, 22)
            s.setAlignment(Qt.AlignmentFlag.AlignCenter)
            s.setStyleSheet("""
                background: rgba(255,255,255,0.10);
                color: rgba(255,255,255,0.70);
                border-radius: 5px;
                font-size: 13px; font-weight: 700;
            """)
            t = QLabel(txt)
            t.setStyleSheet(
                "color:rgba(255,255,255,0.58); font-size:13px; background:transparent;")
            lay.addWidget(s); lay.addWidget(t)
        lay.addStretch()
        self._hint_bar = bar
        return bar

    def _section_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet(
            "color:rgba(255,255,255,0.58); font-size:12px; font-weight:700; "
            " background:transparent; padding:0 2px;")
        return l

    def _col_label_style(self, active: bool) -> str:
        if active:
            return (f"color:{THEME['accent']}; font-size:12px; font-weight:700; "
                    " background:transparent; padding:0 2px;")
        return ("color:rgba(255,255,255,0.58); font-size:12px; font-weight:700; "
                " background:transparent; padding:0 2px;")

    # ─────────────────────────────────────────────────────────────────────────
    #  FOCO DE GAMEPAD
    # ─────────────────────────────────────────────────────────────────────────

    def _current_rows(self) -> list:
        return self._played_rows if self._col == self._COL_PLAYED else self._recent_rows

    def _current_scroll(self) -> QScrollArea:
        return self._played_scroll if self._col == self._COL_PLAYED else self._recent_scroll

    def _refresh_focus(self):
        # Actualizar colores de título de columna
        self._lbl_played.setStyleSheet(
            self._col_label_style(self._col == self._COL_PLAYED))
        self._lbl_recent.setStyleSheet(
            self._col_label_style(self._col == self._COL_RECENT))

        # Quitar foco de todas las filas
        for row in self._played_rows:  row.set_focused(False)
        for row in self._recent_rows:  row.set_focused(False)

        # Aplicar foco a la fila activa
        rows = self._current_rows()
        if rows:
            idx = max(0, min(self._row_idx, len(rows)-1))
            self._row_idx = idx
            rows[idx].set_focused(True)
            self._current_scroll().ensureWidgetVisible(rows[idx])

    # ─────────────────────────────────────────────────────────────────────────
    #  GAMEPAD
    # ─────────────────────────────────────────────────────────────────────────

    def handle_gamepad_button(self, btn: str) -> bool:
        if btn in ("B", "BACK", "SELECT"):
            self.close_requested.emit(); return True
        return False

    def handle_gamepad_move(self, direction: str):
        rows = self._current_rows()
        n = len(rows)

        if direction == "UP":
            if n and self._row_idx > 0:
                self._row_idx -= 1
            self._refresh_focus()

        elif direction == "DOWN":
            if n and self._row_idx < n - 1:
                self._row_idx += 1
            self._refresh_focus()

        elif direction == "LEFT":
            if self._col != self._COL_PLAYED:
                self._col = self._COL_PLAYED
                self._row_idx = 0
                self._refresh_focus()

        elif direction == "RIGHT":
            if self._col != self._COL_RECENT:
                self._col = self._COL_RECENT
                self._row_idx = 0
                self._refresh_focus()

    # ─────────────────────────────────────────────────────────────────────────
    #  CARGA DE DATOS
    # ─────────────────────────────────────────────────────────────────────────

    def refresh(self):
        data = stats_tracker.get_stats()

        # Tarjetas de métricas
        self._card_time.set_value(stats_tracker.fmt_time(data["total_seconds"]))
        self._card_today.set_value(stats_tracker.fmt_time(data["today_seconds"]))
        self._card_sessions.set_value(str(data["total_sessions"]))
        self._card_games.set_value(str(data["unique_games"]))
        self._card_console.set_value(data["favorite_console"] or "—")

        # Lista: más jugados
        self._clear(self._played_lay)
        self._played_rows.clear()
        most = data["most_played"]
        if most:
            for i, g in enumerate(most, 1):
                row = _GameRow(
                    rank=i,
                    title=g["title"] or g["rom"].split("/")[-1],
                    system=g["system"],
                    total_time=stats_tracker.fmt_time(g["total_seconds"]),
                    play_count=g["play_count"],
                )
                self._played_rows.append(row)
                self._played_lay.addWidget(row)
        else:
            self._played_lay.addWidget(self._empty_label("Aún no hay partidas registradas."))
        self._played_lay.addStretch()

        # Lista: sesiones recientes
        self._clear(self._recent_lay)
        self._recent_rows.clear()
        recent = data["recent_sessions"]
        if recent:
            for s in recent:
                row = _SessionRow(
                    title=s["title"] or s["rom"].split("/")[-1],
                    system=s["system"],
                    duration=stats_tracker.fmt_time(s["duration"]),
                    date_str=stats_tracker.fmt_date(s["start"]),
                )
                self._recent_rows.append(row)
                self._recent_lay.addWidget(row)
        else:
            self._recent_lay.addWidget(self._empty_label("Aún no hay sesiones registradas."))
        self._recent_lay.addStretch()

        # Restablecer foco al primer elemento
        self._col = self._COL_PLAYED
        self._row_idx = 0
        self._refresh_focus()

    def _empty_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); padding:28px 0; background:transparent;")
        return l

    def _clear(self, layout: QVBoxLayout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
