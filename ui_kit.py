"""
ui_kit.py — Estilos e iconos comunes de la interfaz.
Un solo lugar para botones, para que todas las pantallas se vean iguales.
"""
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import QPushButton
from qfluentwidgets import FluentIcon as Icon

from theme_manager import THEME


def icon(name: Icon, color: str = "#F4F6FB") -> QIcon:
    return name.icon(color=QColor(color))


def icon_pixmap(name: Icon, size: int, color: str = "#F4F6FB") -> QPixmap:
    return icon(name, color).pixmap(QSize(size, size))


def primary_qss(radius: int = 14, size: int = 15) -> str:
    """Acción principal: color sólido del usuario."""
    return f"""
        QPushButton {{
            background: {THEME['accent']}; color: {THEME['on_accent']};
            border: none; border-radius: {radius}px;
            font-size: {size}px; font-weight: 700; padding: 0 18px;
        }}
        QPushButton:hover   {{ background: {THEME['accent_hover']}; }}
        QPushButton:pressed {{ background: {THEME['accent_dark']}; }}
        QPushButton:disabled {{ background: rgba(255,255,255,0.10);
                                color: rgba(255,255,255,0.40); }}
    """


def soft_qss(radius: int = 12, size: int = 13, focused: bool = False,
             danger: bool = False) -> str:
    """Botón secundario. `focused` = lo está señalando el mando."""
    fg = "#FF8A8A" if danger else "rgba(255,255,255,0.82)"
    if focused:
        base = (f"background: rgba(255,255,255,0.12); color: #ffffff; "
                f"border: 2px solid {THEME['accent']};")
    else:
        base = f"background: transparent; color: {fg}; border: 2px solid transparent;"
    hover = "rgba(255,90,90,0.18)" if danger else "rgba(255,255,255,0.10)"
    return f"""
        QPushButton {{ {base} border-radius: {radius}px;
            font-size: {size}px; font-weight: 600; padding: 0 12px; }}
        QPushButton:hover {{ background: {hover}; color: #ffffff; }}
    """


def round_qss(size: int, active: bool = False) -> str:
    """Botón redondo de icono; `active` lo rellena con el color del usuario."""
    bg = THEME["accent_dim"] if active else "rgba(255,255,255,0.08)"
    return f"""
        QPushButton {{ background: {bg}; border: none; border-radius: {size // 2}px; }}
        QPushButton:hover {{ background: rgba(255,255,255,0.16); }}
    """


def icon_button(name: Icon, text: str = "", tip: str = "", height: int = 40) -> QPushButton:
    b = QPushButton(f"  {text}" if text else "")
    b.setIcon(icon(name))
    b.setIconSize(QSize(17, 17))
    b.setFixedHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setStyleSheet(soft_qss())
    if tip:
        b.setToolTip(tip)
    return b
