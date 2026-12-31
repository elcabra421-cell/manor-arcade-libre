"""
update_screen.py — Pantalla de Novedades / Actualizaciones de Manor Arcade.
Diseño moderno alineado con el resto de la UI (scraper, header, pause_menu).
Navegación por mando: D-pad Up/Down entre botones, A=aceptar, B=cerrar.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QProgressBar, QScrollArea, QSizePolicy, QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QRectF
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QPen, QLinearGradient
from theme_manager import THEME
from version import VERSION
import updater as _upd
from version import REPO


class _Card(QWidget):
    """Tarjeta redondeada con fondo oscuro y borde sutil."""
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


class _VersionBadge(QWidget):
    """Badge de versión con pintura personalizada."""
    def __init__(self, value: str, label: str, accent: bool = False, parent=None):
        super().__init__(parent)
        self._accent = accent
        self.setFixedHeight(74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)

        self._val = QLabel(value)
        self._val.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._val.setStyleSheet(
            f"font-size:20px; font-weight:800; background:transparent; "
            f"color:{THEME['accent'] if accent else 'rgba(255,255,255,0.88)'};")

        self._lbl = QLabel(label)
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._lbl.setStyleSheet(
            "font-size:12px; font-weight:700; "
            "color:rgba(255,255,255,0.58); background:transparent;")

        lay.addStretch()
        lay.addWidget(self._val)
        lay.addSpacing(3)
        lay.addWidget(self._lbl)
        lay.addStretch()

    def set_value(self, v: str):
        self._val.setText(v)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5), 12, 12)
        if self._accent:
            ac = QColor(THEME['accent'])
            p.fillPath(path, QColor(ac.red(), ac.green(), ac.blue(), 22))
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 50), 1))
        else:
            p.fillPath(path, QColor(255, 255, 255, 8))
            p.setPen(QPen(QColor(255, 255, 255, 14), 1))
        p.drawPath(path)
        p.end()
        super().paintEvent(e)


class UpdateScreen(QWidget):
    close_requested = pyqtSignal()
    restart_now     = pyqtSignal()
    quit_for_update = pyqtSignal()

    _ST_IDLE        = "idle"
    _ST_CHECKING    = "checking"
    _ST_UP_TO_DATE  = "up_to_date"
    _ST_AVAILABLE   = "available"
    _ST_DOWNLOADING = "downloading"
    _ST_READY       = "ready"
    _ST_ERROR       = "error"

    # Secciones de gamepad: 0=verificar, 1=instalar
    _FOCUS_CHECK   = 0
    _FOCUS_INSTALL = 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._state      = self._ST_IDLE
        self._manifest: dict = {}
        self._zip_path   = ""
        self._checker:    _upd.UpdateChecker | None    = None
        self._downloader: _upd.UpdateDownloader | None = None
        self._focus      = self._FOCUS_CHECK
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
        body.setContentsMargins(28, 22, 28, 22)
        body.setSpacing(16)

        # ── Versiones ─────────────────────────────────────────────────────────
        ver_row = QHBoxLayout(); ver_row.setSpacing(12)
        self._badge_current = _VersionBadge(f"v {VERSION}", "Instalada", accent=False)
        self._badge_remote  = _VersionBadge("—",           "Disponible", accent=True)
        arrow_lbl = QLabel("→")
        arrow_lbl.setFixedWidth(28)
        arrow_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        arrow_lbl.setStyleSheet(
            "font-size:18px; color:rgba(255,255,255,0.58); background:transparent;")
        ver_row.addWidget(self._badge_current)
        ver_row.addWidget(arrow_lbl)
        ver_row.addWidget(self._badge_remote)
        body.addLayout(ver_row)

        # ── Estado ────────────────────────────────────────────────────────────
        self._status_lbl = QLabel("Pulsa Verificar para comprobar actualizaciones.")
        self._status_lbl.setWordWrap(True)
        self._status_lbl.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.72); background:transparent;")
        body.addWidget(self._status_lbl)

        # ── Novedades / Changelog ─────────────────────────────────────────────
        body.addWidget(self._section_label("Novedades"))
        cl_card = _Card(radius=14)
        cl_card_lay = QVBoxLayout(cl_card)
        cl_card_lay.setContentsMargins(0, 0, 0, 0)

        self._changelog_lbl = QLabel("—")
        self._changelog_lbl.setWordWrap(True)
        self._changelog_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._changelog_lbl.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.60); "
            "line-height:1.8; background:transparent; padding:16px 18px;")

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(self._changelog_lbl)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setStyleSheet("""
            QScrollArea { border:none; background:transparent; border-radius:14px; }
            QScrollBar:vertical {
                background:transparent; width:4px; border-radius:2px; margin:4px 2px;
            }
            QScrollBar::handle:vertical {
                background:rgba(255,255,255,0.12); border-radius:2px; min-height:24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
        """)
        cl_card_lay.addWidget(sa)
        body.addWidget(cl_card, stretch=1)

        # ── Barra de progreso ─────────────────────────────────────────────────
        self._progress_wrap = QWidget()
        self._progress_wrap.setStyleSheet("background:transparent;")
        prog_lay = QVBoxLayout(self._progress_wrap)
        prog_lay.setContentsMargins(0, 0, 0, 0); prog_lay.setSpacing(5)

        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedHeight(5)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setStyleSheet(f"""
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
        self._speed_lbl = QLabel()
        self._speed_lbl.setStyleSheet(
            "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
        prog_lay.addWidget(self._progress_bar)
        prog_lay.addWidget(self._speed_lbl)
        self._progress_wrap.hide()
        body.addWidget(self._progress_wrap)

        # ── Botones ───────────────────────────────────────────────────────────
        body.addWidget(self._section_label("Acción"))
        btn_row = QHBoxLayout(); btn_row.setSpacing(10)

        self._btn_check = QPushButton("Verificar ahora")
        self._btn_check.setFixedHeight(42)
        self._btn_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_check.clicked.connect(self._do_check)
        btn_row.addWidget(self._btn_check)

        self._btn_install = QPushButton("Descargar e instalar")
        self._btn_install.setFixedHeight(42)
        self._btn_install.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_install.setEnabled(False)
        self._btn_install.clicked.connect(self._do_download_or_apply)
        btn_row.addWidget(self._btn_install)

        body.addLayout(btn_row)

        # ── Hints bar ──────────────────────────────────────────────────────────
        root.addLayout(body, stretch=1)
        root.addWidget(self._make_hints())

        self._refresh_focus()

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
        t = QLabel("Novedades")
        t.setStyleSheet(
            "font-size:22px; font-weight:700; color:rgba(255,255,255,0.92);"
            " background:transparent;")
        s = QLabel(f"Software libre y gratuito · github.com/{REPO}")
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
        self._btn_close.clicked.connect(self.close_requested)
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
        for sym, txt in [("↑↓", "Navegar"), ("✕", "Confirmar"), ("○", "Cerrar")]:
            s = QLabel(sym)
            s.setFixedSize(30, 22)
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
        return bar

    def _section_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet("""
            color: rgba(255,255,255,0.58);
            font-size: 12px; font-weight: 700;
            background: transparent; padding: 0 2px;
        """)
        return l

    # ─────────────────────────────────────────────────────────────────────────
    #  FOCO DE GAMEPAD
    # ─────────────────────────────────────────────────────────────────────────

    def _refresh_focus(self):
        for btn, focus_val, primary in [
            (self._btn_check,   self._FOCUS_CHECK,   False),
            (self._btn_install, self._FOCUS_INSTALL,  True),
        ]:
            focused = self._focus == focus_val
            self._style_btn(btn, focused=focused, primary=primary)

    def _style_btn(self, btn: QPushButton, focused: bool, primary: bool):
        if not btn.isEnabled():
            btn.setStyleSheet("""
                QPushButton {
                    background: rgba(255,255,255,0.04); border: none;
                    border-radius: 21px; color: rgba(255,255,255,0.58);
                    font-size: 14px; font-weight: 600;
                }
            """)
            return

        if primary:
            if focused:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {THEME['accent']};
                        border: 2px solid rgba(255,255,255,0.70);
                        border-radius: 21px; color:{THEME['on_accent']};
                        font-size: 14px; font-weight: 700;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {THEME['accent']}; border: none;
                        border-radius: 21px; color:{THEME['on_accent']};
                        font-size: 14px; font-weight: 700;
                    }}
                    QPushButton:hover {{ background: {THEME['accent_hover']}; }}
                """)
        else:
            if focused:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: rgba(255,255,255,0.12);
                        border: 2px solid rgba(255,255,255,0.55);
                        border-radius: 21px; color: rgba(255,255,255,0.92);
                        font-size: 14px; font-weight: 700;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: rgba(255,255,255,0.07); border: none;
                        border-radius: 21px; color: rgba(255,255,255,0.65);
                        font-size: 14px; font-weight: 600;
                    }}
                    QPushButton:hover {{
                        background: rgba(255,255,255,0.12);
                        color: rgba(255,255,255,0.92);
                    }}
                """)

    # ─────────────────────────────────────────────────────────────────────────
    #  GAMEPAD
    # ─────────────────────────────────────────────────────────────────────────

    def handle_gamepad_button(self, btn: str) -> bool:
        if btn in ("B", "BACK"):
            self.close_requested.emit(); return True
        if btn == "ACCEPT":
            if self._focus == self._FOCUS_CHECK and self._btn_check.isEnabled():
                self._do_check()
            elif self._focus == self._FOCUS_INSTALL and self._btn_install.isEnabled():
                self._do_download_or_apply()
            return True
        return False

    def handle_gamepad_move(self, direction: str):
        if direction in ("UP", "LEFT"):
            self._focus = self._FOCUS_CHECK
        elif direction in ("DOWN", "RIGHT"):
            self._focus = self._FOCUS_INSTALL
        self._refresh_focus()

    # ─────────────────────────────────────────────────────────────────────────
    #  LÓGICA: VERIFICAR
    # ─────────────────────────────────────────────────────────────────────────

    def _do_check(self):
        if self._state in (self._ST_CHECKING, self._ST_DOWNLOADING):
            return
        self._set_state(self._ST_CHECKING)
        self._checker = _upd.UpdateChecker()
        self._checker.update_available.connect(self._on_update_available)
        self._checker.up_to_date.connect(self._on_up_to_date)
        self._checker.check_failed.connect(self._on_check_failed)
        self._checker.start()

    def _on_update_available(self, manifest: dict):
        self._manifest = manifest
        self._badge_remote.set_value(f"v {manifest.get('version','?')}")
        self._changelog_lbl.setText(manifest.get("changelog", "Sin notas de versión."))
        self._set_state(self._ST_AVAILABLE)

    def _on_up_to_date(self, remote: str):
        self._badge_remote.set_value(f"v {remote}")
        self._changelog_lbl.setText("Estás usando la versión más reciente. ¡Todo al día!")
        self._set_state(self._ST_UP_TO_DATE)

    def _on_check_failed(self, msg: str):
        self._set_state(self._ST_ERROR, msg)

    # ─────────────────────────────────────────────────────────────────────────
    #  LÓGICA: DESCARGAR / INSTALAR
    # ─────────────────────────────────────────────────────────────────────────

    def _do_download_or_apply(self):
        if self._state == self._ST_READY:
            self._apply(); return
        if self._state == self._ST_DOWNLOADING:
            if self._downloader: self._downloader.stop()
            return
        url      = self._manifest.get("download_url", "")
        checksum = self._manifest.get("checksum", "")
        if not url:
            self._set_state(self._ST_ERROR,
                "No hay archivo de descarga adjunto al release de GitHub.")
            return
        self._set_state(self._ST_DOWNLOADING)
        self._downloader = _upd.UpdateDownloader(url, checksum)
        self._downloader.progress.connect(self._progress_bar.setValue)
        self._downloader.speed_label.connect(self._speed_lbl.setText)
        self._downloader.finished_ok.connect(self._on_download_done)
        self._downloader.failed.connect(self._on_download_failed)
        self._downloader.start()

    def _on_download_done(self, zip_path: str):
        self._zip_path = zip_path
        self._set_state(self._ST_READY)

    def _on_download_failed(self, msg: str):
        self._set_state(self._ST_ERROR, msg)

    def _apply(self):
        ok = _upd.apply_update(self._zip_path)
        if ok:
            self._set_state(self._ST_READY, "✅  Actualización lista. Cerrando...")
            QTimer.singleShot(1500, self.quit_for_update)
        else:
            self._set_state(self._ST_ERROR,
                f"No se pudo instalar sola. Descárgala de github.com/{REPO}")

    # ─────────────────────────────────────────────────────────────────────────
    #  MÁQUINA DE ESTADOS
    # ─────────────────────────────────────────────────────────────────────────

    def _set_state(self, state: str, extra: str = ""):
        self._state = state
        self._progress_wrap.setVisible(state == self._ST_DOWNLOADING)

        dim  = "font-size:13px; color:rgba(255,255,255,0.72); background:transparent;"
        gold = f"font-size:13px; color:{THEME['accent']}; background:transparent;"
        red  = "font-size:13px; color:rgba(255,100,100,0.85); background:transparent;"

        if state == self._ST_IDLE:
            self._status_lbl.setText("Pulsa Verificar para comprobar actualizaciones.")
            self._status_lbl.setStyleSheet(dim)
            self._btn_check.setEnabled(True);  self._btn_check.setText("Verificar ahora")
            self._btn_install.setEnabled(False); self._btn_install.setText("Descargar e instalar")

        elif state == self._ST_CHECKING:
            self._status_lbl.setText("Verificando actualizaciones…")
            self._status_lbl.setStyleSheet(dim)
            self._btn_check.setEnabled(False); self._btn_check.setText("Verificando…")
            self._btn_install.setEnabled(False)

        elif state == self._ST_UP_TO_DATE:
            self._status_lbl.setText("✅  Tienes la versión más reciente.")
            self._status_lbl.setStyleSheet(gold)
            self._btn_check.setEnabled(True);  self._btn_check.setText("Verificar ahora")
            self._btn_install.setEnabled(False)

        elif state == self._ST_AVAILABLE:
            v = self._manifest.get("version", "nueva")
            self._status_lbl.setText(f"Nueva versión disponible: v {v}")
            self._status_lbl.setStyleSheet(gold)
            self._btn_check.setEnabled(True);  self._btn_check.setText("Verificar ahora")
            self._btn_install.setEnabled(True); self._btn_install.setText("Descargar e instalar")
            self._focus = self._FOCUS_INSTALL

        elif state == self._ST_DOWNLOADING:
            self._status_lbl.setText("Descargando actualización…")
            self._status_lbl.setStyleSheet(dim)
            self._btn_check.setEnabled(False)
            self._btn_install.setEnabled(True); self._btn_install.setText("Cancelar descarga")

        elif state == self._ST_READY:
            msg = extra or "✅  Descarga completa. Pulsa Instalar y reiniciar."
            self._status_lbl.setText(msg); self._status_lbl.setStyleSheet(gold)
            self._btn_check.setEnabled(False)
            self._btn_install.setEnabled(True); self._btn_install.setText("Instalar y reiniciar")
            self._focus = self._FOCUS_INSTALL

        elif state == self._ST_ERROR:
            self._status_lbl.setText(f"❌  {extra or 'Error desconocido.'}")
            self._status_lbl.setStyleSheet(red)
            self._btn_check.setEnabled(True);  self._btn_check.setText("Reintentar")
            self._btn_install.setEnabled(False)
            self._focus = self._FOCUS_CHECK

        self._refresh_focus()

    # ─────────────────────────────────────────────────────────────────────────
    #  PÚBLICOS
    # ─────────────────────────────────────────────────────────────────────────

    def load_manifest(self, manifest: dict):
        self._on_update_available(manifest)

    # aliases legacy (por si algo los llama)
    @staticmethod
    def _btn_primary_style()   -> str: return ""
    @staticmethod
    def _btn_secondary_style() -> str: return ""
    @staticmethod
    def _primary()   -> str: return ""
    @staticmethod
    def _secondary() -> str: return ""
