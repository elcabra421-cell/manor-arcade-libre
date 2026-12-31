"""
scraper_ui.py  —  Pantalla de scraping — diseño moderno con navegación por mando.
"""
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar,
    QTextEdit, QPushButton, QLineEdit, QScrollArea, QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSlot, QSettings, QRectF
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QPen, QLinearGradient
from virtual_keyboard import VirtualKeyboard
from scraper import ScraperThread
from theme_manager import THEME
from system_carousel import SYSTEM_COLORS as PLATFORM_COLORS

ALL_SYSTEMS = [
    ("PlayStation 2",    "ps2",      "ps"),
    ("PlayStation",      "ps1",      "ps"),
    ("Nintendo 64",      "n64",      "n"),
    ("Super Nintendo",   "snes",     "n"),
    ("Nintendo",         "nes",      "n"),
    ("GameCube",         "gamecube", "n"),
    ("Wii",              "wii",      "n"),
    ("PSP",              "psp",      "ps"),
    ("Game Boy Advance", "gba",      "n"),
    ("Game Boy",         "gb",       "n"),
    ("Nintendo DS",      "nds",      "n"),
    ("Sega Genesis",     "genesis",  "s"),
    ("Dreamcast",        "dreamcast","s"),
    ("Xbox",             "xbox",     "x"),
    ("PlayStation 3",    "ps3",      "ps"),
    ("Wii U",            "wiiu",     "n"),
]



class _RoundedCard(QWidget):
    """Card con fondo y borde redondeados pintados via QPainter."""
    def __init__(self, radius=14, parent=None):
        super().__init__(parent)
        self._radius = radius

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        p.fillPath(path, THEME.qcolor("bg_card"))
        p.setPen(QPen(QColor(255, 255, 255, 14), 1))
        p.drawPath(path)
        p.end()


class ConsoleToggle(QWidget):
    def __init__(self, name: str, folder: str, parent=None):
        super().__init__(parent)
        self.folder   = folder
        self._checked = True
        self._focused = False
        self._hover   = False
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 14, 0)
        lay.setSpacing(12)

        self._color = PLATFORM_COLORS.get(folder, THEME['accent'])

        self._lbl = QLabel(name)
        self._lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay.addWidget(self._lbl, stretch=1)

        self._check = QLabel()
        self._check.setFixedSize(18, 18)
        self._check.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._check.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay.addWidget(self._check)

        self._refresh()

    def _refresh(self):
        accent = THEME['accent']
        if self._focused:
            txt   = accent
            chk   = "›"
            chk_c = accent
        elif self._checked:
            txt   = "rgba(255,255,255,0.88)"
            chk   = "✓"
            chk_c = self._color
        else:
            txt   = "rgba(255,255,255,0.32)"
            chk   = ""
            chk_c = "transparent"

        self._lbl.setStyleSheet(
            f"color:{txt}; font-size:13px; font-weight:600; background:transparent;")
        self._check.setText(chk)
        self._check.setStyleSheet(
            f"color:{chk_c}; font-size:13px; font-weight:800; background:transparent;")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        ac = QColor(self._color if self._checked else THEME['accent'])
        r, g, b = ac.red(), ac.green(), ac.blue()

        path = QPainterPath()
        path.addRoundedRect(0, 2, w, h - 4, 9, 9)

        if self._focused:
            p.fillPath(path, QColor(r, g, b, 50))
            bar = QPainterPath()
            bar.addRoundedRect(0, 8, 3, h - 16, 2, 2)
            p.fillPath(bar, QColor(r, g, b, 230))
        elif self._checked:
            p.fillPath(path, QColor(r, g, b, 20))
            bar = QPainterPath()
            bar.addRoundedRect(0, 8, 3, h - 16, 2, 2)
            p.fillPath(bar, QColor(r, g, b, 160))
        elif self._hover:
            p.fillPath(path, QColor(255, 255, 255, 10))

        p.end()
        super().paintEvent(event)

    def enterEvent(self, e):
        self._hover = True; self.update()

    def leaveEvent(self, e):
        self._hover = False; self.update()

    def is_checked(self): return self._checked
    def set_checked(self, v): self._checked = v; self._refresh()
    def toggle(self): self._checked = not self._checked; self._refresh()
    def set_focused(self, v): self._focused = v; self._refresh()
    def mousePressEvent(self, e): self.toggle()


class ScraperPage(QWidget):
    from PyQt6.QtCore import pyqtSignal as _sig
    scraping_bg   = _sig(bool)
    scraping_done = _sig()

    def __init__(self, roms_root: Path, on_done_callback):
        super().__init__()
        self.roms_root  = roms_root
        self.on_done    = on_done_callback
        self._thread: ScraperThread | None = None
        self._in_bg     = False
        self._settings = QSettings("ManorArcade", "Scraper")
        self._active   = self._detect_active()
        self._section  = 0
        self._con_idx  = 0

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                           f"stop:0 {THEME['bg_panel']}, stop:1 {THEME['bg_main']});")
        self._build()
        self._load_creds()
        self._kb = VirtualKeyboard(self)
        self._kb.text_entered.connect(self._on_kb_text)
        self._kb_target = None
        self._refresh_focus()

    def _detect_active(self):
        try:
            from game_scanner import scan_games
            return [(n, f, ic) for n, f, ic in ALL_SYSTEMS if scan_games(f)]
        except Exception:
            return ALL_SYSTEMS

    # ─────────────────────────────────────────────────────────────────────────
    #  BUILD UI
    # ─────────────────────────────────────────────────────────────────────────

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._make_header())

        body = QHBoxLayout()
        body.setContentsMargins(28, 20, 28, 14)
        body.setSpacing(24)
        body.addLayout(self._make_left(),  stretch=5)
        body.addWidget(self._make_divider())
        body.addLayout(self._make_right(), stretch=7)
        root.addLayout(body, stretch=1)

        root.addWidget(self._make_hints_bar())

    # ── Header ───────────────────────────────────────────────────────────────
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
        t = QLabel("Portadas y Videos")
        t.setStyleSheet(f"font-size:22px; font-weight:700; color:rgba(255,255,255,0.92);"
                        f" background:transparent;")
        s = QLabel("Descarga desde ScreenScraper.fr")
        s.setStyleSheet(f"font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        col.addWidget(t); col.addWidget(s)
        lay.addLayout(col)
        lay.addStretch()

        self.btn_back = QPushButton("Volver")
        self.btn_back.setFixedHeight(32)
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setStyleSheet("""
            QPushButton {
                background: transparent; border: none;
                border-radius: 16px;
                color: rgba(255,255,255,0.72);
                font-size: 13px; font-weight: 600;
                padding: 0 16px;
            }
            QPushButton:hover {
                background: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.85);
            }
        """)
        self.btn_back.clicked.connect(self._close)
        lay.addWidget(self.btn_back)
        return w

    # ── Panel izquierdo ──────────────────────────────────────────────────────
    def _make_left(self):
        left = QVBoxLayout(); left.setSpacing(14)

        # ── Credenciales ──
        left.addWidget(self._section_label("Cuenta ScreenScraper"))
        cred = self._card()
        cred_lay = QVBoxLayout(cred)
        cred_lay.setContentsMargins(16, 16, 16, 16)
        cred_lay.setSpacing(12)

        cred_lay.addWidget(self._field_label("Usuario"))
        row_u = QHBoxLayout(); row_u.setSpacing(8)
        self._arrow_u = QLabel("›")
        self._arrow_u.setFixedWidth(14)
        self._arrow_u.setStyleSheet(
            f"color:{THEME['accent']}; font-size:13px; font-weight:bold; background:transparent;")
        self.input_user = self._input_field("Tu usuario de screenscraper.fr")
        self.input_user.mousePressEvent = lambda e: self._open_kb(self.input_user, "Usuario")
        self._tip_u = QLabel("✕ escribir")
        self._tip_u.setStyleSheet(
            f"font-size:12px; color:{THEME['accent']}; background:transparent;")
        row_u.addWidget(self._arrow_u)
        row_u.addWidget(self.input_user, stretch=1)
        row_u.addWidget(self._tip_u)
        cred_lay.addLayout(row_u)

        cred_lay.addWidget(self._field_label("Contraseña"))
        row_p = QHBoxLayout(); row_p.setSpacing(8)
        self._arrow_p = QLabel("›")
        self._arrow_p.setFixedWidth(14)
        self._arrow_p.setStyleSheet(
            f"color:{THEME['accent']}; font-size:13px; font-weight:bold; background:transparent;")
        self.input_pass = self._input_field("Contraseña", password=True)
        self.input_pass.mousePressEvent = lambda e: self._open_kb(self.input_pass, "Contraseña")
        self._tip_p = QLabel("✕ escribir")
        self._tip_p.setStyleSheet(
            f"font-size:12px; color:{THEME['accent']}; background:transparent;")
        row_p.addWidget(self._arrow_p)
        row_p.addWidget(self.input_pass, stretch=1)
        row_p.addWidget(self._tip_p)
        cred_lay.addLayout(row_p)

        link = QLabel(f'<a href="https://www.screenscraper.fr/index.php?action=register" '
                      f'style="color:{THEME["accent"]}; text-decoration:none;">'
                      f'→ Crear cuenta gratis</a>')
        link.setOpenExternalLinks(True)
        link.setStyleSheet("background:transparent; font-size:13px;")
        cred_lay.addWidget(link)
        left.addWidget(cred)

        # ── Consolas ──
        con_header = QHBoxLayout(); con_header.setSpacing(8)
        con_header.addWidget(
            self._section_label(f"Consolas ({len(self._active)})"))
        con_header.addStretch()

        btn_all = QPushButton("Todas")
        btn_all.setFixedSize(56, 24)
        btn_all.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_all.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: 1px solid rgba(255,255,255,0.12);
                border-radius: 12px;
                color: rgba(255,255,255,0.72);
                font-size: 13px; font-weight: 600;
            }}
            QPushButton:hover {{
                background: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.85);
                border-color: rgba(255,255,255,0.25);
            }}
        """)
        btn_all.clicked.connect(lambda: [t.set_checked(True) for t in self._toggles])
        con_header.addWidget(btn_all)
        left.addLayout(con_header)

        self._toggles: list[ConsoleToggle] = []

        con_card = self._card()
        con_card_lay = QVBoxLayout(con_card)
        con_card_lay.setContentsMargins(8, 8, 8, 8)
        con_card_lay.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background:transparent; border:none;")
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        con_w = QWidget(); con_w.setStyleSheet("background:transparent;")
        con_lay = QVBoxLayout(con_w)
        con_lay.setSpacing(2)
        con_lay.setContentsMargins(0, 0, 4, 0)
        for name, folder, _ in self._active:
            tog = ConsoleToggle(name, folder)
            self._toggles.append(tog)
            con_lay.addWidget(tog)
        con_lay.addStretch()
        scroll.setWidget(con_w)
        self._con_scroll = scroll
        con_card_lay.addWidget(scroll)
        left.addWidget(con_card, stretch=1)

        # ── Botones ──
        self.btn_start = QPushButton("Descargar portadas")
        self.btn_start.setFixedHeight(44)
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.clicked.connect(self._start)
        left.addWidget(self.btn_start)

        self.btn_stop = QPushButton("Detener")
        self.btn_stop.setFixedHeight(34)
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        left.addWidget(self.btn_stop)

        self._apply_btn_style(self.btn_start, focused=False)
        self._style_stop_btn(focused=False)
        return left

    # ── Divider ──────────────────────────────────────────────────────────────
    def _make_divider(self):
        d = QWidget()
        d.setFixedWidth(1)
        d.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        d.setStyleSheet("background: rgba(255,255,255,0.06);")
        return d

    # ── Panel derecho ────────────────────────────────────────────────────────
    def _make_right(self):
        right = QVBoxLayout(); right.setSpacing(12)

        # Progreso
        right.addWidget(self._section_label("Progreso"))
        prog = self._card()
        prog_lay = QVBoxLayout(prog)
        prog_lay.setContentsMargins(18, 16, 18, 16)
        prog_lay.setSpacing(10)

        top_row = QHBoxLayout()
        self.lbl_status = QLabel("Listo para iniciar")
        self.lbl_status.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.60); background:transparent;")
        top_row.addWidget(self.lbl_status)
        top_row.addStretch()
        self.lbl_pct = QLabel("0%")
        self.lbl_pct.setStyleSheet(
            f"font-size:14px; font-weight:800; color:{THEME['accent']}; background:transparent;")
        top_row.addWidget(self.lbl_pct)
        prog_lay.addLayout(top_row)

        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setFixedHeight(5)
        self.prog_bar.setTextVisible(False)
        self.prog_bar.setStyleSheet(f"""
            QProgressBar {{
                background: rgba(255,255,255,0.07);
                border: none; border-radius: 3px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 rgba(180,140,10,1), stop:1 {THEME['accent']});
                border-radius: 3px;
            }}
        """)
        prog_lay.addWidget(self.prog_bar)

        self.lbl_game = QLabel(" ")
        self.lbl_game.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        self.lbl_game.setWordWrap(True)
        prog_lay.addWidget(self.lbl_game)
        right.addWidget(prog)

        # Stats
        stats = QHBoxLayout(); stats.setSpacing(8)
        self._stat_found  = self._stat_card("Encontrados", "0")
        self._stat_covers = self._stat_card("Portadas",    "0")
        self._stat_videos = self._stat_card("Videos",      "0")
        self._stat_miss   = self._stat_card("Sin datos",   "0")
        for w in [self._stat_found, self._stat_covers,
                  self._stat_videos, self._stat_miss]:
            stats.addWidget(w)
        right.addLayout(stats)

        # Log
        right.addWidget(self._section_label("Registro"))
        log_card = self._card()
        log_card_lay = QVBoxLayout(log_card)
        log_card_lay.setContentsMargins(0, 0, 0, 0)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFrameShape(QFrame.Shape.NoFrame)
        self.log_text.setStyleSheet(f"""
            QTextEdit {{
                background: transparent;
                color: rgba(255,255,255,0.72);
                border: none; border-radius: 14px;
                font-family: 'Consolas','Courier New', monospace;
                font-size: 12px; padding: 14px;
                selection-background-color: {THEME['accent']};
                line-height: 160%;
            }}
        """)
        log_card_lay.addWidget(self.log_text)
        right.addWidget(log_card, stretch=1)
        return right

    # ── Hints bar ────────────────────────────────────────────────────────────
    def _make_hints_bar(self):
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
        lay.setSpacing(16)

        self._hint_pairs: list[tuple[QLabel,QLabel]] = []
        for _ in range(5):
            sym = QLabel()
            sym.setFixedSize(30, 22)
            sym.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sym.setStyleSheet(f"""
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
        return bar

    # ── Widget helpers ────────────────────────────────────────────────────────
    def _card(self):
        return _RoundedCard(radius=14)

    def _stat_card(self, label: str, value: str):
        w = _RoundedCard(radius=12)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(3)
        val_lbl = QLabel(value)
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        val_lbl.setStyleSheet(
            f"font-size:22px; font-weight:800; color:{THEME['accent']}; "
            f"background:transparent;")
        lbl = QLabel(label)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet(
            "font-size:12px; font-weight:600; "
            "color:rgba(255,255,255,0.58); background:transparent;")
        lay.addWidget(val_lbl); lay.addWidget(lbl)
        w._val = val_lbl
        return w

    def _section_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet("""
            color: rgba(255,255,255,0.58);
            font-size: 12px; font-weight: 700;
           
            background: transparent;
            padding: 0 2px;
        """)
        return l

    def _field_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet(
            "font-size:13px; font-weight:600; color:rgba(255,255,255,0.72); "
            "background:transparent;")
        return l

    def _input_field(self, placeholder: str, password: bool = False) -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(placeholder)
        if password:
            w.setEchoMode(QLineEdit.EchoMode.Password)
        w.setFixedHeight(36)
        w.setStyleSheet(f"""
            QLineEdit {{
                background: rgba(255,255,255,0.04);
                border: 1px solid rgba(255,255,255,0.09);
                border-radius: 10px;
                color: rgba(255,255,255,0.88);
                font-size: 14px; padding: 0 12px;
            }}
            QLineEdit:focus {{
                border-color: {THEME['accent']};
                background: rgba(255,255,255,0.06);
            }}
        """)
        return w

    def _secondary_btn(self, text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; border: none;
                border-radius: 10px;
                color: rgba(255,255,255,0.72);
                font-size: 13px; font-weight: 600; padding: 6px 14px;
            }}
            QPushButton:hover {{
                background: rgba(255,255,255,0.07);
                color: rgba(255,255,255,0.80);
            }}
            QPushButton:disabled {{ color: rgba(255,255,255,0.18); }}
        """)
        return btn

    def _style_stop_btn(self, focused: bool):
        if focused:
            self.btn_stop.setStyleSheet("""
                QPushButton {
                    background: rgba(220,50,50,0.22);
                    border: 1px solid rgba(255,80,80,0.40);
                    border-radius: 17px;
                    color: rgba(255,100,100,0.95);
                    font-size: 13px; font-weight: 700; padding: 0 18px;
                }
                QPushButton:disabled { color: rgba(255,255,255,0.18); }
            """)
        else:
            self.btn_stop.setStyleSheet("""
                QPushButton {
                    background: transparent; border: none;
                    border-radius: 17px;
                    color: rgba(255,255,255,0.58);
                    font-size: 13px; font-weight: 600; padding: 0 18px;
                }
                QPushButton:hover {
                    background: rgba(220,50,50,0.15);
                    color: rgba(255,100,100,0.85);
                }
                QPushButton:disabled { color: rgba(255,255,255,0.15); }
            """)

    def _apply_btn_style(self, btn: QPushButton, focused: bool):
        if focused:
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: {THEME['accent']};
                    border: 2px solid rgba(255,255,255,0.70);
                    border-radius: 22px; color:{THEME['on_accent']};
                    font-size: 14px; font-weight: 700;
                   
                }}
                QPushButton:disabled {{
                    background: rgba(255,255,255,0.07); border: none;
                    color: rgba(255,255,255,0.25);
                }}
            """)
        else:
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: {THEME['accent']};
                    border: none; border-radius: 22px; color:{THEME['on_accent']};
                    font-size: 14px; font-weight: 700;
                   
                }}
                QPushButton:hover {{ background: {THEME['accent_hover']}; }}
                QPushButton:disabled {{
                    background: rgba(255,255,255,0.07);
                    color: rgba(255,255,255,0.25);
                }}
            """)

    # ─────────────────────────────────────────────────────────────────────────
    #  NAVEGACIÓN
    # ─────────────────────────────────────────────────────────────────────────

    def _refresh_focus(self):
        s = self._section

        for inp, arrow, tip, active in [
            (self.input_user, self._arrow_u, self._tip_u, s == 0),
            (self.input_pass, self._arrow_p, self._tip_p, s == 1),
        ]:
            arrow.setText("›" if active else "")
            tip.setVisible(active)
            bg     = "rgba(255,255,255,0.08)" if active else "rgba(255,255,255,0.04)"
            border = THEME['accent'] if active else "rgba(255,255,255,0.09)"
            inp.setStyleSheet(f"""
                QLineEdit {{
                    background: {bg}; border: 1px solid {border};
                    border-radius: 10px; color: rgba(255,255,255,0.88);
                    font-size: 14px; padding: 0 12px;
                }}
            """)

        for i, t in enumerate(self._toggles):
            t.set_focused(s == 2 and i == self._con_idx)
        if s == 2 and self._toggles:
            self._con_scroll.ensureWidgetVisible(self._toggles[self._con_idx])

        self._apply_btn_style(self.btn_start, focused=(s == 3))
        self._style_stop_btn(focused=(s == 4))

        if s == 5:
            self.btn_back.setStyleSheet(f"""
                QPushButton {{
                    background: rgba(255,255,255,0.08); border: none;
                    border-radius: 16px;
                    color: rgba(255,255,255,0.85);
                    font-size: 13px; font-weight: 600; padding: 0 16px;
                }}
            """)
        else:
            self.btn_back.setStyleSheet("""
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

        hints_map = {
            0: [("↑↓","Cambiar campo"), ("✕","Escribir"),              ("○","Volver")],
            1: [("↑↓","Cambiar campo"), ("✕","Escribir"),              ("○","Volver")],
            2: [("↑↓","Navegar"),       ("✕","Activar/Desactivar"),    ("□","Sel. todo"), ("○","Volver")],
            3: [("↑↓","Navegar"),       ("✕","Descargar")],
            4: [("↑↓","Navegar"),       ("✕","Detener")],
            5: [("↑↓","Navegar"),       ("✕","Volver al menú")],
        }
        hints = hints_map.get(s, [])
        for i, (sym_lbl, txt_lbl) in enumerate(self._hint_pairs):
            if i < len(hints):
                sym_lbl.setText(hints[i][0]); txt_lbl.setText(hints[i][1])
                sym_lbl.show(); txt_lbl.show()
            else:
                sym_lbl.hide(); txt_lbl.hide()

    def handle_gamepad_button(self, button: str):
        if hasattr(self, "_kb") and self._kb.isVisible():
            self._kb.handle_gamepad_button(button); return
        s = self._section
        if button == "BACK":
            self._close()
        elif button == "MENU":
            [t.set_checked(True) for t in self._toggles]
        elif button == "ACCEPT":
            if s == 0: self._open_kb(self.input_user, "Usuario")
            elif s == 1: self._open_kb(self.input_pass, "Contraseña")
            elif s == 2 and self._toggles:
                self._toggles[self._con_idx].toggle()
                self._refresh_focus()
            elif s == 3 and self.btn_start.isEnabled(): self._start()
            elif s == 4 and self.btn_stop.isEnabled():  self._stop()
            elif s == 5: self._close()

    def handle_gamepad_move(self, direction: str):
        if hasattr(self, "_kb") and self._kb.isVisible():
            self._kb.handle_gamepad_move(direction); return
        n = len(self._toggles)
        if direction == "DOWN":
            if self._section == 2:
                if self._con_idx < n - 1: self._con_idx += 1
                else: self._section = 3
            elif self._section < 5: self._section += 1
        elif direction == "UP":
            if self._section == 2:
                if self._con_idx > 0: self._con_idx -= 1
                else: self._section = 1
            elif self._section > 0:
                self._section -= 1
                if self._section == 2: self._con_idx = max(0, n - 1)
        self._refresh_focus()

    # ─────────────────────────────────────────────────────────────────────────
    #  TECLADO VIRTUAL
    # ─────────────────────────────────────────────────────────────────────────

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "_kb"):
            self._kb.setGeometry(0, 0, self.width(), self.height())

    def _open_kb(self, target, placeholder=""):
        self._kb_target = target
        self._kb.setGeometry(0, 0, self.width(), self.height())
        self._kb.open(target.text(), placeholder)

    def _on_kb_text(self, text: str):
        if self._kb_target:
            self._kb_target.setText(text)
            self._kb_target = None

    # ─────────────────────────────────────────────────────────────────────────
    #  CREDENCIALES
    # ─────────────────────────────────────────────────────────────────────────

    def _load_creds(self):
        self.input_user.setText(self._settings.value("ss_user", ""))
        self.input_pass.setText(self._settings.value("ss_pass", ""))

    def _save_creds(self):
        self._settings.setValue("ss_user", self.input_user.text().strip())
        self._settings.setValue("ss_pass", self.input_pass.text().strip())

    # ─────────────────────────────────────────────────────────────────────────
    #  SCRAPING
    # ─────────────────────────────────────────────────────────────────────────

    def _start(self):
        user = self.input_user.text().strip()
        pwd  = self.input_pass.text().strip()
        if not user or not pwd:
            self._log("❌  Ingresa tu usuario y contraseña de ScreenScraper.fr"); return
        selected = [t.folder for t in self._toggles if t.is_checked()]
        if not selected:
            self._log("❌  Selecciona al menos una consola"); return
        self._save_creds()
        self.log_text.clear(); self.prog_bar.setValue(0)
        self.lbl_game.setText("")
        self._counts = {"found":0,"covers":0,"videos":0,"miss":0}
        self._update_stats()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.btn_back.setEnabled(True)
        self._thread = ScraperThread(user, pwd, selected, self.roms_root)
        self._thread.progress.connect(self._on_progress)
        self._thread.log.connect(self._log)
        self._thread.finished_ok.connect(self._on_finished)
        self._thread.start()

    def _stop(self):
        if self._thread: self._thread.stop()

    def _close(self):
        if self._thread and self._thread.isRunning():
            self._in_bg = True
            self.scraping_bg.emit(True)
        self.on_done()

    def reattach_if_running(self):
        self._in_bg = False
        self.scraping_bg.emit(False)

    def _update_stats(self):
        c = getattr(self, "_counts", {"found":0,"covers":0,"videos":0,"miss":0})
        for w, key in [(self._stat_found,"found"),(self._stat_covers,"covers"),
                       (self._stat_videos,"videos"),(self._stat_miss,"miss")]:
            w._val.setText(str(c[key]))

    @pyqtSlot(int, int, str)
    def _on_progress(self, current, total, game):
        pct = int(current / total * 100)
        self.prog_bar.setValue(pct)
        self.lbl_status.setText(f"{current} de {total}")
        self.lbl_pct.setText(f"{pct}%")
        self.lbl_game.setText(f"↳  {game}")

    @pyqtSlot(str)
    def _log(self, msg):
        if not hasattr(self, "_counts"):
            self._counts = {"found":0,"covers":0,"videos":0,"miss":0}
        if "✅ " in msg and "Completado" not in msg and "ya scrapeado" not in msg:
            self._counts["found"] += 1
        elif "Portada OK" in msg:
            self._counts["covers"] += 1
        elif "Video OK" in msg:
            self._counts["videos"] += 1
        elif "❌ No encontrado" in msg:
            self._counts["miss"] += 1
        self._update_stats()
        self.log_text.append(msg)
        self.log_text.verticalScrollBar().setValue(
            self.log_text.verticalScrollBar().maximum())

    @pyqtSlot()
    def _on_finished(self):
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.btn_back.setEnabled(True)
        self.lbl_status.setText("✅  Completado")
        self.lbl_game.setText("Portadas y videos descargados")
        self._refresh_focus()
        if self._in_bg:
            self._in_bg = False
            self.scraping_bg.emit(False)
            self.scraping_done.emit()

    def is_scraping(self) -> bool:
        return bool(self._thread and self._thread.isRunning())
