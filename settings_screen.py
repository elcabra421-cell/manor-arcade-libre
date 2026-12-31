"""
settings_screen.py — Ajustes de Manor Arcade.
"""
import json
import sys
import os
from pathlib import Path


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


import ui_kit
from theme_manager import THEME
from ui_kit import Icon
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QScrollArea, QFileDialog, QStackedWidget,
    QCheckBox, QSlider, QComboBox, QListWidget, QListWidgetItem,
)
from PyQt6.QtCore import QSize, Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QPainter, QColor
from qfluentwidgets import (
    PrimaryPushButton, PushButton as FluentPushButton,
    InfoBar, InfoBarPosition,
)

SETTINGS_FILE = _base_dir() / "data" / "settings.json"

SYSTEMS = [
    ("PlayStation 2",    "ps2",       "pcsx2",        "pcsx2-qt.exe",                        True,  True),
    ("PlayStation",      "ps1",       "duckstation",  "duckstation-qt-x64-ReleaseLTCG.exe",  True,  True),
    ("Nintendo 64",      "n64",       "project64",    "Project64.exe",                        True,  False),
    ("Super Nintendo",   "snes",      "snes9x",       "snes9x-x64.exe",                      True,  False),
    ("Nintendo",         "nes",       "mesen",        "Mesen.exe",                            True,  False),
    ("GameCube",         "gamecube",  "dolphin",      "Dolphin.exe",                          True,  True),
    ("Wii",              "wii",       "dolphin",      "Dolphin.exe",                          True,  True),
    ("PSP",              "psp",       "ppsspp",       "PPSSPPWindows64.exe",                  True,  False),
    ("Game Boy Advance", "gba",       "mgba",         "mGBA.exe",                             True,  False),
    ("Nintendo DS",      "nds",       "melonds",      "melonDS.exe",                          False, False),
    ("Sega Genesis",     "genesis",   "retroarch",    "retroarch.exe",                        True,  False),
    ("Dreamcast",        "dreamcast", "flycast",      "flycast.exe",                          True,  False),
]

FULLSCREEN_ARGS  = {"ps2":"-fullscreen","ps1":"-fullscreen","n64":"--fullscreen",
                    "snes":"-fullscreen","nes":"-fullscreen","gamecube":"","wii":"",
                    "psp":"--fullscreen","gba":"-f","nds":"","genesis":"-f","dreamcast":""}
SKIP_INTRO_ARGS  = {"ps2":"--nogui","ps1":"--nogui","gamecube":"--batch","wii":"--batch"}
SCALE_OPTIONS    = ["Pantalla completa","1x (Original)","2x","3x","4x"]

_SIDEBAR_SECTIONS = [
    ("general",   Icon.SETTING, "General"),
    ("emulators", Icon.GAME,    "Emuladores"),
    ("roms",      Icon.FOLDER,  "Juegos"),
    ("consoles",  Icon.MENU,    "Orden de consolas"),
]


def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_settings(data: dict):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def get_launch_command(system_folder: str, rom_path: str) -> list[str]:
    settings  = load_settings()
    emu_cfg   = settings.get("emulators", {}).get(system_folder, {})
    base      = _base_dir() / "emulators"
    custom    = emu_cfg.get("path", "")
    if custom and Path(custom).exists():
        exe = custom
    else:
        for _, folder, emu_dir, exe_name, _, _ in SYSTEMS:
            if folder == system_folder:
                exe = str(base / emu_dir / exe_name); break
        else:
            return []
    args = []
    if emu_cfg.get("fullscreen", True):
        f = FULLSCREEN_ARGS.get(system_folder, "")
        if f: args.append(f)
    if emu_cfg.get("skip_intro", False):
        f = SKIP_INTRO_ARGS.get(system_folder, "")
        if f: args.append(f)
    extra = emu_cfg.get("extra_args", "").strip()
    if extra: args += extra.split()
    if system_folder in ("gamecube","wii"):
        args += ["-b","-e",str(rom_path)]
    else:
        args.append(str(rom_path))
    return [exe] + args


# ── Toggle switch ─────────────────────────────────────────────────────────────

class ToggleSwitch(QCheckBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(44, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        on   = self.isChecked()
        th   = 18
        ty   = (h - th) // 2

        # Track
        track = QColor(THEME["accent"]) if on else QColor(255, 255, 255, 46)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(0, ty, w, th, 9, 9)

        # Thumb
        ts = 12
        tx = w - ts - 4 if on else 4
        ty2 = (h - ts) // 2
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(tx, ty2, ts, ts)
        p.end()

    def mousePressEvent(self, _):
        self.setChecked(not self.isChecked()); self.update()


# ── Emulator card ─────────────────────────────────────────────────────────────

class EmulatorCard(QWidget):
    def __init__(self, display, folder, emu_dir, exe_name, has_fs, has_skip):
        super().__init__()
        self.folder = folder
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._apply_style(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        # Header
        top = QHBoxLayout(); top.setSpacing(10)
        name = QLabel(display)
        name.setStyleSheet(f"color:{THEME['text_primary']};font-size:14px;font-weight:700;background:transparent;")
        top.addWidget(name)
        top.addStretch()
        self.status = QLabel()
        self.status.setFixedHeight(20)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("font-size:13px;font-weight:700;padding:0 8px;border-radius:10px;background:transparent;")
        top.addWidget(self.status)
        root.addLayout(top)

        # Path
        pr = QHBoxLayout(); pr.setSpacing(8)
        self.path_input = QLineEdit()
        self.path_input.setFixedHeight(32)
        self.path_input.setPlaceholderText(str(_base_dir()/"emulators"/emu_dir/exe_name))
        self.path_input.setText(str(_base_dir()/"emulators"/emu_dir/exe_name))
        self.path_input.setStyleSheet(f"""
            QLineEdit {{
                background:rgba(255,255,255,0.05);
                border:none; border-radius:8px;
                color:{THEME['text_secondary']};font-size:13px;
                padding:0 10px;font-family:Consolas,monospace;
            }}
            QLineEdit:focus {{
                background:rgba(255,255,255,0.08);
            }}
        """)
        self.path_input.textChanged.connect(self._update_status)

        btn = QPushButton("…")
        btn.setFixedSize(32, 32)
        btn.setStyleSheet(f"""
            QPushButton {{
                background:rgba(255,255,255,0.08);border:none;
                border-radius:8px;color:{THEME['text_primary']};font-weight:700;
            }}
            QPushButton:hover{{background:rgba(255,255,255,0.14);}}
        """)
        btn.clicked.connect(self._browse)
        pr.addWidget(self.path_input, stretch=1)
        pr.addWidget(btn)
        root.addLayout(pr)

        # Options
        opts = QHBoxLayout(); opts.setSpacing(20)
        self.chk_fs   = ToggleSwitch(); self.chk_fs.setChecked(True);  self.chk_fs.setEnabled(has_fs)
        self.chk_skip = ToggleSwitch(); self.chk_skip.setChecked(False); self.chk_skip.setEnabled(has_skip)
        opts.addWidget(self._mini("Pantalla completa", self.chk_fs))
        opts.addWidget(self._mini("Saltar intro", self.chk_skip))
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(SCALE_OPTIONS)
        self.scale_combo.setFixedHeight(28)
        self.scale_combo.setStyleSheet(f"""
            QComboBox {{
                background:rgba(255,255,255,0.06);border:none;border-radius:8px;
                color:{THEME['text_secondary']};font-size:13px;padding:0 8px;min-width:120px;
            }}
            QComboBox::drop-down{{border:none;width:18px;}}
            QComboBox QAbstractItemView {{
                background:{THEME['bg_card']};color:{THEME['text_primary']};border-radius:8px;
                selection-background-color:{THEME['accent_dim']};
            }}
        """)
        opts.addWidget(self.scale_combo)
        opts.addStretch()
        root.addLayout(opts)

        # Extra args
        er = QHBoxLayout(); er.setSpacing(8)
        lbl = QLabel("Args extra")
        lbl.setFixedWidth(70)
        lbl.setStyleSheet(f"color:{THEME['text_dim']};font-size:13px;background:transparent;")
        self.extra_input = QLineEdit()
        self.extra_input.setFixedHeight(28)
        self.extra_input.setPlaceholderText("argumentos adicionales")
        self.extra_input.setStyleSheet(f"""
            QLineEdit {{
                background:rgba(255,255,255,0.05);border:none;border-radius:8px;
                color:{THEME['text_secondary']};font-size:13px;
                padding:0 10px;font-family:Consolas,monospace;
            }}
            QLineEdit:focus{{background:rgba(255,255,255,0.08);}}
        """)
        er.addWidget(lbl); er.addWidget(self.extra_input)
        root.addLayout(er)
        self._update_status()

    def _apply_style(self, ok: bool):
        if ok:
            self.setStyleSheet(f"EmulatorCard{{background:rgba(76,175,80,0.07);border-radius:14px;}}")
        else:
            self.setStyleSheet(f"EmulatorCard{{background:rgba(255,255,255,0.04);border-radius:14px;}}")

    def _mini(self, label, widget):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        hl = QHBoxLayout(w); hl.setContentsMargins(0,0,0,0); hl.setSpacing(8)
        l = QLabel(label)
        l.setStyleSheet(f"color:{THEME['text_secondary']};font-size:13px;background:transparent;")
        hl.addWidget(l); hl.addWidget(widget)
        return w

    def _browse(self):
        cur = self.path_input.text()
        start = str(Path(cur).parent) if cur and Path(cur).parent.exists() else "C:\\"
        path, _ = QFileDialog.getOpenFileName(self,"Seleccionar emulador",start,"Ejecutables (*.exe);;Todos (*)")
        if path: self.path_input.setText(path)

    def _update_status(self, *_):
        ok = Path(self.path_input.text()).exists()
        self._apply_style(ok)
        if ok:
            self.status.setText("● Listo")
            self.status.setStyleSheet("font-size:13px;font-weight:700;color:#4CAF50;padding:0 8px;border-radius:10px;background:rgba(76,175,80,0.12);")
        else:
            self.status.setText("Sin emulador")
            self.status.setStyleSheet(f"font-size:13px;font-weight:600;color:{THEME['text_dim']};padding:0 8px;border-radius:10px;background:transparent;")

    def get_config(self):
        return {"path":self.path_input.text().strip(),"fullscreen":self.chk_fs.isChecked(),
                "skip_intro":self.chk_skip.isChecked(),"scale":self.scale_combo.currentIndex(),
                "extra_args":self.extra_input.text().strip()}

    def set_config(self, cfg):
        if cfg.get("path"): self.path_input.setText(cfg["path"])
        self.chk_fs.setChecked(cfg.get("fullscreen",True))
        self.chk_skip.setChecked(cfg.get("skip_intro",False))
        self.scale_combo.setCurrentIndex(cfg.get("scale",0))
        self.extra_input.setText(cfg.get("extra_args",""))


# ── Settings screen ───────────────────────────────────────────────────────────

class SettingsScreen(QWidget):
    closed                 = pyqtSignal()
    personalize_requested  = pyqtSignal()
    music_settings_changed = pyqtSignal(bool, float)
    console_order_changed  = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background:{THEME['bg_main']};")
        self._cards: dict[str, EmulatorCard] = {}
        self._nav_items   = []
        self._nav_idx     = 0
        self._current_tab = 0
        self._section_key = "general"
        self._general_only = False
        self._nav_rows    = {}
        self._general_nav_items = []
        self._build_ui()
        self._load()
        self._refresh_nav_items()
        self._nav_highlight()

    def set_general_only(self, enabled: bool):
        self._general_only = enabled
        self._sidebar.setVisible(not enabled)
        if enabled:
            self._switch_to_section("general")
        self._nav_idx = 0
        self._refresh_nav_items()
        self._nav_highlight()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        hdr = QWidget()
        hdr.setFixedHeight(60)
        hdr.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hdr.setStyleSheet(f"background:transparent;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(28, 0, 28, 0); hl.setSpacing(12)

        t = QLabel("Ajustes")
        t.setStyleSheet(f"font-size:22px;font-weight:700;color:{THEME['text_primary']};"
                        f"background:transparent;")
        hl.addWidget(t)
        hl.addStretch()

        self.btn_close = FluentPushButton("Volver")
        self.btn_close.setFixedSize(90, 32)
        self.btn_close.clicked.connect(self.closed.emit)
        hl.addWidget(self.btn_close)
        root.addWidget(hdr)

        # Body
        body = QHBoxLayout()
        body.setContentsMargins(0,0,0,0); body.setSpacing(0)

        # Sidebar
        self._sidebar = QWidget()
        self._sidebar.setFixedWidth(230)
        self._sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._sidebar.setStyleSheet("background:transparent;")
        sb = QVBoxLayout(self._sidebar)
        sb.setContentsMargins(10, 16, 10, 16); sb.setSpacing(2)

        self._sidebar_btns: dict[str, QPushButton] = {}
        for key, icon, label in _SIDEBAR_SECTIONS:
            btn = self._make_nav_btn(icon, label)
            btn.clicked.connect(lambda _, k=key: self._switch_to_section(k))
            self._sidebar_btns[key] = btn
            sb.addWidget(btn)
        sb.addStretch()
        body.addWidget(self._sidebar)

        # Content
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background:transparent;")
        self._stack.addWidget(self._build_general_page())
        self._stack.addWidget(self._build_emulators_page())
        self._stack.addWidget(self._build_roms_page())
        self._stack.addWidget(self._build_consoles_page())
        body.addWidget(self._stack, stretch=1)
        root.addLayout(body, stretch=1)

        # Footer
        ftr = QWidget()
        ftr.setFixedHeight(52)
        ftr.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ftr.setStyleSheet("background:transparent;")
        fl = QHBoxLayout(ftr)
        fl.setContentsMargins(20,0,20,0); fl.setSpacing(10)

        try:
            from controller_hints import ControllerHints as CH
            self._footer_hints = CH([("LS","Navegar"),("X","Activar"),("O","Volver"),("T","Guardar")])
            self._footer_hints.setStyleSheet("background:transparent;")
            fl.addWidget(self._footer_hints, stretch=1)
        except Exception:
            fl.addStretch()

        self.btn_save = PrimaryPushButton("Guardar")
        self.btn_save.setFixedSize(120, 36)
        self.btn_save.clicked.connect(self._save)
        fl.addWidget(self.btn_save)
        root.addWidget(ftr)

        self._switch_to_section("general")

    def _make_nav_btn(self, icon: Icon, label: str) -> QPushButton:
        btn = QPushButton(f"  {label}")
        btn.setIcon(ui_kit.icon(icon))
        btn.setIconSize(QSize(17, 17))
        btn.setCheckable(True)
        btn.setFixedHeight(42)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background:transparent; border:none; border-radius:10px;
                color:{THEME['text_dim']}; font-size:14px; font-weight:600;
                text-align:left; padding-left:14px;
            }}
            QPushButton:checked {{
                background:rgba(255,255,255,0.09);
                color:{THEME['text_primary']};
                font-weight:700;
            }}
            QPushButton:hover:!checked {{
                background:rgba(255,255,255,0.05);
                color:{THEME['text_secondary']};
            }}
        """)
        return btn

    def _switch_to_section(self, key: str):
        keys = [s[0] for s in _SIDEBAR_SECTIONS]
        if key not in keys: return
        idx = keys.index(key)
        self._stack.setCurrentIndex(idx)
        self._section_key = key
        self._current_tab = idx
        for k, btn in self._sidebar_btns.items():
            btn.setChecked(k == key)
        self._nav_idx = 0
        self._refresh_nav_items()
        self._nav_highlight()

    # ── Pages ─────────────────────────────────────────────────────────────────

    def _build_general_page(self) -> QWidget:
        page = QWidget(); page.setStyleSheet("background:transparent;")
        outer = QVBoxLayout(page); outer.setContentsMargins(0,0,0,0)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setStyleSheet(_scroll_style())
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._general_scroll = sc

        c = QWidget(); c.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(c)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(6)

        self._general_nav_items = []
        self._nav_rows = {}

        # SONIDO
        lay.addWidget(_sec("Sonido"))
        self.chk_sound  = ToggleSwitch(); self.chk_sound.setChecked(True)
        self.chk_vsound = ToggleSwitch(); self.chk_vsound.setChecked(True)
        grp = _Group()
        grp.add(self._row("Sonidos de interfaz",     self.chk_sound,  "Clics y efectos al navegar"))
        grp.add(self._row("Sonido del video",  self.chk_vsound, "Se escucha el video de vista previa"))
        lay.addWidget(grp)
        self._general_nav_items += [(self.chk_sound,"check"),(self.chk_vsound,"check")]

        lay.addSpacing(10)

        # MÚSICA
        lay.addWidget(_sec("Música"))
        self.chk_music = ToggleSwitch(); self.chk_music.setChecked(True)
        self.music_vol_slider, self.music_vol_val = self._slider(50)
        self.btn_music_toggle = QPushButton("Pausar música")
        self.btn_music_toggle.setFixedSize(140, 30)
        self.btn_music_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_music_toggle.setStyleSheet(self._ghost_btn())
        self.btn_music_toggle.clicked.connect(self._on_music_toggle_btn)
        grp2 = _Group()
        grp2.add(self._row("Música de fondo",   self.chk_music, "Canciones mientras navegas"))
        grp2.add(self._slider_row("Volumen",    self.music_vol_slider, self.music_vol_val))
        grp2.add(self._row("Pausar / Reanudar", self.btn_music_toggle))
        lay.addWidget(grp2)
        self._general_nav_items += [(self.chk_music,"check"),(self.music_vol_slider,"slider")]

        lay.addSpacing(10)

        # VIDEO PREVIEW
        lay.addWidget(_sec("Video de vista previa"))
        self.chk_vpreview = ToggleSwitch(); self.chk_vpreview.setChecked(True)
        self.delay_slider, self.delay_val = self._slider(20, fmt=lambda v: f"{v/10:.1f}s")
        self.delay_slider.setRange(5, 50)
        grp3 = _Group()
        grp3.add(self._row("Video de vista previa",             self.chk_vpreview, "Se reproduce al quedarte en un juego"))
        grp3.add(self._slider_row("Espera antes de reproducir", self.delay_slider, self.delay_val))
        lay.addWidget(grp3)
        self._general_nav_items += [(self.chk_vpreview,"check"),(self.delay_slider,"slider")]

        lay.addSpacing(10)

        # INICIO
        lay.addWidget(_sec("Inicio"))
        self.chk_intro      = ToggleSwitch(); self.chk_intro.setChecked(True)
        self.chk_kiosk      = ToggleSwitch(); self.chk_kiosk.setChecked(False)
        self.intro_vol_slider, self.intro_vol_val = self._slider(70)
        grp4 = _Group()
        grp4.add(self._row("Video de inicio",   self.chk_intro,      "Animación al arrancar"))
        grp4.add(self._slider_row("Volumen del video de inicio", self.intro_vol_slider, self.intro_vol_val))
        grp4.add(self._row("Modo kiosco",      self.chk_kiosk,      "Sólo Manor Arcade en pantalla"))
        lay.addWidget(grp4)
        self._general_nav_items += [
            (self.chk_intro,"check"),(self.intro_vol_slider,"slider"),
            (self.chk_kiosk,"check"),
        ]

        lay.addSpacing(10)

        # APARIENCIA
        lay.addWidget(_sec("Apariencia"))
        self.btn_personalize = QPushButton("Personalizar…")
        self.btn_personalize.setFixedSize(150, 36)
        self.btn_personalize.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_personalize.setStyleSheet(self._ghost_btn())
        self.btn_personalize.clicked.connect(self.personalize_requested.emit)
        grp5 = _Group()
        grp5.add(self._row("Colores, fondo y portadas", self.btn_personalize,
                           "Los cambios se ven al momento"))
        lay.addWidget(grp5)
        self._general_nav_items.append((self.btn_personalize, "button"))

        lay.addStretch()
        sc.setWidget(c)
        outer.addWidget(sc, stretch=1)
        return page

    def _build_emulators_page(self) -> QWidget:
        page = QWidget(); page.setStyleSheet("background:transparent;")
        lay  = QVBoxLayout(page); lay.setContentsMargins(16,12,16,12); lay.setSpacing(8)

        note = QLabel("  Configura la ruta de cada emulador. El indicador verde confirma que está listo.")
        note.setWordWrap(True)
        note.setFixedHeight(34)
        note.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        note.setStyleSheet(f"""
            background:rgba(255,255,255,0.04); border-radius:10px;
            color:{THEME['text_dim']}; font-size:13px; padding:0 4px;
        """)
        lay.addWidget(note)

        sc = QScrollArea(); sc.setWidgetResizable(True)
        sc.setStyleSheet(_scroll_style())
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        c = QWidget(); c.setStyleSheet("background:transparent;")
        cl = QVBoxLayout(c); cl.setContentsMargins(0,0,4,0); cl.setSpacing(6)
        for display, folder, emu_dir, exe, has_fs, has_skip in SYSTEMS:
            card = EmulatorCard(display, folder, emu_dir, exe, has_fs, has_skip)
            self._cards[folder] = card
            cl.addWidget(card)
        cl.addStretch()
        sc.setWidget(c)
        lay.addWidget(sc, stretch=1)
        return page

    def _build_roms_page(self) -> QWidget:
        import subprocess
        page = QWidget(); page.setStyleSheet("background:transparent;")
        outer = QVBoxLayout(page); outer.setContentsMargins(0,0,0,0)
        sc = QScrollArea(); sc.setWidgetResizable(True)
        sc.setStyleSheet(_scroll_style())
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        c = QWidget(); c.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(c); lay.setContentsMargins(20,16,20,16); lay.setSpacing(4)

        roms_root = _base_dir() / "roms"
        info = QLabel(f"Carpeta de juegos:  {roms_root}")
        info.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        info.setStyleSheet(f"""
            background:rgba(255,255,255,0.05); border-radius:10px;
            color:{THEME['text_secondary']}; font-size:13px;
            font-family:Consolas,monospace; padding:8px 12px;
        """)
        lay.addWidget(info)
        lay.addSpacing(8)

        for display, folder, _, _, _, _ in SYSTEMS:
            fp = _base_dir() / "roms" / folder
            exists = fp.exists()
            roms   = []
            if exists:
                try: roms = [f for f in fp.iterdir() if f.is_file()]
                except Exception: pass

            row = QWidget()
            row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            row.setFixedHeight(48)
            row.setStyleSheet(f"background:rgba(255,255,255,0.04);border-radius:10px;")
            rl = QHBoxLayout(row); rl.setContentsMargins(14,0,10,0); rl.setSpacing(10)

            color = "#4CAF50" if (exists and roms) else (THEME['text_dim'] if not exists else "#E8A020")
            dot = QLabel("●"); dot.setFixedWidth(12)
            dot.setStyleSheet(f"color:{color};font-size:11px;background:transparent;")
            rl.addWidget(dot)

            nm = QLabel(display); nm.setFixedWidth(150)
            nm.setStyleSheet(f"color:{THEME['text_primary']};font-size:13px;font-weight:600;background:transparent;")
            rl.addWidget(nm)

            pl = QLabel(f"roms/{folder}/")
            pl.setStyleSheet(f"color:{THEME['text_dim']};font-size:13px;font-family:Consolas,monospace;background:transparent;")
            rl.addWidget(pl, stretch=1)

            if exists and roms:
                cnt = QLabel(f"{len(roms)} ROMs")
                cnt.setStyleSheet("color:#4CAF50;font-size:13px;font-weight:600;background:transparent;")
            elif exists:
                cnt = QLabel("Vacía")
                cnt.setStyleSheet(f"color:{THEME['text_dim']};font-size:13px;background:transparent;")
            else:
                cnt = QLabel("—")
                cnt.setStyleSheet(f"color:{THEME['text_dim']};font-size:13px;background:transparent;")
            cnt.setFixedWidth(68)
            rl.addWidget(cnt)

            btn_f = QPushButton()
            btn_f.setIcon(ui_kit.icon(Icon.FOLDER))
            btn_f.setToolTip("Abrir carpeta")
            btn_f.setFixedSize(30, 30)
            btn_f.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_f.setStyleSheet(f"""
                QPushButton{{background:rgba(255,255,255,0.07);border:none;border-radius:8px;font-size:14px;}}
                QPushButton:hover{{background:rgba(255,255,255,0.14);}}
            """)
            fpp = str(fp)
            btn_f.clicked.connect(lambda _,p=fpp:(Path(p).mkdir(parents=True,exist_ok=True),
                                                   subprocess.Popen(f'explorer "{p}"',shell=True)))
            rl.addWidget(btn_f)
            lay.addWidget(row)

        lay.addStretch()
        sc.setWidget(c)
        outer.addWidget(sc, stretch=1)
        return page

    def _build_consoles_page(self) -> QWidget:
        from system_carousel import CONSOLES
        page = QWidget(); page.setStyleSheet("background:transparent;")
        outer = QVBoxLayout(page); outer.setContentsMargins(20, 16, 20, 16); outer.setSpacing(12)

        title = QLabel("Orden de consolas")
        title.setStyleSheet(f"color:{THEME['text_primary']};font-size:14px;font-weight:700;background:transparent;")
        outer.addWidget(title)

        hint = QLabel("Arrastra las consolas para acomodarlas a tu gusto.")
        hint.setStyleSheet(f"color:{THEME['text_dim']};font-size:13px;background:transparent;")
        outer.addWidget(hint)

        # Lista con todos los sistemas (sin favorites/recent)
        all_systems = list(CONSOLES)
        saved_order = load_settings().get("console_order", [])
        if saved_order:
            key_map = {f: (n, f) for n, f in all_systems}
            ordered = [key_map[f] for f in saved_order if f in key_map]
            remaining = [s for s in all_systems if s[1] not in saved_order]
            all_systems = ordered + remaining

        self._console_list = QListWidget()
        self._console_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self._console_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._console_list.setSpacing(2)
        self._console_list.setStyleSheet(f"""
            QListWidget {{
                background: transparent;
                border: none;
                outline: none;
            }}
            QListWidget::item {{
                background: rgba(255,255,255,0.05);
                border-radius: 10px;
                color: {THEME['text_primary']};
                font-size: 13px;
                font-weight: 600;
                padding: 0 14px;
                height: 44px;
            }}
            QListWidget::item:selected {{
                background: {THEME['accent_dim']};
                color: {THEME['accent']};
            }}
            QListWidget::item:hover {{
                background: rgba(255,255,255,0.09);
            }}
        """)

        for name, folder in all_systems:
            item = QListWidgetItem(f"  ⠿  {name}")
            item.setData(Qt.ItemDataRole.UserRole, folder)
            item.setSizeHint(QSize(0, 48))
            self._console_list.addItem(item)

        outer.addWidget(self._console_list, stretch=1)

        btn_save = QPushButton("Guardar orden")
        btn_save.setFixedHeight(40)
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.setStyleSheet(f"""
            QPushButton {{
                background: {THEME['accent_dim']}; border: none; border-radius: 10px;
                color: {THEME['accent']}; font-size: 13px; font-weight: 700;
            }}
            QPushButton:hover {{ background: {THEME.rgba('accent', 0.25)}; }}
        """)
        btn_save.clicked.connect(self._save_console_order)
        outer.addWidget(btn_save)

        btn_reset = QPushButton("Restablecer orden predeterminado")
        btn_reset.setFixedHeight(36)
        btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset.setStyleSheet(f"""
            QPushButton {{
                background: transparent; border: none;
                color: {THEME['text_dim']}; font-size: 12px;
            }}
            QPushButton:hover {{ color: {THEME['text_secondary']}; }}
        """)
        btn_reset.clicked.connect(self._reset_console_order)
        outer.addWidget(btn_reset)

        return page

    def _save_console_order(self):
        order = []
        for i in range(self._console_list.count()):
            folder = self._console_list.item(i).data(Qt.ItemDataRole.UserRole)
            order.append(folder)
        data = load_settings()
        data["console_order"] = order
        save_settings(data)
        self.console_order_changed.emit()
        btn = self.sender()
        if btn:
            original = btn.text()
            btn.setText("Guardado")
            QTimer.singleShot(1500, lambda: btn.setText(original))

    def _reset_console_order(self):
        data = load_settings()
        data.pop("console_order", None)
        save_settings(data)
        from system_carousel import CONSOLES
        self._console_list.clear()
        all_systems = list(CONSOLES)
        for name, folder in all_systems:
            item = QListWidgetItem(f"  ⠿  {name}")
            item.setData(Qt.ItemDataRole.UserRole, folder)
            item.setSizeHint(QSize(0, 48))
            self._console_list.addItem(item)

    # ── Row helpers ───────────────────────────────────────────────────────────

    def _row(self, label: str, widget, sublabel: str = "") -> QWidget:
        row = QWidget()
        row.setFixedHeight(56 if sublabel else 48)
        row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row.setStyleSheet("background:transparent;")
        rl = QHBoxLayout(row); rl.setContentsMargins(18,0,18,0); rl.setSpacing(12)
        col = QVBoxLayout(); col.setSpacing(2)
        lbl = QLabel(label)
        lbl.setStyleSheet(f"color:{THEME['text_primary']};font-size:14px;font-weight:600;background:transparent;")
        col.addWidget(lbl)
        if sublabel:
            sub = QLabel(sublabel)
            sub.setStyleSheet(f"color:{THEME['text_dim']};font-size:13px;background:transparent;")
            col.addWidget(sub)
        rl.addLayout(col, stretch=1)
        rl.addWidget(widget)
        row._label = lbl
        self._nav_rows[id(widget)] = row
        return row

    def _slider_row(self, label: str, slider, val_lbl) -> QWidget:
        row = QWidget()
        row.setFixedHeight(64)
        row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row.setStyleSheet("background:transparent;")
        rl = QVBoxLayout(row); rl.setContentsMargins(18,10,18,10); rl.setSpacing(6)
        top = QHBoxLayout(); top.setSpacing(8)
        lbl = QLabel(label)
        lbl.setStyleSheet(f"color:{THEME['text_primary']};font-size:14px;font-weight:600;background:transparent;")
        top.addWidget(lbl, stretch=1)
        top.addWidget(val_lbl)
        rl.addLayout(top)
        rl.addWidget(slider)
        row._label = lbl
        self._nav_rows[id(slider)] = row
        return row

    def _slider(self, default: int, fmt=None):
        vl = QLabel(f"{default}%" if fmt is None else fmt(default))
        vl.setFixedWidth(38)
        vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        vl.setStyleSheet(f"color:{THEME['accent']};font-size:13px;font-weight:700;background:transparent;")
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(0, 100); sl.setValue(default)
        sl.setStyleSheet(self._slider_style())
        if fmt is None:
            sl.valueChanged.connect(lambda v: vl.setText(f"{v}%"))
        else:
            sl.valueChanged.connect(lambda v, f=fmt: vl.setText(f(v)))
        return sl, vl

    def _slider_style(self) -> str:
        return f"""
            QSlider::groove:horizontal{{background:rgba(255,255,255,0.10);height:4px;border-radius:2px;}}
            QSlider::handle:horizontal{{background:{THEME['accent']};width:14px;height:14px;border-radius:7px;margin:-5px 0;}}
            QSlider::sub-page:horizontal{{background:{THEME['accent']};border-radius:2px;}}
        """

    def _slider_style_active(self) -> str:
        return f"""
            QSlider::groove:horizontal{{background:{THEME.rgba('accent', 0.25)};height:4px;border-radius:2px;}}
            QSlider::handle:horizontal{{background:#fff;width:16px;height:16px;border-radius:8px;margin:-6px 0;}}
            QSlider::sub-page:horizontal{{background:{THEME['accent']};border-radius:2px;}}
        """

    def _ghost_btn(self) -> str:
        return f"""
            QPushButton{{background:rgba(255,255,255,0.08);border:none;border-radius:8px;
            color:{THEME['text_secondary']};font-size:13px;font-weight:600;}}
            QPushButton:hover{{background:rgba(255,255,255,0.14);color:{THEME['text_primary']};}}
        """

    # ── Load / Save ───────────────────────────────────────────────────────────

    def _load(self):
        data = load_settings()
        emus = data.get("emulators", {})
        for f, card in self._cards.items():
            if f in emus: card.set_config(emus[f])
        g = data.get("general", {})
        self.chk_sound.setChecked(g.get("sound", True))
        self.chk_vsound.setChecked(g.get("video_sound", True))
        self.chk_music.setChecked(g.get("music_enabled", True))
        self.music_vol_slider.setValue(int(g.get("music_volume", 0.5)*100))
        self.chk_vpreview.setChecked(g.get("video_preview", True))
        self.chk_intro.setChecked(g.get("intro", True))
        self.intro_vol_slider.setValue(int(g.get("intro_volume", 0.7)*100))
        self.delay_slider.setValue(int(g.get("video_delay", 2.0)*10))
        self.chk_kiosk.setChecked(g.get("kiosk", False))

    def _save(self):
        data = load_settings()
        data["emulators"] = {f: c.get_config() for f, c in self._cards.items()}
        data["general"]   = {
            "sound": self.chk_sound.isChecked(), "video_sound": self.chk_vsound.isChecked(),
            "music_enabled": self.chk_music.isChecked(),
            "music_volume": self.music_vol_slider.value()/100,
            "video_preview": self.chk_vpreview.isChecked(),
            "intro": self.chk_intro.isChecked(),
            "intro_volume": self.intro_vol_slider.value()/100,
            "auto_scrape": data.get("general", {}).get("auto_scrape", True),
            "video_delay": self.delay_slider.value()/10,
            "kiosk": self.chk_kiosk.isChecked(),
        }
        save_settings(data)
        mw = self.window()
        if hasattr(mw, "_kiosk_enabled"):
            kk = self.chk_kiosk.isChecked()
            if kk and not mw._kiosk_enabled: mw._enable_kiosk()
            elif not kk and mw._kiosk_enabled: mw._disable_kiosk()
        self.music_settings_changed.emit(self.chk_music.isChecked(), self.music_vol_slider.value()/100)
        self._toast()

    def _toast(self):
        InfoBar.success(
            title="Ajustes guardados",
            content="",
            orient=Qt.Orientation.Horizontal,
            isClosable=False,
            position=InfoBarPosition.BOTTOM,
            duration=2400,
            parent=self,
        )

    def _on_music_toggle_btn(self):
        try:
            from PyQt6.QtMultimedia import QMediaPlayer
            mw = self.window()
            if hasattr(mw, "_music"):
                mp = mw._music
                if mp._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                    mp._player.pause(); self.btn_music_toggle.setText("Reanudar música")
                else:
                    mp._player.play(); self.btn_music_toggle.setText("Pausar música")
        except Exception: pass

    # ── Gamepad nav ───────────────────────────────────────────────────────────

    def handle_gamepad_button(self, button: str):
        if button == "BACK":    self.closed.emit()
        elif button == "ACCEPT": self._nav_activate()
        elif button == "FAVORITE": self._save()

    def handle_gamepad_move(self, direction: str):
        if self._nav_items and direction in ("LEFT","RIGHT"):
            w, wt = self._nav_items[self._nav_idx]
            if wt == "slider":
                w.setValue(w.value() + (-1 if direction=="LEFT" else 1)); return
        if direction == "UP":
            self._nav_idx = max(0, self._nav_idx-1); self._nav_highlight()
        elif direction == "DOWN":
            self._nav_idx = min(len(self._nav_items)-1, self._nav_idx+1); self._nav_highlight()
        elif direction == "LEFT":  self._switch_section(-1)
        elif direction == "RIGHT": self._switch_section(1)

    def _switch_section(self, delta: int):
        if self._general_only: return
        keys = [s[0] for s in _SIDEBAR_SECTIONS]
        new  = max(0, min(len(keys)-1, self._current_tab+delta))
        if new != self._current_tab: self._switch_to_section(keys[new])

    def _switch_tab(self, delta: int): self._switch_section(delta)

    def _refresh_nav_items(self):
        base = list(self._general_nav_items) if self._current_tab == 0 else []
        if hasattr(self,"btn_close") and self.btn_close.isVisible():
            base.append((self.btn_close,"action"))
        if hasattr(self,"btn_save"):
            base.append((self.btn_save,"action"))
        self._nav_items = base

    def _nav_highlight(self):
        active_row = None
        for i, (w, wt) in enumerate(self._nav_items):
            on  = (i == self._nav_idx)
            row = self._nav_rows.get(id(w))
            if row:
                if on:
                    row.setStyleSheet(f"background:rgba(255,255,255,0.06);border-radius:10px;")
                    if hasattr(row,"_label"):
                        row._label.setStyleSheet(f"color:{THEME['accent']};font-size:14px;font-weight:700;background:transparent;")
                    active_row = row
                else:
                    row.setStyleSheet("background:transparent;")
                    if hasattr(row,"_label"):
                        row._label.setStyleSheet(f"color:{THEME['text_primary']};font-size:14px;font-weight:600;background:transparent;")
            if wt == "slider":
                w.setStyleSheet(self._slider_style_active() if on else self._slider_style())
            elif wt == "action":
                is_save = (w is self.btn_save)
                if on:
                    if is_save:
                        w.setStyleSheet(f"QPushButton{{background:{THEME['accent_hover']};border:none;border-radius:10px;color:{THEME['on_accent']};font-size:14px;font-weight:800;}}")
                    else:
                        w.setStyleSheet(f"QPushButton{{background:rgba(255,255,255,0.14);border:none;border-radius:10px;color:{THEME['text_primary']};font-size:13px;font-weight:600;}}")
                else:
                    if is_save:
                        w.setStyleSheet(f"QPushButton{{background:{THEME['accent']};border:none;border-radius:10px;color:{THEME['on_accent']};font-size:14px;font-weight:800;}}QPushButton:hover{{background:{THEME['accent_hover']};}}")
                    else:
                        w.setStyleSheet(f"QPushButton{{background:rgba(255,255,255,0.08);border:none;border-radius:10px;color:{THEME['text_secondary']};font-size:13px;font-weight:600;}}QPushButton:hover{{background:rgba(255,255,255,0.13);color:{THEME['text_primary']};}}")

        if active_row and self._current_tab == 0:
            QTimer.singleShot(0, lambda: self._general_scroll.ensureWidgetVisible(active_row, 0, 60))

    def _nav_activate(self):
        if not self._nav_items: return
        w, wt = self._nav_items[self._nav_idx]
        if wt == "check": w.setChecked(not w.isChecked()); w.update()
        elif wt in ("button","action"): w.click()

    # ── Compat ────────────────────────────────────────────────────────────────

    def _chk(self, txt: str, checked: bool) -> ToggleSwitch:
        c = ToggleSwitch(); c.setChecked(checked); return c

    def _btn(self, txt: str, secondary=False) -> QPushButton:
        b = QPushButton(txt)
        if not secondary:
            b.setStyleSheet(f"QPushButton{{background:{THEME['accent']};border:none;border-radius:10px;color:{THEME['on_accent']};font-size:14px;font-weight:800;padding:8px 18px;}}QPushButton:hover{{background:{THEME['accent_hover']};}}")
        else:
            b.setStyleSheet(f"QPushButton{{background:rgba(255,255,255,0.07);border:none;border-radius:10px;color:{THEME['text_dim']};font-size:14px;padding:8px 14px;}}QPushButton:hover{{background:rgba(255,255,255,0.12);}}")
        return b


# ── Helpers ───────────────────────────────────────────────────────────────────

def _scroll_style() -> str:
    return """
        QScrollArea{background:transparent;border:none;}
        QScrollBar:vertical{background:transparent;width:4px;border-radius:2px;margin:0;}
        QScrollBar::handle:vertical{background:rgba(255,255,255,0.15);border-radius:2px;min-height:30px;}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
    """


def _sec(title: str) -> QLabel:
    """Header de sección — solo texto, sin barras ni líneas."""
    l = QLabel(title)
    l.setStyleSheet(
        "color:rgba(255,255,255,0.62);font-size:14px;font-weight:700;"
        "background:transparent;padding:0 4px 4px 4px;")
    return l


class _Group(QWidget):
    """Bloque de filas con fondo fill — sin ningún borde."""

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background:rgba(255,255,255,0.05);border-radius:14px;")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 4, 0, 4)
        self._lay.setSpacing(0)

    def add(self, row: QWidget):
        if self._lay.count() > 0:
            sep = QWidget()
            sep.setFixedHeight(1)
            sep.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            sep.setStyleSheet("background:rgba(255,255,255,0.04);")
            self._lay.addWidget(sep)
        self._lay.addWidget(row)
