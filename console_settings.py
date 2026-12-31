"""
console_settings.py
Pantalla de ajustes por consola — navegable con mando y ratón.
Diseño moderno alineado con el resto de la UI.
"""
import json
import os
import sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QScrollArea, QFrame, QStackedWidget, QDialog,
    QApplication, QPushButton, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QPainterPath, QPen, QLinearGradient

from qfluentwidgets import (
    ComboBox, SwitchButton,
    InfoBar, InfoBarPosition,
    setTheme, Theme,
)

from config_writers import apply_settings
from theme_manager import THEME
from theme_background import ThemeBackground
from system_carousel import SYSTEM_COLORS as CONSOLE_COLORS


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


SETTINGS_FILE = _base_dir() / "data" / "console_settings.json"

setTheme(Theme.DARK)


def _get_monitor_options():
    try:
        screens = QApplication.screens()
        if screens:
            return [f"Monitor {i+1}  ({s.geometry().width()}×{s.geometry().height()})"
                    for i, s in enumerate(screens)]
    except Exception:
        pass
    try:
        import ctypes
        rects = []
        MonitorEnumProc = ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_long * 4), ctypes.c_double)
        def _cb(hMon, hDC, lpRect, data):
            r = lpRect.contents; rects.append((r[2]-r[0], r[3]-r[1])); return True
        ctypes.windll.user32.EnumDisplayMonitors(None, None, MonitorEnumProc(_cb), 0)
        if rects:
            return [f"Monitor {i+1}  ({w}×{h})" for i, (w, h) in enumerate(rects)]
    except Exception:
        pass
    return ["Monitor 1", "Monitor 2"]


_MONITOR_OPT = {
    "key": "monitor", "label": "Monitor de salida",
    "type": "combo", "values": ["Monitor 1", "Monitor 2"], "default": "Monitor 1",
}

CONSOLE_OPTIONS = {
    "ps2": {
        "name": "PlayStation 2",
        "options": [
            {"key": "resolution",  "label": "Resolución interna",   "type": "combo",
             "values": ["1x (Nativa)", "2x (720p)", "3x (1080p)", "4x", "6x", "8x"], "default": "3x (1080p)"},
            {"key": "aspect",      "label": "Relación de aspecto",  "type": "combo",
             "values": ["Auto", "4:3", "16:9"], "default": "Auto"},
            {"key": "bilinear",    "label": "Filtrado bilineal",     "type": "bool",  "default": True},
            {"key": "anisotropic", "label": "Filtrado anisotrópico","type": "combo",
             "values": ["Off", "2x", "4x", "8x", "16x"], "default": "8x"},
            {"key": "vsync",       "label": "Sincronización vertical","type": "bool", "default": False},
            {"key": "fullscreen",  "label": "Pantalla completa",     "type": "bool",  "default": True},
            {"key": "skip_bios",   "label": "Arranque rápido (saltar BIOS)", "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "ps1": {
        "name": "PlayStation",
        "options": [
            {"key": "renderer",       "label": "Renderizador GPU",      "type": "combo",
             "values": ["Vulkan", "OpenGL", "D3D11", "D3D12"], "default": "Vulkan"},
            {"key": "resolution",     "label": "Resolución interna",    "type": "combo",
             "values": ["1x (Nativa)", "2x", "3x (1080p)", "4x"], "default": "3x (1080p)"},
            {"key": "texture_filter", "label": "Filtrado de texturas",  "type": "combo",
             "values": ["xBR", "Bilinear", "Nearest"], "default": "xBR"},
            {"key": "pgxp",           "label": "PGXP (corrige temblor 3D)", "type": "bool", "default": True},
            {"key": "dithering",      "label": "Tramado (dithering)",   "type": "bool", "default": False},
            {"key": "aspect",         "label": "Relación de aspecto",   "type": "combo",
             "values": ["Auto", "4:3", "16:9"], "default": "4:3"},
            {"key": "fullscreen",     "label": "Pantalla completa",     "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "snes": {
        "name": "Super Nintendo",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa",    "type": "bool", "default": True},
            {"key": "bilinear",   "label": "Filtrado bilineal",    "type": "bool", "default": True},
            {"key": "aspect",     "label": "Relación de aspecto",  "type": "combo",
             "values": ["4:3", "16:9"], "default": "4:3"},
            _MONITOR_OPT,
        ]
    },
    "n64": {
        "name": "Nintendo 64",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa", "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "nes": {
        "name": "Nintendo",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa", "type": "bool", "default": True},
            {"key": "bilinear",   "label": "Filtrado bilineal", "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "gamecube": {
        "name": "GameCube",
        "options": [
            {"key": "resolution",   "label": "Resolución interna",    "type": "combo",
             "values": ["Auto", "1x (Nativa)", "2x (720p)", "3x (1080p)", "4x"], "default": "2x (720p)"},
            {"key": "bilinear",     "label": "Filtrado bilineal",     "type": "bool", "default": True},
            {"key": "anisotropic",  "label": "Filtrado anisotrópico", "type": "combo",
             "values": ["1x", "2x", "4x", "8x", "16x"], "default": "8x"},
            {"key": "fullscreen",   "label": "Pantalla completa",     "type": "bool", "default": True},
            {"key": "skip_bios",    "label": "Saltar intro de GameCube", "type": "bool", "default": True},
            {"key": "fast_disc",    "label": "Velocidad de disco rápida", "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "wii": {
        "name": "Wii",
        "options": [
            {"key": "resolution", "label": "Resolución interna", "type": "combo",
             "values": ["Auto", "1x (Nativa)", "2x (720p)", "3x (1080p)", "4x"], "default": "2x (720p)"},
            {"key": "bilinear",   "label": "Filtrado bilineal",  "type": "bool", "default": True},
            {"key": "fullscreen", "label": "Pantalla completa",  "type": "bool", "default": True},
            {"key": "skip_bios",  "label": "Saltar intro de Wii","type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "wiiu": {
        "name": "Wii U",
        "options": [
            {"key": "fullscreen",   "label": "Pantalla completa",              "type": "bool", "default": True},
            {"key": "aspect",       "label": "Relación de aspecto",            "type": "combo",
             "values": ["16:9", "4:3"], "default": "16:9"},
            {"key": "vsync_mode",   "label": "Sincronización vertical",
             "type": "combo", "values": ["VSync", "Triple buffer", "Desactivado"], "default": "VSync"},
            {"key": "rtx_fix", "label": "Fix crash al cerrar (GPU NVIDIA RTX)", "type": "bool", "default": False},
            _MONITOR_OPT,
        ]
    },
    "psp": {
        "name": "PSP",
        "options": [
            {"key": "resolution",  "label": "Resolución interna", "type": "combo",
             "values": ["1x (Nativa)", "2x", "3x", "4x", "5x"], "default": "2x"},
            {"key": "fullscreen",  "label": "Pantalla completa",  "type": "bool", "default": True},
            {"key": "vsync",       "label": "Sincronización vertical", "type": "bool", "default": False},
            {"key": "anisotropic", "label": "Filtrado anisotrópico",  "type": "combo",
             "values": ["0", "2", "4", "8", "16"], "default": "4"},
        ]
    },
    "nds": {
        "name": "Nintendo DS",
        "options": [
            {"key": "bilinear", "label": "Filtrado bilineal", "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "gba": {
        "name": "Game Boy Advance",
        "options": [
            {"key": "resolution", "label": "Escala", "type": "combo",
             "values": ["1x", "2x", "3x", "4x"], "default": "2x"},
            {"key": "bilinear",   "label": "Filtrado bilineal", "type": "bool", "default": True},
            {"key": "fullscreen", "label": "Pantalla completa", "type": "bool", "default": True},
            {"key": "skip_bios",  "label": "Saltar BIOS",       "type": "bool", "default": False},
            _MONITOR_OPT,
        ]
    },
    "genesis": {
        "name": "Sega Genesis",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa",   "type": "bool", "default": True},
            {"key": "aspect",     "label": "Relación de aspecto", "type": "combo",
             "values": ["4:3", "16:9", "Auto"], "default": "4:3"},
            _MONITOR_OPT,
        ]
    },
    "dreamcast": {
        "name": "Dreamcast",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa",   "type": "bool", "default": True},
            {"key": "resolution", "label": "Resolución interna",  "type": "combo",
             "values": ["1x (Nativa)", "2x", "3x", "4x"], "default": "2x"},
            _MONITOR_OPT,
        ]
    },
    "xbox": {
        "name": "Xbox",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa",   "type": "bool", "default": True},
            {"key": "aspect",     "label": "Relación de aspecto", "type": "combo",
             "values": ["16:9", "4:3"], "default": "16:9"},
            _MONITOR_OPT,
        ]
    },
    "gb": {
        "name": "Game Boy",
        "options": [
            {"key": "fullscreen", "label": "Pantalla completa", "type": "bool", "default": True},
            {"key": "resolution", "label": "Escala", "type": "combo",
             "values": ["1x", "2x", "3x", "4x"], "default": "2x"},
            {"key": "bilinear",   "label": "Filtrado bilineal", "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
    "ps3": {
        "name": "PlayStation 3",
        "options": [
            {"key": "renderer",      "label": "Motor de renderizado",  "type": "combo",
             "values": ["Vulkan", "OpenGL"], "default": "Vulkan"},
            {"key": "output_res",    "label": "Resolución de salida",  "type": "combo",
             "values": ["720p (recomendado)", "1080p"], "default": "720p (recomendado)"},
            {"key": "resolution",    "label": "Escala de renderizado", "type": "combo",
             "values": ["100% (nativa)", "150%", "200%", "300%"], "default": "100% (nativa)"},
            {"key": "frame_limit",   "label": "Límite de fotogramas",  "type": "combo",
             "values": ["Auto", "30 fps", "60 fps"], "default": "Auto"},
            {"key": "zcull",         "label": "Precisión ZCULL",       "type": "combo",
             "values": ["Approximate (rendimiento)", "Precise (calidad)"],
             "default": "Approximate (rendimiento)"},
            {"key": "shader_quality","label": "Calidad de shaders",    "type": "combo",
             "values": ["Auto", "High"], "default": "Auto"},
            {"key": "vsync",         "label": "Sincronización vertical","type": "bool", "default": False},
            {"key": "write_color",   "label": "Write Color Buffers",   "type": "bool", "default": True},
            _MONITOR_OPT,
        ]
    },
}


def load_console_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_console_settings(data: dict):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")



# ─────────────────────────────────────────────────────────────────────────────
#  HELPERS DE UI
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


def _make_header(title: str, subtitle: str, on_close) -> QWidget:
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
    t = QLabel(title)
    t.setStyleSheet(
        "font-size:22px; font-weight:700; color:rgba(255,255,255,0.92); "
        " background:transparent;")
    s = QLabel(subtitle)
    s.setStyleSheet(
        "font-size:13px; color:rgba(255,255,255,0.58); background:transparent;")
    col.addWidget(t); col.addWidget(s)
    lay.addLayout(col)
    lay.addStretch()

    if on_close:
        btn = QPushButton(on_close[0])
        btn.setFixedHeight(32)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                background: transparent; border: none; border-radius: 16px;
                color: rgba(255,255,255,0.72);
                font-size: 13px; font-weight: 600; padding: 0 16px;
            }
            QPushButton:hover {
                background: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.85);
            }
        """)
        btn.clicked.connect(on_close[1])
        lay.addWidget(btn)
    return w


def _make_hints_bar(pairs: list[tuple[str, str]]) -> QWidget:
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
    for sym, txt in pairs:
        s = QLabel(sym)
        s.setFixedSize(30, 22)
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setStyleSheet("""
            background: rgba(255,255,255,0.10); color: rgba(255,255,255,0.70);
            border-radius: 5px; font-size: 13px; font-weight: 700;
        """)
        t = QLabel(txt)
        t.setStyleSheet("color:rgba(255,255,255,0.58); font-size:13px; background:transparent;")
        lay.addWidget(s); lay.addWidget(t)
    lay.addStretch()
    return bar


def _make_scroll() -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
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
#  FILA DE OPCIÓN
# ─────────────────────────────────────────────────────────────────────────────

class OptionRow(QWidget):
    changed = pyqtSignal()

    def __init__(self, opt: dict, current_value):
        super().__init__()
        self.opt = opt
        self.setFixedHeight(54)
        self._active = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 16, 0)
        lay.setSpacing(12)

        self._indicator = QLabel("›")
        self._indicator.setFixedWidth(14)
        self._indicator.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._indicator.setStyleSheet(
            f"color:{THEME['accent']}; font-size:13px; font-weight:700; background:transparent;")
        self._indicator.setVisible(False)
        lay.addWidget(self._indicator)

        lbl = QLabel(opt["label"])
        lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lbl.setStyleSheet(
            "font-size:14px; color:rgba(255,255,255,0.80); background:transparent;")
        lay.addWidget(lbl, stretch=1)

        if opt["type"] == "bool":
            self.control = SwitchButton()
            self.control.setChecked(bool(current_value))
            self.control.checkedChanged.connect(lambda _: self.changed.emit())

        elif opt["type"] == "combo":
            self.control = ComboBox()
            self.control.addItems(opt["values"])
            if current_value in opt["values"]:
                self.control.setCurrentText(str(current_value))
            elif opt.get("default") in opt["values"]:
                self.control.setCurrentText(opt["default"])
            self.control.setFixedWidth(210)
            self.control.currentTextChanged.connect(lambda _: self.changed.emit())

        lay.addWidget(self.control)

    def get_value(self):
        if self.opt["type"] == "bool":
            return self.control.isChecked()
        return self.control.currentText()

    def set_active(self, v: bool):
        self._active = v
        self._indicator.setVisible(v)
        self.update()

    def paintEvent(self, e):
        if self._active:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            ac = QColor(THEME['accent'])
            r, g, b = ac.red(), ac.green(), ac.blue()
            path = QPainterPath()
            path.addRoundedRect(QRectF(4, 3, self.width()-8, self.height()-6), 9, 9)
            p.fillPath(path, QColor(r, g, b, 28))
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(4, 10, 3, self.height()-20), 2, 2)
            p.fillPath(bar, QColor(r, g, b, 200))
            p.end()
        super().paintEvent(e)


# ─────────────────────────────────────────────────────────────────────────────
#  TARJETA DE INFO (PS3)
# ─────────────────────────────────────────────────────────────────────────────

class InfoCard(_Card):
    def __init__(self, title: str, steps: list[str], accent_color: str = None):
        super().__init__(radius=14)
        color = accent_color or THEME["accent"]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        title_row = QHBoxLayout(); title_row.setSpacing(8)
        dot = QWidget(); dot.setFixedSize(6, 6)
        dot.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        dot.setStyleSheet(f"background:{color}; border-radius:3px;")
        title_row.addWidget(dot, alignment=Qt.AlignmentFlag.AlignVCenter)
        t = QLabel(title)
        t.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        t.setStyleSheet(
            f"font-size:13px; font-weight:700; color:{color}; "
            " background:transparent;")
        title_row.addWidget(t)
        title_row.addStretch()
        lay.addLayout(title_row)

        for i, step in enumerate(steps, 1):
            row = QHBoxLayout(); row.setSpacing(10)
            num = QLabel(str(i))
            num.setFixedSize(18, 18)
            num.setAlignment(Qt.AlignmentFlag.AlignCenter)
            num.setStyleSheet(
                f"background:{color}; border-radius:9px; "
                f"color:#080808; font-size:12px; font-weight:700;")
            row.addWidget(num, alignment=Qt.AlignmentFlag.AlignTop)
            lbl = QLabel(step)
            lbl.setWordWrap(True)
            lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            lbl.setStyleSheet(
                "font-size:13px; color:rgba(255,255,255,0.72); background:transparent;")
            row.addWidget(lbl, stretch=1)
            lay.addLayout(row)


# ─────────────────────────────────────────────────────────────────────────────
#  DIÁLOGO DE AYUDA PS3
# ─────────────────────────────────────────────────────────────────────────────

class PS3HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ayuda PlayStation 3")
        self.setModal(True)
        self.setFixedSize(720, 620)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QDialog { background: #0e0e12; border-radius: 20px; }")
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(64)
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header.setStyleSheet(
            "QWidget { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #003087, stop:1 #001A4D); }")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(24, 0, 20, 0)
        ps3_lbl = QLabel("Ayuda PlayStation 3")
        ps3_lbl.setStyleSheet(
            "color:#fff; font-size:22px; font-weight:700; background:transparent;")
        hl.addWidget(ps3_lbl)
        hl.addStretch()
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet("""
            QPushButton {
                background:rgba(255,255,255,0.10); border:none; border-radius:16px;
                color:rgba(255,255,255,0.70); font-size:14px;
            }
            QPushButton:hover { background:rgba(255,255,255,0.20); }
        """)
        btn_close.clicked.connect(self.accept)
        hl.addWidget(btn_close)
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent; border: none;")
        root.addWidget(scroll)

        body = QWidget()
        body.setStyleSheet("background: #0e0e12;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(24, 20, 24, 24)
        bl.setSpacing(16)
        scroll.setWidget(body)

        sections = [
            ("Compatibilidad y estado del juego", "#4A90D9", [
                ("1", "Visita rpcs3.net/compatibility para ver el estado de tu juego (Playable, Ingame, Intro, Loadable)."),
                ("2", "Busca tu juego por nombre — verás la versión probada y el estado actual."),
                ("3", "La columna Nota muestra configuraciones específicas recomendadas para ese juego."),
            ]),
            ("Patches de rendimiento y corrección", "#27AE60", [
                ("1", "Abre RPCS3 directamente desde emulators/rpcs3/"),
                ("2", "Ve a Manage → Game Patches → 'Download Latest' para descargar todos los patches."),
                ("3", "Busca tu juego y activa patches de: 60 FPS, Disable Motion Blur, Bug fixes."),
                ("4", "Cierra RPCS3 y lanza el juego desde Manor Arcade — los patches se aplican automáticamente."),
            ]),
            ("Actualizar el juego (archivos PKG)", "#E67E22", [
                ("1", "Busca la actualización en ps3.aldostools.org/updates.html"),
                ("2", "Descarga el archivo .pkg de actualización oficial."),
                ("3", "En RPCS3: File → 'Install Packages/Raps/Edats' y selecciona el PKG."),
                ("4", "Aplica la actualización siempre antes de activar patches."),
            ]),
            ("Configuración avanzada por juego", "#9B59B6", [
                ("1", "Consulta la wiki oficial en wiki.rpcs3.net — cada juego tiene su página."),
                ("2", "En RPCS3: clic derecho en el juego → 'Create Custom Configuration'."),
                ("3", "Manor Arcade aplica presets automáticos para juegos populares (data/ps3_presets.json)."),
                ("4", "Si un juego sigue fallando, la wiki indica workarounds y versiones estables."),
            ]),
        ]

        for title, color, steps in sections:
            hdr = QLabel(title)
            hdr.setStyleSheet(
                f"color:{color}; font-size:14px; font-weight:800; "
                "background:transparent; padding:2px 0;")
            bl.addWidget(hdr)

            card = QWidget()
            card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            card.setStyleSheet(
                "QWidget { background:rgba(255,255,255,0.05); border-radius:12px; }")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(16, 12, 16, 12)
            c_lay.setSpacing(8)
            for num, text in steps:
                r = QHBoxLayout(); r.setSpacing(10)
                n = QLabel(num); n.setFixedSize(20, 20)
                n.setAlignment(Qt.AlignmentFlag.AlignCenter)
                n.setStyleSheet(
                    f"background:{color}; border-radius:10px; "
                    f"color:#080808; font-size:13px; font-weight:700;")
                r.addWidget(n, alignment=Qt.AlignmentFlag.AlignTop)
                lbl = QLabel(text); lbl.setWordWrap(True)
                lbl.setStyleSheet(
                    f"color:rgba(255,255,255,0.72); font-size:13px; background:transparent;")
                r.addWidget(lbl, stretch=1)
                c_lay.addLayout(r)
            bl.addWidget(card)

        bl.addStretch()


# ─────────────────────────────────────────────────────────────────────────────
#  PÁGINA DE AJUSTES DE UNA CONSOLA
# ─────────────────────────────────────────────────────────────────────────────

class ConsoleSettingsPage(QWidget):
    back  = pyqtSignal()
    saved = pyqtSignal(str)

    def __init__(self, system_folder: str):
        super().__init__()
        self.system_folder = system_folder
        self.config = CONSOLE_OPTIONS.get(system_folder, {})
        self.setStyleSheet(f"background: {THEME['bg_main']};")
        self._rows: list[OptionRow] = []
        self._selected = 0
        self._build_ui()
        self._load()

        self._theme_bg = ThemeBackground(self)
        self._theme_bg.lower()
        self._theme_bg.setGeometry(0, 0, self.width(), self.height())

    def resizeEvent(self, event):
        if hasattr(self, "_theme_bg"):
            self._theme_bg.setGeometry(0, 0, self.width(), self.height())
            self._theme_bg.lower()

    def _build_ui(self):
        name  = self.config.get("name", self.system_folder.upper())
        color = CONSOLE_COLORS.get(self.system_folder, THEME["accent"])

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Header ────────────────────────────────────────────────────────────
        hdr_w = QWidget()
        hdr_w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hdr_w.setFixedHeight(78)
        hdr_w.setStyleSheet(f"""
            QWidget {{
                background: transparent;
            }}
        """)
        hl = QHBoxLayout(hdr_w)
        hl.setContentsMargins(20, 0, 20, 0)
        hl.setSpacing(12)

        self.btn_back = QPushButton("Volver")
        self.btn_back.setFixedHeight(32)
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setStyleSheet("""
            QPushButton {
                background:transparent; border:none; border-radius:16px;
                color:rgba(255,255,255,0.72); font-size:13px; font-weight:600;
                padding:0 14px;
            }
            QPushButton:hover {
                background:rgba(255,255,255,0.08); color:rgba(255,255,255,0.85);
            }
        """)
        self.btn_back.clicked.connect(self.back.emit)
        hl.addWidget(self.btn_back)

        # Strip + nombre
        strip = QWidget(); strip.setFixedSize(4, 26)
        strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        strip.setStyleSheet(f"background:{color}; border-radius:2px;")
        hl.addSpacing(8)
        hl.addWidget(strip)
        hl.addSpacing(10)

        t = QLabel(name)
        t.setStyleSheet(
            "font-size:22px; font-weight:700; color:rgba(255,255,255,0.92); "
            " background:transparent;")
        hl.addWidget(t)
        hl.addStretch()

        self.btn_save = QPushButton("Guardar")
        self.btn_save.setFixedHeight(34)
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setStyleSheet(f"""
            QPushButton {{
                background:{THEME['accent']}; border:none; border-radius:17px;
                color:{THEME['on_accent']}; font-size:13px; font-weight:700; padding:0 20px;
            }}
            QPushButton:hover {{ background:{THEME['accent_hover']}; }}
        """)
        self.btn_save.clicked.connect(self._save)
        hl.addWidget(self.btn_save)
        root.addWidget(hdr_w)

        # ── Cuerpo con opciones ───────────────────────────────────────────────
        scroll = _make_scroll()
        container = QWidget()
        container.setStyleSheet("background:transparent;")
        c_lay = QVBoxLayout(container)
        c_lay.setContentsMargins(24, 16, 24, 16)
        c_lay.setSpacing(14)

        options_card = _Card(radius=14)
        options_lay  = QVBoxLayout(options_card)
        options_lay.setContentsMargins(4, 6, 4, 6)
        options_lay.setSpacing(0)

        real_monitors = _get_monitor_options()
        opts = self.config.get("options", [])
        for i, opt in enumerate(opts):
            if opt.get("key") == "monitor":
                opt = dict(opt, values=real_monitors,
                           default=real_monitors[0] if real_monitors else "Monitor 1")
            row = OptionRow(opt, opt.get("default"))
            self._rows.append(row)
            options_lay.addWidget(row)
            if i < len(opts) - 1:
                sep = QWidget(); sep.setFixedHeight(1)
                sep.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                sep.setStyleSheet("background:rgba(255,255,255,0.05);")
                options_lay.addWidget(sep)

        c_lay.addWidget(options_card)

        if self.system_folder == "ps3":
            c_lay.addWidget(InfoCard(
                "CONFIGURACIÓN RECOMENDADA EN RPCS3",
                [
                    "Abre RPCS3 directamente desde la carpeta emulators/rpcs3/",
                    "Ve a Manage → Game Patches → 'Download Latest'",
                    "Activa patches de rendimiento o corrección para tu juego",
                    "Para updates: descarga el PKG → RPCS3 → File → Install Packages",
                    "Clic derecho en el juego → 'Change Custom Configuration' para ajustes avanzados",
                    "Cierra RPCS3 y lanza el juego normalmente desde Manor Arcade",
                ],
                accent_color="#4A90D9"
            ))

        c_lay.addStretch()
        scroll.setWidget(container)
        root.addWidget(scroll, stretch=1)

        # ── Hints bar ─────────────────────────────────────────────────────────
        root.addWidget(_make_hints_bar([
            ("↑↓", "Mover"), ("✕", "Cambiar"), ("△", "Guardar"), ("○", "Volver")]))

        self._highlight(0)

    def _highlight(self, idx: int):
        for i, row in enumerate(self._rows):
            row.set_active(i == idx)
        self.btn_back.setEnabled(True)
        self.btn_save.setEnabled(True)

    def _load(self):
        data  = load_console_settings()
        saved = data.get(self.system_folder, {})
        for row in self._rows:
            key = row.opt["key"]
            if key not in saved:
                continue
            val = saved[key]
            if row.opt["type"] == "bool":
                row.control.setChecked(bool(val))
            else:
                val_str = str(val)
                if val_str in row.opt["values"]:
                    row.control.setCurrentText(val_str)
                else:
                    for v in row.opt["values"]:
                        if str(v).split("x")[0].strip() == val_str:
                            row.control.setCurrentText(v)
                            break

    def _save(self):
        data = load_console_settings()
        settings = {row.opt["key"]: row.get_value() for row in self._rows}
        data[self.system_folder] = settings
        save_console_settings(data)
        apply_settings(self.system_folder, settings)
        InfoBar.success(
            title="Guardado",
            content="Ajustes guardados y aplicados al emulador",
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            position=InfoBarPosition.BOTTOM,
            duration=2500,
            parent=self,
        )
        self.saved.emit(self.system_folder)

    def navigate(self, direction: str):
        max_idx = len(self._rows) - 1
        if direction == "UP" and self._selected > 0:
            self._selected -= 1
            self._highlight(self._selected)
        elif direction == "DOWN" and self._selected < max_idx:
            self._selected += 1
            self._highlight(self._selected)
        elif direction in ("LEFT", "RIGHT") and self._selected < len(self._rows):
            row = self._rows[self._selected]
            if row.opt["type"] == "bool":
                row.control.setChecked(not row.control.isChecked())
            elif row.opt["type"] == "combo":
                total = row.control.count()
                if total > 1:
                    step = 1 if direction == "RIGHT" else -1
                    row.control.setCurrentIndex(
                        (row.control.currentIndex() + step) % total)

    def accept(self):
        if not self._rows:
            return
        row = self._rows[self._selected]
        if row.opt["type"] == "bool":
            row.control.setChecked(not row.control.isChecked())
        elif row.opt["type"] == "combo":
            row.control.setCurrentIndex(
                (row.control.currentIndex() + 1) % row.control.count())

    def handle_gamepad_button(self, button: str):
        if button == "BACK":
            self.back.emit()
        elif button == "ACCEPT":
            self.accept()
        elif button == "FAVORITE":
            self._save()

    def handle_gamepad_move(self, direction: str):
        self.navigate(direction)


# ─────────────────────────────────────────────────────────────────────────────
#  TARJETA DE CONSOLA
# ─────────────────────────────────────────────────────────────────────────────

class ConsoleCard(QWidget):
    clicked = pyqtSignal()

    def __init__(self, folder: str, name: str):
        super().__init__()
        self.folder  = folder
        self._active = False
        self.setFixedHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._color = CONSOLE_COLORS.get(folder, THEME["accent"])

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 18, 0)
        lay.setSpacing(12)

        dot = QLabel(); dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background:{self._color}; border-radius:6px;")
        lay.addWidget(dot)

        self._lbl = QLabel(name)
        self._lbl.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay.addWidget(self._lbl, stretch=1)

        self._arrow = QLabel("›")
        self._arrow.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._arrow.setStyleSheet(
            "font-size:18px; color:rgba(255,255,255,0.58); background:transparent;")
        lay.addWidget(self._arrow)

        self._refresh()

    def set_active(self, v: bool):
        self._active = v
        self._refresh()
        self.update()

    def _refresh(self):
        if self._active:
            self._lbl.setStyleSheet(
                f"font-size:14px; font-weight:700; color:rgba(255,255,255,0.92); background:transparent;")
            self._arrow.setStyleSheet(
                f"font-size:18px; color:{THEME['accent']}; background:transparent;")
        else:
            self._lbl.setStyleSheet(
                "font-size:14px; font-weight:500; color:rgba(255,255,255,0.60); background:transparent;")
            self._arrow.setStyleSheet(
                "font-size:18px; color:rgba(255,255,255,0.58); background:transparent;")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(4, 2, self.width()-8, self.height()-4), 12, 12)
        if self._active:
            p.fillPath(path, THEME.qcolor("accent", 42))
        else:
            p.fillPath(path, QColor(255, 255, 255, 5))
        p.end()
        super().paintEvent(e)

    def mousePressEvent(self, e):
        self.clicked.emit()


# ─────────────────────────────────────────────────────────────────────────────
#  LISTA DE CONSOLAS
# ─────────────────────────────────────────────────────────────────────────────

class ConsoleListPage(QWidget):
    console_selected = pyqtSignal(str)
    back = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet(f"background: {THEME['bg_main']};")
        self._selected = 0
        self._cards: list[ConsoleCard] = []
        self._consoles = self._detect_active()
        self._build_ui()
        self._theme_bg = ThemeBackground(self)
        self._theme_bg.lower()
        self._theme_bg.setGeometry(0, 0, self.width(), self.height())

    def _detect_active(self):
        all_sys = [
            ("ps2", "PlayStation 2"), ("ps1", "PlayStation"), ("ps3", "PlayStation 3"),
            ("snes", "Super Nintendo"), ("n64", "Nintendo 64"),
            ("nes", "Nintendo"), ("gamecube", "GameCube"), ("wii", "Wii"),
            ("wiiu", "Wii U"), ("xbox", "Xbox"),
            ("psp", "PSP"), ("nds", "Nintendo DS"),
            ("gba", "Game Boy Advance"), ("gb", "Game Boy"),
            ("genesis", "Sega Genesis"), ("dreamcast", "Dreamcast"),
        ]
        try:
            from game_scanner import scan_games
            return [(f, n) for f, n in all_sys if scan_games(f)]
        except Exception:
            return all_sys

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_theme_bg"):
            self._theme_bg.setGeometry(0, 0, self.width(), self.height())
            self._theme_bg.lower()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Header ────────────────────────────────────────────────────────────
        root.addWidget(_make_header(
            "Ajustes por Consola",
            f"{len(self._consoles)} consolas activas · Emuladores y calidad de imagen",
            ("Cerrar", self.back.emit)
        ))

        # ── Lista ──────────────────────────────────────────────────────────────
        self._scroll = _make_scroll()
        container = QWidget(); container.setStyleSheet("background:transparent;")
        c_lay = QVBoxLayout(container)
        c_lay.setContentsMargins(24, 16, 24, 16)
        c_lay.setSpacing(0)

        list_card = _Card(radius=14)
        card_lay  = QVBoxLayout(list_card)
        card_lay.setContentsMargins(0, 6, 0, 6)
        card_lay.setSpacing(0)

        for i, (folder, name) in enumerate(self._consoles):
            cc = ConsoleCard(folder, name)
            cc.clicked.connect(lambda f=folder: self.console_selected.emit(f))
            self._cards.append(cc)
            card_lay.addWidget(cc)
            if i < len(self._consoles) - 1:
                sep = QWidget(); sep.setFixedHeight(1)
                sep.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                sep.setStyleSheet("background:rgba(255,255,255,0.05);")
                card_lay.addWidget(sep)

        c_lay.addWidget(list_card)
        c_lay.addStretch()
        self._scroll.setWidget(container)
        root.addWidget(self._scroll, stretch=1)

        # ── Hints bar ─────────────────────────────────────────────────────────
        root.addWidget(_make_hints_bar([
            ("↑↓", "Mover"), ("✕", "Seleccionar"), ("○", "Volver")]))

        self._highlight(0)

    def _highlight(self, idx: int):
        for i, c in enumerate(self._cards):
            c.set_active(i == idx)
        if 0 <= idx < len(self._cards):
            self._scroll.ensureWidgetVisible(self._cards[idx])

    def navigate(self, direction: str):
        n = len(self._cards) - 1
        if direction == "UP" and self._selected > 0:
            self._selected -= 1; self._highlight(self._selected)
        elif direction == "DOWN" and self._selected < n:
            self._selected += 1; self._highlight(self._selected)

    def accept(self):
        folder = self._consoles[self._selected][0]
        self.console_selected.emit(folder)

    def handle_gamepad_button(self, button: str):
        if button == "ACCEPT":   self.accept()
        elif button == "BACK":   self.back.emit()

    def handle_gamepad_move(self, direction: str):
        self.navigate(direction)

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key.Key_Up:      self.navigate("UP")
        elif k == Qt.Key.Key_Down:  self.navigate("DOWN")
        elif k == Qt.Key.Key_Return: self.accept()
        elif k == Qt.Key.Key_Escape: self.back.emit()
        super().keyPressEvent(event)


# ─────────────────────────────────────────────────────────────────────────────
#  PANTALLA PRINCIPAL (stacked)
# ─────────────────────────────────────────────────────────────────────────────

class ConsoleSettingsScreen(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        self._stack = QStackedWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._stack)

        self._list_page = ConsoleListPage()
        self._list_page.console_selected.connect(self._open_console)
        self._list_page.back.connect(self.closed.emit)
        self._stack.addWidget(self._list_page)

        self._console_page: ConsoleSettingsPage | None = None

    def _open_console(self, folder: str):
        if self._console_page:
            self._stack.removeWidget(self._console_page)
            self._console_page.deleteLater()

        self._console_page = ConsoleSettingsPage(folder)
        self._console_page.back.connect(lambda: self._stack.setCurrentIndex(0))
        self._console_page.saved.connect(lambda _: self._stack.setCurrentIndex(0))
        self._stack.addWidget(self._console_page)
        self._stack.setCurrentIndex(1)

    def handle_gamepad_button(self, button: str):
        idx = self._stack.currentIndex()
        if idx == 0:
            self._list_page.handle_gamepad_button(button)
        elif idx == 1 and self._console_page:
            self._console_page.handle_gamepad_button(button)

    def handle_gamepad_move(self, direction: str):
        idx = self._stack.currentIndex()
        if idx == 0:
            self._list_page.handle_gamepad_move(direction)
        elif idx == 1 and self._console_page:
            self._console_page.handle_gamepad_move(direction)
