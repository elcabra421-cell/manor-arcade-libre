"""
theme_manager.py — Apariencia personalizable de Manor Arcade.

El usuario elige unas pocas cosas (color, tono, fondo, tamaño…) y de ahí se
calcula toda la paleta. Las pantallas leen los colores con THEME['clave'],
THEME.rgba('clave', alfa) o THEME.qcolor('clave', alfa).

Los cambios se aplican en vivo: restyle_app() sustituye los colores viejos por
los nuevos en las hojas de estilo ya creadas, sin reiniciar.
"""
import colorsys
import json
import os
import re
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QColor


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


THEME_FILE = _base_dir() / "data" / "theme.json"

# ── Opciones que ve el usuario ────────────────────────────────────────────────

ACCENTS = [
    ("Dorado",     "#D4AF37"), ("Mandarina", "#FF8C5A"), ("Coral",  "#FF6B6B"),
    ("Rosa",       "#FF6FB1"), ("Violeta",   "#B388FF"), ("Índigo", "#8B9CFF"),
    ("Azul",       "#4DA3FF"), ("Turquesa",  "#35C9D6"), ("Menta",  "#6FD99A"),
    ("Lima",       "#B5DB4C"), ("Perla",     "#E3E8F4"),
]

TONES = {
    "noche":   ("Noche",   "#0C0F18"),
    "carbon":  ("Carbón",  "#131417"),
    "oceano":  ("Océano",  "#08151F"),
    "bosque":  ("Bosque",  "#0B1712"),
    "ciruela": ("Ciruela", "#150E1D"),
    "cacao":   ("Cacao",   "#18110D"),
    "negro":   ("Negro",   "#040405"),
}

BACKGROUNDS = {
    "glow":  "Degradado",
    "plain": "Liso",
    "cover": "Portada del juego",
    "image": "Mi imagen",
}

CARD_SIZES = {"s": "Chicas", "m": "Medianas", "l": "Grandes"}
CORNERS    = {"square": "Rectas", "soft": "Suaves", "round": "Redondas"}

DEFAULTS = {
    "accent":       "#D4AF37",
    "tone":         "noche",
    "background":   "glow",
    "image":        "",
    "dim":          60,        # % de oscurecido sobre portada / imagen
    "card_size":    "m",
    "corners":      "soft",
    "show_details": True,
    "show_titles":  True,
    "show_hints":   True,
    "hide_empty":   False,
}

# Temas de versiones anteriores → (color, tono) equivalentes, para que nadie
# pierda su apariencia al actualizar.
_OLD_THEMES = {
    "gold":    ("#D4AF37", "noche"),   "glass":    ("#8B9CFF", "noche"),
    "minimal": ("#E3E8F4", "carbon"),  "sunset":   ("#FF8C5A", "ciruela"),
    "forest":  ("#6FD99A", "bosque"),  "ocean":    ("#4FC3E8", "oceano"),
    "castle":  ("#C8A44A", "noche"),   "vicecity": ("#FF4FA3", "ciruela"),
    "coaster": ("#FFD100", "noche"),   "fnaf2":    ("#FF6A33", "cacao"),
    "bowser":  ("#FF8A1F", "cacao"),   "princess_quest": ("#C77BFF", "ciruela"),
}

_COLOR_PREFS = {"accent", "tone"}


# ── Cálculo de la paleta ──────────────────────────────────────────────────────

def _hex(c: QColor) -> str:
    return c.name().upper()


def _lift(base: QColor, amount: float) -> QColor:
    """Aclara `base` sumando luminosidad (0-1) y conservando su matiz."""
    h, s, l, _ = base.getHslF()
    return QColor.fromHslF(max(h, 0.0), s * 0.92, min(1.0, l + amount))


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(round(a.red()   + (b.red()   - a.red())   * t),
                  round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue()  + (b.blue()  - a.blue())  * t))


def _luminance(c: QColor) -> float:
    def f(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c.redF()) + 0.7152 * f(c.greenF()) + 0.0722 * f(c.blueF())


def accent_from_hue(hue: int) -> str:
    """Color propio a partir de un matiz 0-359, siempre legible sobre oscuro."""
    r, g, b = colorsys.hls_to_rgb((hue % 360) / 360, 0.70, 0.88)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def hue_of(color: str) -> int:
    return max(0, QColor(color).hslHue())


def build_palette(accent: str, tone: str) -> dict:
    ac = QColor(accent)
    bg = QColor(TONES.get(tone, TONES["noche"])[1])
    white, black = QColor(255, 255, 255), QColor(0, 0, 0)

    base = {
        "bg_main":       _hex(bg),
        "bg_panel":      _hex(_lift(bg, 0.030)),
        "bg_card":       _hex(_lift(bg, 0.065)),
        "bg_card_hover": _hex(_lift(bg, 0.115)),
        "accent":        _hex(ac),
        "accent_hover":  _hex(_mix(ac, white, 0.22)),
        "accent_dark":   _hex(_mix(ac, black, 0.24)),
        "on_accent":     "#0A0C11" if _luminance(ac) > 0.18 else "#FCFDFF",
    }
    a = f"{ac.red()},{ac.green()},{ac.blue()}"
    return {
        **base,
        "accent_dim":     f"rgba({a},0.16)",
        "border":         f"rgba({a},0.26)",
        "selection_glow": f"rgba({a},0.45)",
        "text_primary":   "#F4F6FB",
        "text_secondary": "rgba(244,246,251,0.74)",
        "text_dim":       "rgba(244,246,251,0.50)",
        "border_card":    "rgba(255,255,255,0.08)",
        "gradient_bg":    ("qlineargradient(x1:0,y1:0,x2:0,y2:1, "
                           f"stop:0 {base['bg_panel']}, stop:1 {base['bg_main']})"),
        "font_family":    "'Segoe UI', sans-serif",
        "font_family_ui": "'Segoe UI', sans-serif",
        "card_radius":    "14px",
        "panel_radius":   "20px",
    }


_BASE_KEYS = ("bg_main", "bg_panel", "bg_card", "bg_card_hover",
              "accent", "accent_hover", "accent_dark", "on_accent")


def _rgb(hex_color: str) -> tuple[int, int, int]:
    c = QColor(hex_color)
    return c.red(), c.green(), c.blue()


def make_restyler(old: dict, new: dict):
    """Devuelve f(qss) que cambia los colores de `old` por los de `new`."""
    table: dict[str, str] = {}
    for k in _BASE_KEYS:
        if old[k] != new[k]:
            table[old[k]] = new[k]
            table["rgba(%d,%d,%d," % _rgb(old[k])] = "rgba(%d,%d,%d," % _rgb(new[k])
    if not table:
        return None
    rx = re.compile("|".join(re.escape(s) for s in sorted(table, key=len, reverse=True)))
    return lambda qss: rx.sub(lambda m: table[m.group(0)], qss)


# ── Gestor ────────────────────────────────────────────────────────────────────

class ThemeManager(QObject):
    """Preferencias de apariencia + paleta calculada. Usar la instancia THEME."""
    changed = pyqtSignal(object)        # set con los nombres que cambiaron

    def __init__(self):
        super().__init__()
        self._prefs   = self._load()
        self._palette = build_palette(self._prefs["accent"], self._prefs["tone"])
        self._save_timer: QTimer | None = None

    # ── Persistencia ──────────────────────────────────────────────────────────

    def _load(self) -> dict:
        prefs = dict(DEFAULTS)
        try:
            data = json.loads(THEME_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return prefs
        if not isinstance(data, dict):
            return prefs
        if "theme" in data and "accent" not in data:
            prefs["accent"], prefs["tone"] = _OLD_THEMES.get(
                data["theme"], (DEFAULTS["accent"], DEFAULTS["tone"]))
            return prefs
        for k, default in DEFAULTS.items():
            if type(data.get(k)) is type(default):
                prefs[k] = data[k]
        # Un archivo editado a mano no debe impedir que arranque el launcher
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", prefs["accent"]):
            prefs["accent"] = DEFAULTS["accent"]
        for k, valid in (("tone", TONES), ("background", BACKGROUNDS),
                         ("card_size", CARD_SIZES), ("corners", CORNERS)):
            if prefs[k] not in valid:
                prefs[k] = DEFAULTS[k]
        prefs["dim"] = max(0, min(100, prefs["dim"]))
        return prefs

    def save(self):
        if self._save_timer:
            self._save_timer.stop()
        try:
            THEME_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = THEME_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._prefs, indent=2, ensure_ascii=False),
                           encoding="utf-8")
            tmp.replace(THEME_FILE)
        except OSError as e:
            print(f"[APARIENCIA] No se pudo guardar: {e}")

    def _save_soon(self):
        if self._save_timer is None:
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.setInterval(400)
            self._save_timer.timeout.connect(self.save)
        self._save_timer.start()

    # ── Preferencias ──────────────────────────────────────────────────────────

    def pref(self, name: str):
        return self._prefs[name]

    def prefs(self) -> dict:
        return dict(self._prefs)

    def set(self, **values):
        diff = {k for k, v in values.items() if k in DEFAULTS and self._prefs[k] != v}
        if not diff:
            return
        old = self._palette
        for k in diff:
            self._prefs[k] = values[k]
        if diff & _COLOR_PREFS:
            self._palette = build_palette(self._prefs["accent"], self._prefs["tone"])
            restyle_app(old, self._palette)
        self._save_soon()
        self.changed.emit(diff)

    def reset(self):
        self.set(**DEFAULTS)

    # ── Paleta ────────────────────────────────────────────────────────────────

    @property
    def colors(self) -> dict:
        return self._palette

    def __getitem__(self, key: str):
        return self._palette[key]

    def rgba(self, key: str, alpha) -> str:
        """Color de la paleta con transparencia, listo para QSS."""
        return "rgba(%d,%d,%d,%s)" % (*_rgb(self._palette[key]), alpha)

    def qcolor(self, key: str, alpha: int = 255) -> QColor:
        c = QColor(self._palette[key])
        c.setAlpha(alpha)
        return c

    @property
    def cover_radius(self) -> int:
        return {"square": 3, "soft": 12, "round": 22}[self._prefs["corners"]]


def apply_fluent_accent():
    """Sincroniza el color de los controles de qfluentwidgets."""
    try:
        from qfluentwidgets import setThemeColor
        setThemeColor(QColor(THEME["accent"]), save=False)
    except Exception as e:
        print(f"[APARIENCIA] Fluent: {e}")


def restyle_app(old: dict, new: dict):
    """Aplica la paleta nueva a todas las ventanas ya construidas."""
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance()
    fix = make_restyler(old, new)
    if app is None or fix is None:
        return
    tops = [w for w in app.topLevelWidgets() if w.isVisible()]
    for w in tops:
        w.setUpdatesEnabled(False)
    try:
        if old["accent"] != new["accent"]:
            apply_fluent_accent()
        for w in app.allWidgets():
            qss = w.styleSheet()
            if qss:
                fresh = fix(qss)
                if fresh != qss:
                    w.setStyleSheet(fresh)
    finally:
        for w in tops:
            w.setUpdatesEnabled(True)


THEME = ThemeManager()
