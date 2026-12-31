import sys
import os
from pathlib import Path

# Siempre trabajar desde la carpeta del exe — permite moverlo a cualquier ubicación
if getattr(sys, "frozen", False):
    os.chdir(os.path.dirname(sys.executable))


def _migrate_metadata_encoding():
    """Corrige mojibake UTF-8→Latin-1 en metadata.json. Se ejecuta una sola vez."""
    flag = Path("data/encoding_v1_fixed.flag")
    meta_file = Path("data/metadata.json")
    if flag.exists() or not meta_file.exists():
        return
    try:
        import json

        def _fix(obj):
            if isinstance(obj, str):
                try:
                    return obj.encode("latin-1").decode("utf-8")
                except (UnicodeDecodeError, UnicodeEncodeError):
                    return obj
            if isinstance(obj, dict):
                return {k: _fix(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [_fix(i) for i in obj]
            return obj

        data = json.loads(meta_file.read_text(encoding="utf-8"))
        fixed = _fix(data)
        meta_file.write_text(json.dumps(fixed, indent=2, ensure_ascii=False), encoding="utf-8")
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("ok", encoding="utf-8")
    except Exception:
        pass

_migrate_metadata_encoding()


def _res(relative: str) -> str:
    """Resuelve rutas de recursos tanto en desarrollo como en el exe de PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative)

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel,
    QHBoxLayout, QVBoxLayout, 
    QScrollArea, QStackedWidget, QPushButton, QSlider,
    QGraphicsView, QGraphicsScene, QFrame, QProgressBar
)
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import (
    Qt, QThread, pyqtSignal, pyqtSlot, QTimer, QUrl,
    QPropertyAnimation, QEasingCurve, QSize, QSizeF
)
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput, QSoundEffect
from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
from PyQt6.QtWidgets import QGraphicsOpacityEffect

from game_scanner import scan_games
from game_grid import GameGrid, shutdown_loader
from image_loader import ImageLoader, compose_cover
import launcher
from gamepad_reader import GamepadReader
from favorites_manager import (
    toggle_favorite, is_favorite,
    register_play, get_favorites, get_history,
    get_game_settings
)
from game_settings_dialog import GameSettingsDialog
from scraper import get_game_metadata, load_metadata, SingleGameScraper
from scraper_ui import ScraperPage
from intro_screen import IntroScreen
from exit_dialog import ExitDialog
from pause_menu import PauseMenu
from settings_screen import SettingsScreen, load_settings
from music_player import MusicPlayer
from overlay_panel import OverlayPanel
from console_settings import ConsoleSettingsScreen, PS3HelpDialog
from controller_hints import ControllerHints
import ui_kit
from ui_kit import Icon
from theme_manager import THEME, apply_fluent_accent
from theme_background import ThemeBackground, blurred
from personalize_panel import PersonalizePanel
from stats_screen import StatsScreen
import stats_tracker
from cheat_screen import CheatScreen
import cheat_manager
from update_screen import UpdateScreen
import updater as _updater
from screensaver import ScreensaverOverlay
from profile_screen import ProfileScreen


class ProcessMonitor(QThread):
    process_finished = pyqtSignal(int)   # emite el código de salida del emulador
    def __init__(self, process):
        super().__init__(); self.process = process
    def run(self):
        code = self.process.wait() if self.process else 0
        self.process_finished.emit(code)


class _SmoothScrollArea(QScrollArea):
    """QScrollArea con animación de scroll al usar la rueda del ratón."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._scroll_target = 0
        self._scroll_anim: QPropertyAnimation | None = None

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        bar = self.verticalScrollBar()
        step = max(bar.singleStep() * 3, 80)
        self._scroll_target = max(0, min(bar.maximum(),
            self._scroll_target + (-step if delta > 0 else step)))
        if self._scroll_anim and self._scroll_anim.state() == QPropertyAnimation.State.Running:
            self._scroll_anim.stop()
        self._scroll_anim = QPropertyAnimation(bar, b"value")
        self._scroll_anim.setDuration(250)
        self._scroll_anim.setStartValue(bar.value())
        self._scroll_anim.setEndValue(self._scroll_target)
        self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_anim.start()
        event.accept()

    def reset_scroll(self):
        self._scroll_target = 0
        self.verticalScrollBar().setValue(0)


class ManorArcade(QMainWindow):

    SYSTEM_MAPPING = {
        "PlayStation 2":    "ps2",
        "PlayStation":      "ps1",
        "Nintendo 64":      "n64",
        "Super Nintendo":   "snes",
        "Nintendo":         "nes",
        "GameCube":         "gamecube",
        "Wii":              "wii",
        "PSP":              "psp",
        "Game Boy Advance": "gba",
        "Nintendo DS":      "nds",
        "Sega Genesis":     "genesis",
        "Dreamcast":        "dreamcast",
        "Xbox":             "xbox",
        "PlayStation 3":    "ps3",
        "Wii U":            "wiiu",
        "Game Boy":         "gb",
    }

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Manor Arcade")

        # Sonido UI
        # QSoundEffect no bloquea; QMediaPlayer podía congelar la interfaz al
        # encadenar clics rápidos. Requiere un WAV sin comprimir.
        self._click = QSoundEffect(self)
        self._click.setVolume(0.4)
        click_path = Path(_res("sounds/click_ui.wav"))
        if click_path.exists():
            self._click.setSource(QUrl.fromLocalFile(str(click_path.absolute())))

        # Música de fondo
        self._music = MusicPlayer()
        _g = self._general = load_settings().get("general", {})
        self._sound_enabled = _g.get("sound", True)
        if not self._sound_enabled:
            self._click.setVolume(0.0)
        self._music.set_enabled(_g.get("music_enabled", True))
        self._music.set_volume(_g.get("music_volume", 0.5))
        self._intro_volume = _g.get("intro_volume", 0.7)

        # Video de fondo
        self._video_audio  = QAudioOutput()
        self._video_audio.setVolume(self._preview_volume())
        self._video_player = QMediaPlayer()
        self._video_player.setAudioOutput(self._video_audio)
        self._video_timer  = QTimer()
        self._video_timer.setSingleShot(True)
        self._video_timer.timeout.connect(self._play_bg_video)
        self._current_video_path = None

        # Diálogo de salida
        self._exit_dialog = None       # se crea tras build de main_page

        apply_fluent_accent()
        self.setStyleSheet(f"""
            * {{ font-family: 'Segoe UI', 'Segoe UI Emoji', 'Segoe UI Symbol', sans-serif; }}
            QMainWindow  {{ background: {THEME['bg_main']}; }}
            QLabel       {{ color: white; }}
            QScrollArea  {{ background: transparent; border: none; }}
            QWidget      {{ background: transparent; }}
            QToolTip     {{ background: {THEME['bg_card_hover']}; color: #ffffff;
                            border: 1px solid rgba(255,255,255,0.14); padding: 6px; }}
            QScrollBar:vertical {{
                background: transparent; width: 6px; border-radius: 3px;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255,255,255,0.22); border-radius: 3px; min-height: 30px;
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        self.stacked = QStackedWidget()
        self.setCentralWidget(self.stacked)

        self._build_intro_page()
        self._build_main_page()
        self._build_loading_page()
        self._build_scraper_page()
        self._build_stats_page()
        self._build_cheat_page()
        self._build_settings_page()
        self._build_console_settings_page()
        self._build_update_page()
        self.stacked.setCurrentIndex(0)

        # Diálogo de salida (encima de todo)
        self._exit_dialog = ExitDialog(self.main_page)
        self._exit_dialog.confirmed.connect(self._quit_app)
        self._exit_dialog.cancelled.connect(self._resume_from_exit)
        self._exit_dialog.minimized.connect(self._minimize_app)

        # Menú de pausa
        self._pause_menu = PauseMenu(self.main_page)
        self._pause_menu.action.connect(self._on_pause_action)

        self._personalize = PersonalizePanel(self.main_page)
        THEME.changed.connect(self._on_appearance)

        self.current_focus_area = "CAROUSEL"
        self.pending_rom = None
        self.notif_bar   = None
        self._kiosk_enabled = False

        # Debounce para cambio de consola: espera 150ms de inactividad
        # antes de cargar juegos. Evita cargas intermedias al navegar
        # rápido por el carrusel con el mando.
        self._pending_system: str = "PlayStation 2"
        self._system_debounce = QTimer()
        self._system_debounce.setSingleShot(True)
        self._system_debounce.setInterval(150)
        self._system_debounce.timeout.connect(
            lambda: self._on_system_changed(self._pending_system))

        # Debounce para el panel de info: evita computar blur PIL en cada
        # movimiento de mando. Solo actualiza tras 80ms de pausa.
        self._info_pending: tuple | None = None
        self._info_debounce = QTimer()
        self._info_debounce.setSingleShot(True)
        self._info_debounce.setInterval(80)
        self._info_debounce.timeout.connect(self._flush_info_update)

        self._on_system_changed("PlayStation 2")

        # Screensaver: se activa tras 5 min de inactividad
        self._screensaver = ScreensaverOverlay(self.main_page)
        self._screensaver.dismissed.connect(self._on_screensaver_dismissed)
        self._screensaver.hide()
        self._inactivity_timer = QTimer(self)
        self._inactivity_timer.setInterval(5 * 60 * 1000)
        self._inactivity_timer.setSingleShot(True)
        self._inactivity_timer.timeout.connect(self._activate_screensaver)
        self._inactivity_timer.start()

        self.gamepad_thread = GamepadReader()
        self.gamepad_thread.move_signal.connect(self.handle_gamepad_move)
        self.gamepad_thread.button_signal.connect(self.handle_gamepad_button)
        self.gamepad_thread.connected_signal.connect(self._on_gamepad_connected)
        self.gamepad_thread.disconnected_signal.connect(self._on_gamepad_disconnected)
        self.gamepad_thread.start()

        # Crear carpetas de ROMs/BIOS en el primer arranque
        from auto_detect import create_rom_folders
        create_rom_folders()

        # Mostrar wizard si es primera vez
        from setup_wizard import is_first_run
        if is_first_run():
            QTimer.singleShot(200, self._show_setup_wizard)

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.showFullScreen()
        self.setWindowOpacity(0.0)
        self._startup_anim = QPropertyAnimation(self, b"windowOpacity")
        self._startup_anim.setDuration(550)
        self._startup_anim.setStartValue(0.0)
        self._startup_anim.setEndValue(1.0)
        self._startup_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._startup_anim.start()
        # Forzar que la ventana quede al frente tras un reinicio (Windows bloquea focus-stealing entre procesos por defecto).
        QTimer.singleShot(400, lambda: (self.raise_(), self.activateWindow()))
        self.intro.set_volume(self._intro_volume)
        QTimer.singleShot(100, self.intro.start if _g.get("intro", True)
                          else self._intro_done)

    def _preview_volume(self) -> float:
        """Volumen del video de vista previa según los ajustes."""
        on = self._sound_enabled and self._general.get("video_sound", True)
        return 0.55 if on else 0.0



    # ══════════════════════════════════════════════════════════════════════════
    # PÁGINAS
    # ══════════════════════════════════════════════════════════════════════════

    def _build_intro_page(self):
        self.intro = IntroScreen()
        self.intro.finished.connect(self._intro_done)
        self.stacked.addWidget(self.intro)   # 0

    def _build_settings_page(self):
        self.settings_page = SettingsScreen()
        self.settings_page.closed.connect(self._close_settings)
        self.settings_page.personalize_requested.connect(self._open_personalize)
        self.settings_page.music_settings_changed.connect(self._on_music_settings_changed)
        self.settings_page.console_order_changed.connect(self._rebuild_sidebar)
        self.settings_overlay = OverlayPanel(self.settings_page, self.main_page, margin=32)
        self.settings_overlay.closed.connect(self._on_settings_overlay_closed)

    def _build_console_settings_page(self):
        self.console_settings_page = ConsoleSettingsScreen()
        self.console_settings_page.closed.connect(self._close_console_settings)
        self.console_settings_overlay = OverlayPanel(self.console_settings_page, self.main_page)
        self.console_settings_overlay.closed.connect(self._on_console_settings_overlay_closed)

    def _build_update_page(self):
        self.update_page = UpdateScreen()
        self.update_page.close_requested.connect(self._close_update_screen)
        self.update_page.restart_now.connect(self._restart_app)
        self.update_page.quit_for_update.connect(self._quit_for_update)
        self.update_overlay = OverlayPanel(self.update_page, self.main_page, margin=32)
        self.update_overlay.closed.connect(self._close_update_screen)

    def _open_update_screen(self, manifest: dict | None = None):
        if manifest:
            self.update_page.load_manifest(manifest)
        self.update_overlay.show_panel()

    def _close_update_screen(self):
        self.update_overlay.hide_panel()

    def _quit_for_update(self):
        """Cierra limpiamente sin relanzar — el script PS relanza el exe nuevo."""
        self._stop_video()
        if hasattr(self, "_music"):
            try: self._music.stop()
            except Exception: pass
        self._restore_taskbar()
        self.gamepad_thread.stop()
        self.gamepad_thread.wait()
        QApplication.quit()

    def _open_ps3_help(self):
        dlg = PS3HelpDialog(self)
        dlg.exec()

    # ── Personalizar ──────────────────────────────────────────────────────────

    def _open_personalize(self):
        self._stop_video()
        if self._pause_menu.isVisible():
            self._pause_menu.hide_menu()
        if self.settings_overlay.isVisible():
            self.settings_overlay.hide_panel()
        self._personalize.open_panel()

    def _on_appearance(self, diff: set):
        """Aplica en vivo lo que cambia en el panel Personalizar."""
        if "show_details" in diff:
            self.info_panel.setVisible(THEME.pref("show_details"))
        if "show_hints" in diff:
            self._hints_bar.setVisible(THEME.pref("show_hints"))
        if "hide_empty" in diff:
            self._rebuild_sidebar()
        if "accent" in diff:
            self.btn_launch.setIcon(ui_kit.icon(Icon.PLAY_SOLID, THEME["on_accent"]))
            card = self.game_grid.get_current_card()
            if card:
                self._refresh_fav_button(card.rom_path)

    def _open_console_settings(self, embed_in_pause: bool = False):
        self._stop_video()
        if embed_in_pause and self._pause_menu:
            self._pause_menu.show_content_view(self.console_settings_page)
            return
        # Si estaba embebido en el menú de pausa, devolverlo al overlay grande
        if self._pause_menu and self._pause_menu._embedded_widget is self.console_settings_page:
            self._pause_menu.show_menu_view()
            self.console_settings_overlay.content_layout_add(self.console_settings_page)
        if self._pause_menu and self._pause_menu.isVisible():
            self._pause_menu.hide_menu()
        self.console_settings_overlay.show_panel()

    def _close_console_settings(self):
        if self._pause_menu and self._pause_menu._embedded_widget is self.console_settings_page:
            self._pause_menu.show_menu_view()
            return
        self.console_settings_overlay.hide_panel()

    def _on_console_settings_overlay_closed(self):
        pass

    def _open_settings(self, embed_in_pause: bool = False):
        self._stop_video()
        if embed_in_pause and self._pause_menu:
            self.settings_page.set_general_only(True)
            self._pause_menu.show_content_view(self.settings_page)
            return
        if self._pause_menu and self._pause_menu._embedded_widget is self.settings_page:
            self._pause_menu.show_menu_view()
            self.settings_overlay.content_layout_add(self.settings_page)
        self.settings_page.set_general_only(False)
        if self._pause_menu and self._pause_menu.isVisible():
            self._pause_menu.hide_menu()
        self.settings_overlay.show_panel()

    def _close_settings(self):
        if self._pause_menu and self._pause_menu._embedded_widget is self.settings_page:
            self._pause_menu.show_menu_view()
            return
        self.settings_overlay.hide_panel()

    def _on_settings_overlay_closed(self):
        pass

    def _switch_page(self, index: int):
        """Transición con fade entre páginas del QStackedWidget
        (estilo macOS), sin animar geometría para evitar conflictos
        de QPainter con fondos personalizados."""
        if self.stacked.currentIndex() == index:
            return

        effect = QGraphicsOpacityEffect(self.stacked)
        self.stacked.setGraphicsEffect(effect)

        fade_out = QPropertyAnimation(effect, b"opacity")
        fade_out.setDuration(120)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.Type.InCubic)

        def _on_fade_out_done():
            self.stacked.setCurrentIndex(index)
            fade_in = QPropertyAnimation(effect, b"opacity")
            fade_in.setDuration(160)
            fade_in.setStartValue(0.0)
            fade_in.setEndValue(1.0)
            fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_in.finished.connect(lambda: self.stacked.setGraphicsEffect(None))
            fade_in.start()
            self._page_fade_in = fade_in

        fade_out.finished.connect(_on_fade_out_done)
        fade_out.start()
        self._page_fade_out = fade_out

    def _intro_done(self):
        self.stacked.setCurrentIndex(1)
        self._music.start()
        # Si hay juegos recientes, mostrarlos primero para acceso rápido
        if get_history():
            for i, c in enumerate(self.carousel._cards):
                if c.folder == "recent":
                    self.carousel._select(i); break
        # Estado visual inicial: foco en el sidebar
        QTimer.singleShot(200, lambda: self._update_zone_ui("CAROUSEL"))
        QTimer.singleShot(600, self._check_auto_scrape)
        QTimer.singleShot(3000, self._check_auto_update)

    def _build_main_page(self):
        self.main_page = QWidget()
        self.main_page.setStyleSheet(f"background: {THEME['bg_main']};")

        # Fondo (se dibuja una vez y se reutiliza)
        self.theme_bg = ThemeBackground(self.main_page, main=True)

        # UI
        self.ui_layer = QWidget(self.main_page)
        self.ui_layer.setStyleSheet("background: transparent;")
        root = QHBoxLayout(self.ui_layer)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._make_sidebar())   # sidebar izquierda

        content_w = QWidget()
        content_w.setStyleSheet("background: transparent;")
        content_lay = QVBoxLayout(content_w)
        content_lay.setContentsMargins(0, 0, 0, 0)
        content_lay.setSpacing(0)
        content_lay.addWidget(self._make_header())
        content_lay.addLayout(self._make_body(), stretch=1)
        content_lay.addWidget(self._make_hints_bar())
        self._hints_bar.setVisible(THEME.pref("show_hints"))
        self.info_panel.setVisible(THEME.pref("show_details"))

        root.addWidget(content_w, stretch=1)

        self.stacked.addWidget(self.main_page)   # 1

    def _make_header(self) -> QWidget:
        header = QWidget()
        header.setFixedHeight(68)
        lay = QHBoxLayout(header)
        lay.setContentsMargins(24, 10, 20, 0)
        lay.setSpacing(4)

        # ── Logo ──────────────────────────────────────────────────────────
        logo_lbl = QLabel()
        px = QPixmap(_res("assets/logos/torres_logo.png"))
        if not px.isNull():
            logo_lbl.setPixmap(px.scaled(
                200, 56,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        else:
            logo_lbl.setText("Manor Arcade")
            logo_lbl.setStyleSheet("color:#ffffff; font-size:20px; font-weight:800;")
        lay.addWidget(logo_lbl)
        lay.addSpacing(18)

        # ── Buscador ───────────────────────────────────────────────────────
        from PyQt6.QtWidgets import QLineEdit
        self._hdr_search = QLineEdit()
        self._hdr_search.setPlaceholderText("Buscar juego")
        self._hdr_search.setClearButtonEnabled(True)
        # Sólo con clic o con el mando: así no se queda con el teclado al cerrar un panel
        self._hdr_search.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._hdr_search.setFixedHeight(42)
        self._hdr_search.setMinimumWidth(180)
        self._hdr_search.setMaximumWidth(340)
        self._hdr_search.addAction(ui_kit.icon(Icon.SEARCH, "#9AA3B5"),
                                   QLineEdit.ActionPosition.LeadingPosition)
        self._hdr_search.setStyleSheet(f"""
            QLineEdit {{
                background: rgba(255,255,255,0.08); color: #ffffff;
                border: 2px solid transparent; border-radius: 14px;
                font-size: 14px; padding: 0 10px 0 6px;
            }}
            QLineEdit:hover {{ background: rgba(255,255,255,0.12); }}
            QLineEdit:focus {{ border-color: {THEME['accent']}; }}
        """)
        lay.addWidget(self._hdr_search, stretch=1)
        lay.addStretch(1)

        # ── Acciones ───────────────────────────────────────────────────────
        def _btn(icon, text, tip, slot):
            b = ui_kit.icon_button(icon, text, tip)
            b.full_text = f"  {text}" if text else ""
            b.clicked.connect(lambda _=False: slot())
            return b

        self.btn_updates_hdr = _btn(Icon.UPDATE, "Novedades", "Ver novedades y actualizaciones",
                                    self._open_update_screen)
        self.btn_random = _btn(Icon.GAME, "Al azar", "Abrir un juego al azar",
                               self._launch_random)
        self.btn_scraper = _btn(Icon.PHOTO, "Portadas", "Descargar portadas y videos",
                                self._open_scraper)
        self.btn_refresh_hdr = _btn(Icon.SYNC, "Actualizar",
                                    "Buscar juegos nuevos en la carpeta roms",
                                    self._refresh_game_list)
        self.btn_personalize = _btn(Icon.PALETTE, "Personalizar",
                                    "Colores, fondo y tamaño de portadas",
                                    self._open_personalize)
        self.btn_settings_hdr = _btn(Icon.MENU, "Menú", "Ajustes, estadísticas y más",
                                     self._open_pause_menu)
        self.btn_exit = _btn(Icon.POWER_BUTTON, "", "Salir", self._request_exit)

        self.btn_ps3_help = _btn(Icon.HELP, "Ayuda PS3", "Cómo usar juegos de PlayStation 3",
                                 self._open_ps3_help)
        self.btn_ps3_help.setVisible(False)

        # ── Música ─────────────────────────────────────────────────────────
        music = QWidget()
        music.setFixedSize(150, 40)
        mp_lay = QHBoxLayout(music)
        mp_lay.setContentsMargins(0, 0, 8, 0)
        mp_lay.setSpacing(4)
        self.btn_music_hdr = _btn(Icon.MUSIC, "", "Pausar o reanudar la música",
                                  self._toggle_music)
        self.btn_music_hdr.setFixedWidth(42)
        _init_vol = int(self._music.get_volume() * 100)
        self.music_vol_hdr_slider = QSlider(Qt.Orientation.Horizontal)
        self.music_vol_hdr_slider.setRange(0, 100)
        self.music_vol_hdr_slider.setValue(_init_vol)
        self.music_vol_hdr_slider.setToolTip(f"Volumen de la música: {_init_vol}%")
        self.music_vol_hdr_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.music_vol_hdr_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.music_vol_hdr_slider.setStyleSheet(f"""
            QSlider::groove:horizontal {{
                height: 5px; border-radius: 2px; background: rgba(255,255,255,0.16);
            }}
            QSlider::sub-page:horizontal {{
                background: {THEME['accent']}; border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                width: 14px; height: 14px; margin: -5px 0;
                border-radius: 7px; background: #ffffff;
            }}
        """)
        self.music_vol_hdr_slider.valueChanged.connect(self._on_music_vol_hdr)
        mp_lay.addWidget(self.btn_music_hdr)
        mp_lay.addWidget(self.music_vol_hdr_slider, stretch=1)

        for w in (self.btn_ps3_help, self.btn_updates_hdr, self.btn_random,
                  self.btn_scraper, self.btn_refresh_hdr, music,
                  self.btn_personalize, self.btn_settings_hdr, self.btn_exit):
            lay.addWidget(w)

        # Orden en que los recorre el mando
        self._header_items = [
            self.btn_updates_hdr, self.btn_random, self.btn_scraper,
            self.btn_refresh_hdr, self.btn_music_hdr, self.btn_personalize,
            self.btn_settings_hdr, self.btn_exit]
        self._header_focus: int | None = None
        return header

    def _fit_header(self):
        """En pantallas angostas las acciones secundarias quedan sólo con icono."""
        compact = self.width() < 1700
        for b in (self.btn_updates_hdr, self.btn_random, self.btn_scraper,
                  self.btn_refresh_hdr):
            b.setText("" if compact else b.full_text)

    def _rebuild_sidebar(self):
        from game_scanner import scan_games, EXTENSIONS
        from system_carousel import SystemSidebar as _SS
        _all = list(EXTENSIONS.keys())
        _counts = {f: len(scan_games(f)) for f in _all}
        _counts["favorites"] = len(get_favorites())
        _counts["recent"]    = len(get_history())
        old = self.carousel
        folder = old.current_folder()
        new = _SS(game_counts=_counts, active_folders=_all)
        new.system_changed.connect(self._queue_system_change)
        self.ui_layer.layout().replaceWidget(old, new)
        old.hide()
        old.deleteLater()
        self.carousel = new
        new._select_by_folder(folder, emit=False)
        new.set_focused(self.current_focus_area == "CAROUSEL")
        if new.current_folder() != folder:      # la consola actual ya no se muestra
            self._queue_system_change(new.current_system())

    def _make_sidebar(self) -> QWidget:
        from game_scanner import scan_games
        from system_carousel import SystemSidebar as _SS
        from game_scanner import EXTENSIONS
        _all = list(EXTENSIONS.keys())
        _counts = {f: len(scan_games(f)) for f in _all}
        _counts["favorites"] = len(get_favorites())
        _counts["recent"]    = len(get_history())
        self.carousel = _SS(game_counts=_counts, active_folders=_all)
        self.carousel.system_changed.connect(self._queue_system_change)
        return self.carousel

    def _make_body(self) -> QHBoxLayout:
        body = QHBoxLayout()
        body.setContentsMargins(0, 8, 20, 8)
        body.setSpacing(12)

        # Panel central
        center = QWidget()
        center.setStyleSheet("background: transparent;")
        c_lay = QVBoxLayout(center)
        c_lay.setContentsMargins(18, 4, 0, 0)
        c_lay.setSpacing(0)

        # GameGrid con búsqueda y carga lazy
        self.game_grid = GameGrid()
        self.game_grid.game_selected.connect(self._queue_info_update)
        self.game_grid.game_launched.connect(self._launch_game)
        # Conectar búsqueda del header al grid
        if hasattr(self, '_hdr_search'):
            self._hdr_search.textChanged.connect(self.game_grid.set_filter)
        c_lay.addWidget(self.game_grid, stretch=1)

        body.addWidget(center, stretch=1)
        body.addWidget(self._make_info_panel())
        return body

    # ── Hints bar dinámica ────────────────────────────────────────────────────

    def _make_hints_bar(self) -> QWidget:
        from controller_hints import ControllerHints
        self._hints_bar = ControllerHints(self._hints_for("CAROUSEL"))
        return self._hints_bar

    def _hints_for(self, zone: str) -> list:
        if zone == "CAROUSEL":
            return [("↕",   "Consola"),
                    ("→",   "Ver juegos"),
                    ("L1",  "Anterior"),
                    ("R1",  "Siguiente"),
                    ("OPTIONS", "Menú")]
        elif zone == "GRID":
            return [("LS",  "Navegar"),
                    ("✕",   "Jugar"),
                    ("△",   "Favorito"),
                    ("□",   "Buscar"),
                    ("L1",  "Consola anterior"),
                    ("R1",  "Consola siguiente"),
                    ("○",   "Volver"),
                    ("OPTIONS", "Menú")]
        elif zone == "HEADER":
            return [("←→",  "Mover"),
                    ("✕",   "Elegir"),
                    ("○",   "Volver"),
                    ("OPTIONS", "Menú")]
        elif zone == "SEARCH_BAR":
            return [("✕",   "Abrir teclado"),
                    ("↕",   "Mover"),
                    ("○",   "Cancelar")]
        return []

    def _update_zone_ui(self, zone: str):
        """Actualiza indicadores visuales y hints al cambiar de zona."""
        # Sidebar: resalta cuando tiene foco
        if hasattr(self, "carousel"):
            self.carousel.set_focused(zone == "CAROUSEL")
        # Hints bar
        if hasattr(self, "_hints_bar"):
            self._hints_bar.update_hints(self._hints_for(zone))

    def _make_info_panel(self) -> QWidget:
        self.info_panel = QWidget()
        self.info_panel.setFixedWidth(356)
        self.info_panel.setObjectName("infoPanel")
        self.info_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.info_panel.setStyleSheet(f"""
            QWidget#infoPanel {{
                background: {THEME.rgba('bg_card', 0.82)}; border-radius: 22px;
            }}
        """)
        outer_lay = QVBoxLayout(self.info_panel)
        outer_lay.setContentsMargins(0, 0, 0, 0)
        outer_lay.setSpacing(0)

        scroll = _SmoothScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._info_scroll = scroll
        content = QWidget()
        self._info_content = content
        lay = QVBoxLayout(content)
        lay.setContentsMargins(20, 20, 20, 8)
        lay.setSpacing(10)

        # ── Portada / video ───────────────────────────────────────────────
        self._info_spec = (316, 300, 14)
        _CW, _CH, _ = self._info_spec
        cover_wrap = QWidget()
        cover_wrap.setFixedSize(_CW, _CH)
        self.info_cover = QLabel(cover_wrap)
        self.info_cover.setGeometry(0, 0, _CW, _CH)
        self.info_cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_cover.setStyleSheet(
            "background: rgba(255,255,255,0.05); color: rgba(255,255,255,0.45);"
            " font-size: 14px; border-radius: 14px;")
        self._info_loader = ImageLoader(self)
        self._info_loader.image_ready.connect(self._on_info_cover)
        self._info_loader.start()

        self.cover_video_scene = QGraphicsScene()
        self.cover_video_item = QGraphicsVideoItem()
        self.cover_video_item.setSize(QSizeF(_CW, _CH))
        self.cover_video_scene.addItem(self.cover_video_item)
        self.cover_video = QGraphicsView(self.cover_video_scene, cover_wrap)
        self.cover_video.setGeometry(0, 0, _CW, _CH)
        self.cover_video.setStyleSheet("background:#000; border:none;")
        self.cover_video.setFrameShape(QFrame.Shape.NoFrame)
        self.cover_video.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cover_video.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cover_video.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.cover_video.hide()
        lay.addWidget(cover_wrap, alignment=Qt.AlignmentFlag.AlignCenter)

        # Sólo aparece si falta la portada y hay cuenta de ScreenScraper
        self.btn_dl_cover = QPushButton("Descargar portada")
        self.btn_dl_cover.setFixedHeight(38)
        self.btn_dl_cover.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dl_cover.setStyleSheet(f"""
            QPushButton {{
                background: {THEME['accent_dim']}; color: {THEME['accent']};
                border: none; border-radius: 12px; font-size: 13px; font-weight: 600;
            }}
            QPushButton:hover {{ background: {THEME.rgba('accent', 0.28)}; }}
            QPushButton:disabled {{ color: rgba(255,255,255,0.45); }}
        """)
        self.btn_dl_cover.clicked.connect(self._on_download_cover)
        self.btn_dl_cover.hide()
        lay.addWidget(self.btn_dl_cover)

        # ── Título y calificación ─────────────────────────────────────────
        self.info_title = QLabel("Elige un juego")
        self.info_title.setWordWrap(True)
        self.info_title.setStyleSheet("color:#ffffff; font-size:21px; font-weight:700;")
        lay.addWidget(self.info_title)

        self.rating_row = QWidget()
        rating_lay = QHBoxLayout(self.rating_row)
        rating_lay.setContentsMargins(0, 0, 0, 0)
        rating_lay.setSpacing(3)
        self.star_labels = []
        for _ in range(5):
            star = QLabel("★")
            self.star_labels.append(star)
            rating_lay.addWidget(star)
        self.rating_text = QLabel("")
        self.rating_text.setStyleSheet(
            f"color:{THEME['text_secondary']}; font-size:13px; margin-left:6px;")
        rating_lay.addWidget(self.rating_text)
        rating_lay.addStretch()
        lay.addWidget(self.rating_row)

        # ── Sinopsis ──────────────────────────────────────────────────────
        self.info_desc = QLabel("")
        self.info_desc.setWordWrap(True)
        self.info_desc.setStyleSheet(
            f"color:{THEME['text_secondary']}; font-size:13px;")
        lay.addWidget(self.info_desc)
        lay.addSpacing(4)

        # ── Datos ─────────────────────────────────────────────────────────
        self.chip_system  = self._make_chip("Consola")
        self.chip_year    = self._make_chip("Año")
        self.chip_genre   = self._make_chip("Género")
        self.chip_players = self._make_chip("Jugadores")
        self.chip_dev     = self._make_chip("Creado por")
        self.chip_size    = self._make_chip("Tamaño")
        self.chip_played  = self._make_chip("Tiempo jugado")
        self._chips = [self.chip_system, self.chip_year, self.chip_genre,
                       self.chip_players, self.chip_dev, self.chip_size, self.chip_played]
        chips_lay = QVBoxLayout()
        chips_lay.setSpacing(0)
        for chip in self._chips:
            chips_lay.addWidget(chip)
        lay.addLayout(chips_lay)

        lay.addStretch()
        scroll.setWidget(content)
        outer_lay.addWidget(scroll, stretch=1)

        # ── Botones ───────────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(20, 10, 20, 20)
        btn_row.setSpacing(8)

        self.btn_launch = QPushButton("  Jugar")
        self.btn_launch.setIcon(ui_kit.icon(Icon.PLAY_SOLID, THEME["on_accent"]))
        self.btn_launch.setFixedHeight(50)
        self.btn_launch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_launch.setStyleSheet(ui_kit.primary_qss(16, 16))
        self.btn_launch.clicked.connect(self._launch_selected)

        self.btn_cheats = QPushButton("Trucos")
        self.btn_cheats.setFixedSize(84, 50)
        self.btn_cheats.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cheats.clicked.connect(self._open_cheats)
        self._refresh_cheats_button(0)

        self.btn_fav = QPushButton()
        self.btn_fav.setFixedSize(50, 50)
        self.btn_fav.setIconSize(QSize(20, 20))
        self.btn_fav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fav.clicked.connect(self._toggle_favorite_current)
        self._refresh_fav_button("")

        btn_row.addWidget(self.btn_launch, stretch=1)
        btn_row.addWidget(self.btn_cheats)
        btn_row.addWidget(self.btn_fav)
        outer_lay.addLayout(btn_row)

        # Ajustes por juego (se crea al abrirlo)
        self._game_settings_dialog: GameSettingsDialog | None = None
        return self.info_panel

    def _refresh_fav_button(self, rom_path: str):
        fav = bool(rom_path) and is_favorite(rom_path)
        self.btn_fav.setIcon(ui_kit.icon(Icon.HEART, THEME["accent"] if fav else "#C9CFDB"))
        self.btn_fav.setToolTip("Quitar de favoritos" if fav else "Añadir a favoritos")
        self.btn_fav.setStyleSheet(ui_kit.round_qss(32, fav))

    def _refresh_cheats_button(self, active: int):
        self.btn_cheats.setText(f"Trucos · {active}" if active else "Trucos")
        bg = THEME["accent_dim"] if active else "rgba(255,255,255,0.08)"
        fg = THEME["accent"] if active else "rgba(255,255,255,0.82)"
        self.btn_cheats.setStyleSheet(f"""
            QPushButton {{ background: {bg}; color: {fg}; border: none;
                border-radius: 16px; font-size: 13px; font-weight: 600; }}
            QPushButton:hover {{ background: rgba(255,255,255,0.16); }}
        """)

    def _on_info_cover(self, key: str, img):
        if key != getattr(self, "_info_key", None):
            return
        if img is None:
            self.info_cover.setText("Sin portada")
        else:
            self.info_cover.setPixmap(QPixmap.fromImage(img))

    def _make_chip(self, label: str) -> QWidget:
        chip = QWidget()
        chip.setMinimumHeight(30)
        lay = QHBoxLayout(chip)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(12)
        name = QLabel(label)
        name.setStyleSheet(f"color:{THEME['text_dim']}; font-size:13px;")
        value = QLabel("")
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value.setWordWrap(True)
        value.setStyleSheet("color:rgba(255,255,255,0.90); font-size:13px; font-weight:600;")
        lay.addWidget(name)
        lay.addWidget(value, stretch=1)
        chip._value_lbl = value
        chip.setVisible(False)
        return chip

    # ── Pantalla de carga ─────────────────────────────────────────────────────

    def _update_loading_screen(self, title: str, cover_path, system_name: str):
        """Rellena la pantalla de carga con los datos del juego antes de mostrarla."""
        self._loading_title.setText(title or "Cargando juego...")
        self._loading_system.setText(system_name or "")

        if cover_path and Path(cover_path).exists():
            # Fondo borroso
            bg = blurred(cover_path, max(1, self.width()), max(1, self.height()))
            if bg:
                self._loading_bg.setPixmap(QPixmap.fromImage(bg))
                self._loading_bg.setGeometry(0, 0, self.width(), self.height())
                self._loading_bg_overlay.setGeometry(0, 0, self.width(), self.height())
                self._loading_bg.show()
                self._loading_bg_overlay.show()
            else:
                self._loading_bg.hide()
                self._loading_bg_overlay.hide()
            cover = compose_cover(cover_path, 300, 408, 20, self.devicePixelRatioF())
            if cover:
                self._loading_cover_lbl.setPixmap(QPixmap.fromImage(cover))
            self._loading_cover_lbl.setVisible(cover is not None)
        else:
            self._loading_bg.hide()
            self._loading_bg_overlay.hide()
            self._loading_cover_lbl.hide()

        # Barra de progreso al fondo de la ventana
        self._loading_bar.setGeometry(0, self.height() - 3, self.width(), 3)
        self._loading_bar.setValue(0)
        self._loading_bar.raise_()
        if self._loading_bar_anim:
            self._loading_bar_anim.stop()
        self._loading_bar_anim = QPropertyAnimation(self._loading_bar, b"value")
        self._loading_bar_anim.setDuration(650)
        self._loading_bar_anim.setStartValue(0)
        self._loading_bar_anim.setEndValue(100)
        self._loading_bar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._loading_bar_anim.start()

        self._loading_dot_state = 0
        self._loading_status.setText("Preparando emulador")
        self._loading_dot_timer.start()

    def _animate_loading_dots(self):
        estados = [
            "Preparando emulador",
            "Preparando emulador.",
            "Preparando emulador..",
            "Preparando emulador...",
        ]
        self._loading_dot_state = (self._loading_dot_state + 1) % len(estados)
        self._loading_status.setText(estados[self._loading_dot_state])

    def _show_error_toast(self, title: str, subtitle: str = ""):
        """Toast de error usando InfoBar de Fluent."""
        from qfluentwidgets import InfoBar, InfoBarPosition
        InfoBar.error(
            title=title,
            content=subtitle or "",
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            position=InfoBarPosition.BOTTOM,
            duration=5500,
            parent=self.main_page,
        )

    def _on_download_cover(self):
        card = getattr(self, "_dl_card", None)
        sys_folder = getattr(self, "_dl_sys", "")
        if not card or not sys_folder:
            return
        from PyQt6.QtCore import QSettings
        from qfluentwidgets import InfoBar, InfoBarPosition
        _ss = QSettings("ManorArcade", "Scraper")
        ss_user = _ss.value("ss_user", "")
        ss_pass = _ss.value("ss_pass", "")
        if not ss_user or not ss_pass:
            InfoBar.warning(
                title="Sin credenciales",
                content="Ingresa tu usuario y contraseña de ScreenScraper en la pantalla de Portadas.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.BOTTOM,
                duration=4000,
                parent=self.main_page,
            )
            return

        self.btn_dl_cover.setEnabled(False)
        self.btn_dl_cover.setText("Descargando…")

        self._dl_thread = SingleGameScraper(
            system=sys_folder, title=card.title_text,
            rom_path=card.rom_path, ss_user=ss_user, ss_pass=ss_pass,
        )
        self._dl_thread.cover_ready.connect(self._on_cover_downloaded)
        self._dl_thread.failed.connect(self._on_cover_download_failed)
        self._dl_thread.start()

    def _on_cover_downloaded(self, cover_path: str):
        self.btn_dl_cover.hide()
        # Actualizar la card en el grid
        card = getattr(self, "_dl_card", None)
        if card:
            card.set_cover(cover_path)
            card.update()
            # Refrescar el panel de info con la nueva portada
            self._update_info_panel(card)
        from qfluentwidgets import InfoBar, InfoBarPosition
        InfoBar.success(
            title="Portada descargada",
            content="",
            orient=Qt.Orientation.Horizontal,
            isClosable=False,
            position=InfoBarPosition.BOTTOM,
            duration=2500,
            parent=self.main_page,
        )

    def _on_cover_download_failed(self, msg: str):
        self.btn_dl_cover.setText("Descargar portada")
        self.btn_dl_cover.setEnabled(True)
        from qfluentwidgets import InfoBar, InfoBarPosition
        InfoBar.warning(
            title="No se encontró la portada",
            content=msg,
            orient=Qt.Orientation.Horizontal,
            isClosable=True,
            position=InfoBarPosition.BOTTOM,
            duration=4000,
            parent=self.main_page,
        )

    def _set_chip(self, chip: QWidget, value: str):
        """Actualiza el valor de un chip y lo muestra/oculta según haya dato."""
        if value:
            chip._value_lbl.setText(value)
            chip.setVisible(True)
        else:
            chip.setVisible(False)

    def _set_rating(self, rating: float):
        """Actualiza las 5 estrellas según un rating de 0-20 (ScreenScraper) o 0-5."""
        # ScreenScraper devuelve notas de 0-20, normalizar a 0-5
        value = rating / 4 if rating > 5 else rating
        self.rating_row.setVisible(value > 0)
        if value <= 0:
            return
        for i, star in enumerate(self.star_labels):
            color = THEME["accent"] if i < round(value) else "rgba(255,255,255,0.20)"
            star.setStyleSheet(f"color: {color}; font-size: 17px;")
        self.rating_text.setText(f"{value:.1f}")

    def _build_loading_page(self):
        self._loading_page_w = QWidget()
        self._loading_page_w.setStyleSheet("background: #000;")

        # Fondo borroso — posicionado absolutamente
        self._loading_bg = QLabel(self._loading_page_w)
        self._loading_bg.setScaledContents(True)
        self._loading_bg.hide()
        self._loading_bg_overlay = QWidget(self._loading_page_w)
        self._loading_bg_overlay.setStyleSheet("background: rgba(0,0,0,155);")
        self._loading_bg_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._loading_bg_overlay.hide()

        # Barra de progreso absolutamente al fondo (se posiciona en _update_loading_screen)
        self._loading_bar = QProgressBar(self._loading_page_w)
        self._loading_bar.setRange(0, 100)
        self._loading_bar.setValue(0)
        self._loading_bar.setFixedHeight(3)
        self._loading_bar.setTextVisible(False)
        self._loading_bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._loading_bar.setStyleSheet(f"""
            QProgressBar {{ background: rgba(255,255,255,0.12); border: none; }}
            QProgressBar::chunk {{ background: {THEME['accent']}; }}
        """)

        # Layout central
        root = QVBoxLayout(self._loading_page_w)
        root.setContentsMargins(60, 0, 60, 80)
        root.setSpacing(0)
        root.addStretch(2)

        # Portada del juego — redondeada, centrada
        self._loading_cover_lbl = QLabel()
        self._loading_cover_lbl.setFixedSize(300, 408)
        self._loading_cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_cover_lbl.setStyleSheet("background: transparent;")
        root.addWidget(self._loading_cover_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

        root.addSpacing(26)

        # Badge sistema
        self._loading_system = QLabel("")
        self._loading_system.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_system.setStyleSheet(
            f"color:{THEME['accent']}; font-size:17px; font-weight:600; "
            f"background:transparent;")
        root.addWidget(self._loading_system)

        root.addSpacing(6)

        # Título del juego
        self._loading_title = QLabel("Cargando juego...")
        self._loading_title.setWordWrap(True)
        self._loading_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_title.setStyleSheet(
            "color:#ffffff; font-size:32px; font-weight:700; "
            "background:transparent;")
        root.addWidget(self._loading_title)

        root.addSpacing(18)

        # Estado con puntos animados
        self._loading_status = QLabel("Preparando emulador")
        self._loading_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_status.setStyleSheet(
            "color:rgba(255,255,255,0.65); font-size:14px; background:transparent;")
        root.addWidget(self._loading_status)

        root.addStretch(1)

        # Compat: atributo esperado por código legado
        self._loading_cover = QLabel()
        self._loading_cover.hide()

        self._loading_dot_state = 0
        self._loading_dot_timer = QTimer()
        self._loading_dot_timer.setInterval(480)
        self._loading_dot_timer.timeout.connect(self._animate_loading_dots)
        self._loading_bar_anim: QPropertyAnimation | None = None

        self.stacked.addWidget(self._loading_page_w)   # 2

    def _build_scraper_page(self):
        self.scraper_page = ScraperPage(
            roms_root=Path("roms"),
            on_done_callback=self._close_scraper)
        self.scraper_overlay = OverlayPanel(self.scraper_page, self.main_page)
        self.scraper_overlay.closed.connect(self._on_scraper_overlay_closed)
        self.scraper_page.scraping_bg.connect(self._on_scraping_bg)
        self.scraper_page.scraping_done.connect(self._on_scraping_done)

    def _build_stats_page(self):
        self.stats_page = StatsScreen()
        self.stats_page.close_requested.connect(self._close_stats)
        self.stats_overlay = OverlayPanel(self.stats_page, self.main_page)

    def _build_profile_page(self):
        self.profile_page = ProfileScreen()
        self.profile_page.close_requested.connect(self._close_profile)
        self.profile_overlay = OverlayPanel(self.profile_page, self.main_page)

    def _open_profile(self):
        if not hasattr(self, "profile_page"):
            self._build_profile_page()
        self.profile_page.refresh()
        self.profile_overlay.show_panel()

    def _close_profile(self):
        self.profile_overlay.hide_panel()

    # ── Screensaver ───────────────────────────────────────────────────────────

    def _reset_inactivity(self):
        if hasattr(self, "_inactivity_timer"):
            self._inactivity_timer.start()

    def _activate_screensaver(self):
        if hasattr(self, "_screensaver"):
            mp = self.main_page
            self._screensaver.setGeometry(0, 0, mp.width(), mp.height())
            self._screensaver.activate()
            self._screensaver.raise_()

    def _on_screensaver_dismissed(self):
        self._reset_inactivity()

    def _build_cheat_page(self):
        self.cheat_page = CheatScreen()
        self.cheat_page.close_requested.connect(self._close_cheats)
        self.cheat_overlay = OverlayPanel(self.cheat_page, self.main_page)

    # ── Resize ────────────────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_wizard") and self._wizard.isVisible():
            self._wizard.setGeometry(0, 0, self.width(), self.height())
        w, h = self.width(), self.height()
        for attr in ('theme_bg', 'ui_layer'):
            if hasattr(self, attr):
                getattr(self, attr).setGeometry(0, 0, w, h)
        if hasattr(self, 'btn_updates_hdr'):
            self._fit_header()
        if hasattr(self, '_personalize'):
            self._personalize.fit()
        for attr in ['_loading_bg', '_loading_bg_overlay']:
            if hasattr(self, attr):
                getattr(self, attr).setGeometry(0, 0, w, h)
        self._position_notif()
        if hasattr(self, '_exit_dialog') and self._exit_dialog:
            mp = self.main_page
            self._exit_dialog.setGeometry(0, 0, mp.width(), mp.height())
        if hasattr(self, '_pause_menu') and self._pause_menu:
            mp = self.main_page
            self._pause_menu.setGeometry(0, 0, mp.width(), mp.height())
        mp = self.main_page
        for attr in ['settings_overlay', 'console_settings_overlay', 'scraper_overlay',
                     'stats_overlay', 'cheat_overlay', 'update_overlay', 'profile_overlay']:
            if hasattr(self, attr):
                getattr(self, attr).setGeometry(0, 0, mp.width(), mp.height())
        if hasattr(self, "_screensaver"):
            self._screensaver.setGeometry(0, 0, mp.width(), mp.height())

    # ══════════════════════════════════════════════════════════════════════════
    # AUTO UPDATER
    # ══════════════════════════════════════════════════════════════════════════

    def _check_auto_update(self):
        if not _updater.UPDATE_MANIFEST_URL:
            return
        self._update_checker = _updater.UpdateChecker()
        self._update_checker.update_available.connect(self._on_update_found)
        self._update_checker.up_to_date.connect(lambda v: None)
        self._update_checker.check_failed.connect(lambda e: None)
        self._update_checker.start()

    def _on_update_found(self, manifest: dict):
        version = manifest.get("version", "nueva")
        self._show_update_toast(version, manifest)

    def _show_update_toast(self, version: str, manifest: dict):
        # Banner prominente en la parte superior de la pantalla
        banner = QWidget(self.main_page)
        banner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        banner.setStyleSheet(f"""
            background: {THEME['bg_card_hover']};
            border-bottom: 2px solid {THEME['accent']};
        """)
        banner.setFixedHeight(54)

        lay = QHBoxLayout(banner)
        lay.setContentsMargins(24, 0, 16, 0)
        lay.setSpacing(12)

        icon = QLabel()
        icon.setPixmap(ui_kit.icon_pixmap(Icon.UPDATE, 20, THEME["accent"]))
        icon.setStyleSheet("background:transparent;")
        lay.addWidget(icon)

        msg = QLabel(f"<b>Manor Arcade v{version} disponible</b>  —  Hay una nueva versión lista para instalar.")
        msg.setStyleSheet(
            "color:#ffffff; font-size:14px; background:transparent;")
        lay.addWidget(msg, stretch=1)

        btn = QPushButton("Ver actualización →")
        btn.setFixedSize(160, 34)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background: {THEME['accent']}; color: {THEME['on_accent']};
                border-radius: 10px; font-size:12px; font-weight:800; border:none;
            }}
            QPushButton:hover {{ background: {THEME['accent_hover']}; }}
        """)
        btn.clicked.connect(lambda: (banner.deleteLater(), self._open_update_screen(manifest)))
        lay.addWidget(btn)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton { background:transparent; color:rgba(255,255,255,0.4);
                          font-size:14px; border:none; }
            QPushButton:hover { color:white; }
        """)
        close_btn.clicked.connect(banner.deleteLater)
        lay.addWidget(close_btn)

        mp = self.main_page
        banner.setGeometry(0, 0, mp.width(), 54)
        banner.show(); banner.raise_()
        # Actualizar botón header para resaltar que hay update
        if hasattr(self, 'btn_updates_hdr'):
            self.btn_updates_hdr.setStyleSheet(ui_kit.primary_qss(12, 13))
            self.btn_updates_hdr.setIcon(ui_kit.icon(Icon.UPDATE, THEME["on_accent"]))

    # ══════════════════════════════════════════════════════════════════════════
    # AUTO SCRAPER
    # ══════════════════════════════════════════════════════════════════════════

    def _check_auto_scrape(self):
        pass

    def _show_notif(self, count):
        self.notif_bar = QWidget(self.main_page)
        self.notif_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.notif_bar.setStyleSheet(
            f"background: {THEME['bg_card_hover']}; border-radius: 16px;")

        from PyQt6.QtWidgets import QGraphicsDropShadowEffect as _DSE
        from PyQt6.QtGui import QColor as _QC
        sh = _DSE(); sh.setBlurRadius(28); sh.setOffset(0, 6)
        sh.setColor(_QC(0, 0, 0, 140))
        self.notif_bar.setGraphicsEffect(sh)

        lay = QHBoxLayout(self.notif_bar)
        lay.setContentsMargins(18, 14, 14, 14)
        lay.setSpacing(14)

        # Ícono — sin fondo bordeado, solo el emoji grande
        icon_lbl = QLabel("🖼")
        icon_lbl.setFixedSize(36, 36)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet("background:transparent; font-size:22px;")
        lay.addWidget(icon_lbl)

        # Texto
        text_col = QVBoxLayout()
        text_col.setSpacing(2); text_col.setContentsMargins(0, 0, 0, 0)

        title_lbl = QLabel("Portadas sin descargar")
        title_lbl.setStyleSheet(
            "color:#ffffff; font-size:13px; font-weight:700; background:transparent;")
        sub_lbl = QLabel(f"{count} juegos sin portada")
        sub_lbl.setStyleSheet(
            "color:rgba(255,255,255,0.40); font-size:12px; background:transparent;")
        text_col.addWidget(title_lbl); text_col.addWidget(sub_lbl)
        lay.addLayout(text_col, stretch=1)

        btn_yes = QPushButton("Descargar")
        btn_yes.setFixedHeight(36)
        btn_yes.setMinimumWidth(100)
        btn_yes.setStyleSheet(f"""
            QPushButton {{
                background: {THEME['accent']}; color: {THEME['on_accent']}; border: none;
                border-radius: 16px; font-size: 12px; font-weight: 700;
                padding: 0 16px;
            }}
            QPushButton:hover {{ background: {THEME['accent_hover']}; }}
        """)
        btn_yes.clicked.connect(lambda: (self._notif_dismiss(), self._open_scraper()))
        lay.addWidget(btn_yes)

        btn_no = QPushButton("✕")
        btn_no.setFixedSize(30, 30)
        btn_no.setStyleSheet("""
            QPushButton {
                background: transparent; color: rgba(255,255,255,0.28);
                border: none; font-size: 14px; border-radius: 14px;
            }
            QPushButton:hover { color: rgba(255,255,255,0.7); background: rgba(255,255,255,0.08); }
        """)
        btn_no.clicked.connect(self._notif_dismiss)
        lay.addWidget(btn_no)

        self._position_notif()
        self.notif_bar.show()
        self.notif_bar.raise_()

    def _position_notif(self):
        if hasattr(self, 'notif_bar') and self.notif_bar:
            h  = self.main_page.height()
            nw = 420
            nh = 70
            margin = 28
            x = margin
            y = h - nh - margin
            self.notif_bar.setGeometry(x, y, nw, nh)

    def _notif_dismiss(self):
        if self.notif_bar:
            self.notif_bar.hide()
            self.notif_bar.deleteLater()
            self.notif_bar = None

    # ══════════════════════════════════════════════════════════════════════════
    # SISTEMA / JUEGOS
    # ══════════════════════════════════════════════════════════════════════════

    @pyqtSlot(str)
    def _queue_system_change(self, display_name: str):
        """Debounce: espera 150ms antes de cargar la consola seleccionada."""
        self._pending_system = display_name
        self._system_debounce.start()
        self.game_grid.system_title.setText(display_name)   # respuesta inmediata
        self.game_grid.count_label.setText("")

    def _queue_info_update(self, card, sys_name: str):
        """Debounce: espera 80ms de pausa antes de actualizar el panel de info."""
        self._info_pending = (card, sys_name)
        self._info_debounce.start()

    def _flush_info_update(self):
        if not self._info_pending:
            return
        pending, self._info_pending = self._info_pending, None
        self._update_info_panel(*pending)
        self._info_scroll.reset_scroll()

    @pyqtSlot(str)
    def _on_system_changed(self, display_name):
        self._stop_video()
        folder = self.SYSTEM_MAPPING.get(display_name)
        if hasattr(self, 'btn_ps3_help'):
            self.btn_ps3_help.setVisible(display_name == "PlayStation 3")

        if display_name == "Favoritos":
            self._load_special(get_favorites(), display_name)
        elif display_name == "Recientes":
            self._load_special(get_history(), display_name)
        else:
            self._load_from_folder(display_name, folder)

    def _load_from_folder(self, display_name, folder):
        self._stop_video()
        self._reset_info_panel()
        if not folder: return
        games = scan_games(folder)
        self.carousel.set_game_count(folder, len(games))
        self.game_grid.load_games(games, folder, display_name)
        if self.current_focus_area == "GRID":
            QTimer.singleShot(0, self.game_grid.focus_first)

    def _refresh_game_list(self):
        """Vuelve a escanear todas las carpetas de ROMs y recarga la lista actual."""
        ALL_SYSTEMS = [
            ("PlayStation 2", "ps2"), ("PlayStation", "ps1"),
            ("PlayStation 3", "ps3"), ("Nintendo 64", "n64"),
            ("Super Nintendo", "snes"), ("Nintendo", "nes"),
            ("GameCube", "gamecube"), ("PSP", "psp"),
            ("Game Boy Advance", "gba"), ("Game Boy", "gb"),
            ("Nintendo DS", "nds"), ("Sega Genesis", "genesis"),
            ("Dreamcast", "dreamcast"), ("Xbox", "xbox"),
            ("Wii", "wii"), ("Wii U", "wiiu"),
        ]
        self.btn_refresh_hdr.setEnabled(False)

        nuevos = 0
        for display_name, folder in ALL_SYSTEMS:
            antes   = len(self.game_grid._all_games) if self.game_grid._system_folder == folder else 0
            count   = len(scan_games(folder))
            self.carousel.set_game_count(folder, count)
            if self.game_grid._system_folder == folder:
                nuevos = count - antes

        # Recargar la vista actual
        current = self.carousel.current_system()
        self._on_system_changed(current)

        self.btn_refresh_hdr.setEnabled(True)

        if nuevos > 0:
            self._show_toast(f"{nuevos} juego{'s' if nuevos != 1 else ''} nuevo{'s' if nuevos != 1 else ''} encontrado{'s' if nuevos != 1 else ''}")
        else:
            self._show_toast("Lista de juegos actualizada")

    def _load_special(self, entries, display_name):
        self._stop_video()
        self._reset_info_panel()
        is_recent = (display_name == "Recientes")
        games = []
        for e in entries:
            rom_p = Path(e["rom"])
            # Saltar entradas obsoletas (ROM renombrado/movido)
            if is_recent and not rom_p.exists():
                continue
            # Usar el nombre actual del archivo como título (refleja renombrados)
            title = rom_p.stem if rom_p.exists() else e["title"]
            g = {"title": title, "rom": e["rom"], "cover": e.get("cover")}
            if is_recent and e.get("last_played"):
                g["subtitle"] = self._format_relative_date(e["last_played"])
            games.append(g)
        folder = "favorites" if display_name == "Favoritos" else "recent"
        self.carousel.set_game_count(folder, len(games))
        self.game_grid.load_games(games, folder, display_name)
        if self.current_focus_area == "GRID":
            QTimer.singleShot(0, self.game_grid.focus_first)

    def _format_relative_date(self, iso_str: str) -> str:
        from datetime import datetime, date
        try:
            dt = datetime.fromisoformat(iso_str)
            today = date.today()
            delta = (today - dt.date()).days
            if delta == 0:
                return f"Hoy · {dt.strftime('%H:%M')}"
            elif delta == 1:
                return f"Ayer · {dt.strftime('%H:%M')}"
            elif delta < 7:
                return f"Hace {delta} días"
            elif delta < 14:
                return "Hace 1 semana"
            elif delta < 30:
                return f"Hace {delta // 7} semanas"
            else:
                return dt.strftime("%d/%m/%Y")
        except Exception:
            return ""

    def _reset_info_panel(self):
        self._info_key = None
        self._info_debounce.stop()
        self.btn_dl_cover.hide()
        self.info_cover.clear()
        self.info_title.setText("Elige un juego")
        for chip in self._chips:
            chip.setVisible(False)
        self.info_desc.setText("")
        self._set_rating(0)
        self._refresh_fav_button("")
        self._refresh_cheats_button(0)

    # ══════════════════════════════════════════════════════════════════════════
    # PANEL INFO + VIDEO
    # ══════════════════════════════════════════════════════════════════════════

    def _update_info_panel(self, card, system_display=None):
        if not card: return
        self._stop_video(); self._video_timer.stop()
        sys_name = system_display or self.carousel.current_system()
        meta = get_game_metadata(card.rom_path)

        self.info_title.setText(card.title_text)
        self.info_desc.setText(
            meta.get("description") or "No hay sinopsis disponible para este juego.")

        # Chips de metadatos
        self._set_chip(self.chip_system, sys_name)
        self._set_chip(self.chip_year, meta.get("year", ""))
        self._set_chip(self.chip_genre, meta.get("genre", ""))
        self._set_chip(self.chip_players, meta.get("players", ""))
        self._set_chip(self.chip_dev, meta.get("developer", ""))

        rom = Path(card.rom_path)
        if rom.exists():
            b = rom.stat().st_size; gb = b / (1024**3)
            size_text = f"{gb:.2f} GB" if gb >= 0.1 else f"{b/(1024**2):.2f} MB"
            self._set_chip(self.chip_size, size_text)
        else:
            self._set_chip(self.chip_size, "")

        # Tiempo jugado desde stats_tracker
        try:
            secs = stats_tracker.get_play_times().get(card.rom_path, 0)
            self._set_chip(self.chip_played,
                           stats_tracker.fmt_time(secs) if secs >= 60 else "")
        except Exception:
            self._set_chip(self.chip_played, "")

        # Rating con estrellas
        try:
            rating_val = float(meta.get("rating", 0) or 0)
        except (ValueError, TypeError):
            rating_val = 0
        self._set_rating(rating_val)

        self._refresh_fav_button(card.rom_path)

        # Botón de trucos — actualizar conteo y guardar referencia
        self._current_cheat_rom    = card.rom_path
        self._current_cheat_title  = card.title_text
        self._current_cheat_system = self.SYSTEM_MAPPING.get(sys_name, sys_name.lower())
        self._refresh_cheats_button(cheat_manager.get_active_count(card.rom_path))

        # Portada
        cover = meta.get("cover") or getattr(card, "cover_path", None)
        if not cover or not Path(cover).exists():
            cover = None
        self._info_key = card.rom_path
        self._info_loader.cancel_all()
        if cover:
            self._info_loader.enqueue(card.rom_path, str(cover),
                                      (*self._info_spec, self.devicePixelRatioF()), True)
            self.btn_dl_cover.hide()
        else:
            self.info_cover.setText("Sin portada")
            from PyQt6.QtCore import QSettings
            _ss = QSettings("ManorArcade", "Scraper")
            can_download = bool(_ss.value("ss_user", "")) and bool(_ss.value("ss_pass", ""))
            if can_download:
                self._dl_card = card
                self._dl_sys  = self._system_for_rom(card.rom_path)
                self.btn_dl_cover.setText("Descargar portada")
                self.btn_dl_cover.setEnabled(True)
            self.btn_dl_cover.setVisible(can_download)
        self.theme_bg.set_cover(str(cover) if cover else None)

        # Video
        video = meta.get("video")
        if not video or not Path(video).exists():
            # Fallback: buscar en ruta convencional si metadata no tiene el campo
            system_folder = Path(card.rom_path).parent.name
            candidate = Path(f"assets/videos/{system_folder}/{card.title_text}.mp4")
            if candidate.exists():
                video = str(candidate)
                # Actualizar metadata para no repetir la búsqueda
                from scraper import load_metadata, save_metadata
                _meta_all = load_metadata()
                if card.rom_path in _meta_all:
                    _meta_all[card.rom_path]["video"] = video
                    save_metadata(_meta_all)
        if (video and Path(video).exists() and THEME.pref("show_details")
                and self._general.get("video_preview", True)):
            self._current_video_path = video
            self._video_timer.start(int(self._general.get("video_delay", 2.0) * 1000))

    def _play_bg_video(self):
        if not self._current_video_path: return
        if getattr(self, "_game_active", False): return  # no reproducir con juego abierto
        self._video_player.setVideoOutput(self.cover_video_item)
        self._video_player.setSource(
            QUrl.fromLocalFile(str(Path(self._current_video_path).absolute())))
        self._video_player.setLoops(QMediaPlayer.Loops.Infinite)
        self._video_player.play()
        self.info_cover.hide()

        view_w = self.cover_video.width() or 268
        view_h = self.cover_video.height() or 340
        self.cover_video_item.setSize(QSizeF(view_w, view_h))
        self.cover_video_scene.setSceneRect(0, 0, view_w, view_h)
        self.cover_video.fitInView(self.cover_video_item, Qt.AspectRatioMode.KeepAspectRatio)
        self.cover_video.show()

    def _stop_video(self):
        self._video_timer.stop()
        self._video_player.stop()
        self._video_player.setSource(QUrl())
        self._current_video_path = None
        if hasattr(self, 'cover_video'):
            self.cover_video.hide()
        if hasattr(self, 'info_cover'):
            self.info_cover.show()

    # ══════════════════════════════════════════════════════════════════════════
    # FAVORITOS / LANZADOR / SCRAPER
    # ══════════════════════════════════════════════════════════════════════════

    def _system_for_rom(self, rom_path: str) -> str:
        """Extrae el nombre de carpeta del sistema desde la ruta de la ROM.
        Funciona cuando el sistema activo es 'favorites' o 'recent'."""
        from pathlib import Path
        parts = Path(rom_path).parts
        for i, part in enumerate(parts):
            if part.lower() == "roms" and i + 1 < len(parts):
                return parts[i + 1]
        return self.carousel.current_folder()

    def _open_game_settings(self):
        card = self.game_grid.get_current_card()
        if not card:
            return
        if self._game_settings_dialog is None:
            self._game_settings_dialog = GameSettingsDialog(self)
            self._game_settings_dialog.setGeometry(self.rect())
        self._game_settings_dialog.setGeometry(self.rect())
        self._game_settings_dialog.open_for(
            card.title_text,
            self._system_for_rom(card.rom_path),
            card.rom_path
        )


    def _toggle_favorite_current(self):
        card = self.game_grid.get_current_card()
        if not card:
            return
        toggle_favorite(card.title_text, self.carousel.current_system(),
                        card.rom_path, getattr(card, "cover_path", None))
        self._update_info_panel(card, self.carousel.current_system())
        self.play_click_sound()
        self.carousel.set_game_count("favorites", len(get_favorites()))
        fav_now = is_favorite(card.rom_path)
        self.game_grid._vcontainer.refresh_favorites()
        self._show_toast("Añadido a favoritos" if fav_now else "Quitado de favoritos")

    def _launch_selected(self):
        card = self.game_grid.get_current_card()
        if card:
            self._launch_game(card.rom_path)

    def _launch_game(self, rom_path, system_display=None):
        self._stop_video()
        self._music.pause_for_game()   # pausa inmediata al hacer clic en "Jugar"
        sys_name   = system_display or self.carousel.current_system()
        sys_folder = self.SYSTEM_MAPPING.get(sys_name)
        # En Recientes / Favoritos sys_folder es None — extraerlo de la ruta del ROM
        if not sys_folder:
            sys_folder = self._system_for_rom(rom_path)
            sys_name   = next((k for k, v in self.SYSTEM_MAPPING.items()
                               if v == sys_folder), sys_name)

        # Obtener portada y título del juego actual
        cover_path = None
        title      = Path(rom_path).stem

        card = self.game_grid.get_current_card()
        # Verificar que el card corresponde al rom que se va a lanzar
        if card and getattr(card, "rom_path", None) == rom_path:
            title      = card.title_text
            cover_path = getattr(card, "cover_path", None)

        # Metadata del scraper (puede mejorar la portada o el título)
        meta = get_game_metadata(rom_path)
        if meta.get("cover") and Path(meta["cover"]).exists():
            cover_path = meta["cover"]
        if meta.get("title"):
            title = meta["title"]

        # Registrar en historial y estadísticas
        register_play(title, sys_name, rom_path, cover_path)
        self.carousel.set_game_count("recent", len(get_history()))
        self._current_session_id = stats_tracker.start_session(rom_path, title, sys_name)

        # Verificar BIOS antes de lanzar sistemas que la requieren
        from launcher import _base_dir as _lb
        _bios_checks = {
            "ps2": {
                "dir":   _lb() / "bios" / "ps2",
                "globs": ["*.bin", "*.BIN"],
                "name":  "PlayStation 2",
            },
            "xbox": {
                "dir":   _lb() / "bios" / "xbox",
                "files": ["mcpx_1.0.bin"],
                "name":  "Xbox",
            },
            "dreamcast": {
                "dir":   _lb() / "bios" / "dc",
                "files": ["dc_boot.bin"],
                "name":  "Dreamcast",
            },
        }
        if sys_folder in _bios_checks:
            _bc    = _bios_checks[sys_folder]
            _bdir  = _bc["dir"]
            if "globs" in _bc:
                _ok = _bdir.exists() and any(
                    list(_bdir.glob(g)) for g in _bc["globs"])
            else:
                _ok = _bdir.exists() and all(
                    (_bdir / f).exists() for f in _bc["files"])
            if not _ok:
                _missing = _bc["name"]
                self._show_error_toast(
                    f"BIOS de {_missing} no encontrada",
                    f"Copia los archivos de BIOS a: bios/{sys_folder}/"
                )
                self._music.resume_after_game()
                return

        # Aplicar ajustes por juego si existen (mezclar sobre ajustes de consola)
        if sys_folder:
            self._apply_game_overrides(rom_path, sys_folder)

        self._update_loading_screen(title, cover_path, sys_name)
        self.pending_rom = rom_path; self._pending_sys = sys_folder
        self._pending_title = title
        self.stacked.setCurrentIndex(2)
        self._fade_in_loading_page()
        QTimer.singleShot(700, self._execute_emulator)

    def _fade_in_loading_page(self):
        ov = QWidget(self._loading_page_w)
        ov.setGeometry(self._loading_page_w.rect())
        ov.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ov.setStyleSheet("background: #000;")
        ov.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        ov.show(); ov.raise_()
        eff = QGraphicsOpacityEffect(ov)
        ov.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity")
        anim.setDuration(280)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(ov.deleteLater)
        anim.start()
        self._loading_fadein_anim = anim

    def _apply_game_overrides(self, rom_path: str, sys_folder: str):
        """Mezcla ajustes por juego sobre los ajustes de consola y los escribe."""
        from console_settings import load_console_settings, CONSOLE_OPTIONS
        from config_writers import apply_settings
        overrides = get_game_settings(rom_path)
        if not overrides:
            return
        base = load_console_settings().get(sys_folder, {})
        # Rellenar defaults si la consola no tiene ajustes guardados
        for opt in CONSOLE_OPTIONS.get(sys_folder, {}).get("options", []):
            if opt["key"] not in base:
                base[opt["key"]] = opt.get("default")
        # Mapear resolution_override → resolution (quitar el prefijo _override)
        merged = dict(base)
        for key, val in overrides.items():
            real_key = key.replace("_override", "")
            # Normalizar valor de resolución a número si es posible
            if real_key == "resolution" and isinstance(val, str):
                num = val.split("x")[0].strip()
                try:
                    merged[real_key] = int(num)
                except ValueError:
                    merged[real_key] = val
            else:
                merged[real_key] = val
        apply_settings(sys_folder, merged)

    def _on_music_settings_changed(self, enabled: bool, volume: float):
        # Se emite al guardar los ajustes: releer también sonido y video
        self._general = load_settings().get("general", {})
        self._sound_enabled = self._general.get("sound", True)
        self._click.setVolume(0.4 if self._sound_enabled else 0.0)
        self._video_audio.setVolume(self._preview_volume())
        self._music.set_enabled(enabled)
        self._music.set_volume(volume)
        if enabled:
            self._music.start()  # no-op si ya hay algo sonando/pausado
        # Sincronizar slider del header sin disparar el slot de guardado
        if hasattr(self, "music_vol_hdr_slider"):
            self.music_vol_hdr_slider.blockSignals(True)
            self.music_vol_hdr_slider.setValue(int(volume * 100))
            self.music_vol_hdr_slider.blockSignals(False)

    def _execute_emulator(self):
        if not self.pending_rom: return
        self._music.pause_for_game()
        if not self._pending_sys:
            print(f"[LAUNCHER] Sistema desconocido para ROM: {self.pending_rom}")
            return
        process = launcher.launch_game(
            self._pending_sys, self.pending_rom,
            getattr(self, "_pending_title", "")
        )
        if process:
            self._game_active = True
            self._video_audio.setVolume(0.0)   # silenciar solo al lanzar juego
            self.showMinimized()
            # Desconectar monitor anterior para evitar señales duplicadas
            if hasattr(self, "monitor") and self.monitor is not None:
                try:
                    self.monitor.process_finished.disconnect(self._on_game_closed)
                except Exception:
                    pass
            self.monitor = ProcessMonitor(process)
            self.monitor.process_finished.connect(self._on_game_closed)
            self.monitor.start()
        else:
            if hasattr(self, '_loading_dot_timer'):
                self._loading_dot_timer.stop()
            self._music.resume_after_game()
            self.stacked.setCurrentIndex(1)
            sys_display = next(
                (k for k, v in self.SYSTEM_MAPPING.items() if v == self._pending_sys),
                self._pending_sys or "este sistema"
            )
            self._show_error_toast(
                f"No se pudo iniciar el emulador — {sys_display}",
                "Verifica la ruta del emulador en Ajustes"
            )

    def _on_game_closed(self, exit_code: int = 0):
        if getattr(self, "_game_closing", False):
            return
        self._game_closing = True
        try:
            self.monitor.process_finished.disconnect(self._on_game_closed)
        except Exception:
            pass
        if hasattr(self, '_loading_dot_timer'):
            self._loading_dot_timer.stop()
        self.stacked.setCurrentIndex(1)
        QTimer.singleShot(200, self._restore_after_game)

        # Códigos negativos en Windows = NT STATUS codes (crash, access violation, etc.)
        # -1 lo usan algunos emuladores para cierre normal — lo ignoramos
        if exit_code < -1:
            sys_display = next(
                (k for k, v in self.SYSTEM_MAPPING.items()
                 if v == getattr(self, "_pending_sys", "")),
                getattr(self, "_pending_sys", "Emulador") or "Emulador"
            )
            _code = exit_code
            QTimer.singleShot(900, lambda: self._show_error_toast(
                f"{sys_display}: el emulador cerró inesperadamente",
                f"Código de salida: {_code} — puede faltar una BIOS o el juego no es compatible"
            ))

    def _restore_after_game(self):
        self._game_active = False
        self._video_audio.setVolume(self._preview_volume())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self._music.resume_after_game()
        self._game_closing = False
        stats_tracker.end_session(getattr(self, "_current_session_id", ""))
        self._current_session_id = ""
        card = self.game_grid.get_current_card()
        if card:
            self._update_info_panel(card)

    # ══════════════════════════════════════════════════════════════════════════
    # MENU DE PAUSA
    # ══════════════════════════════════════════════════════════════════════════

    def _open_pause_menu(self):
        if not self._pause_menu: return
        if hasattr(self, "cover_video"):
            self.cover_video.hide()
        mp = self.main_page
        self._pause_menu.setGeometry(0, 0, mp.width(), mp.height())
        self._pause_menu.show_menu()
        self._pause_menu.raise_()

    def _on_pause_action(self, action: str):
        if action == "resume":
            pass
        elif action == "random":
            self._pause_menu.close_menu()
            QTimer.singleShot(200, self._launch_random)
        elif action == "scraper":
            self._open_scraper()
        elif action == "stats":
            self._open_stats()
        elif action == "profile":
            self._pause_menu.hide_menu()
            self._open_profile()
        elif action == "favorites":
            self._toggle_favorite_current()
        elif action == "personalize":
            self._open_personalize()
        elif action == "recent":
            self.carousel._select_by_folder("recent")
        elif action == "sound":
            self._sound_enabled = not self._sound_enabled
            vol = 0.4 if self._sound_enabled else 0.0
            self._click.setVolume(vol)
            self._video_audio.setVolume(self._preview_volume())
            for btn in self._pause_menu._buttons:
                if btn.action == "sound":
                    btn.set_icon(Icon.VOLUME if self._sound_enabled else Icon.MUTE)
                    btn.setText("Sonido" if self._sound_enabled else "Sonido apagado")
        elif action == "console_settings":
            self._open_console_settings(embed_in_pause=True)
        elif action == "settings":
            self._open_settings(embed_in_pause=False)
        elif action == "updates":
            self._pause_menu.hide_menu()
            self._open_update_screen()
        elif action == "quit":
            self._request_exit()

    # ══════════════════════════════════════════════════════════════════════════
    # GAMEPAD HOTPLUG
    # ══════════════════════════════════════════════════════════════════════════

    @pyqtSlot(str)
    def _on_gamepad_connected(self, name: str):
        self._show_toast(f"Mando conectado: {name}")

    @pyqtSlot()
    def _on_gamepad_disconnected(self):
        self._show_toast("Mando desconectado - reconectando...")

    @pyqtSlot(str)
    def _on_battery_low(self, level: str):
        if level == "EMPTY":
            self._show_battery_warning("Batería casi vacía: conecta el mando ahora", urgent=True)
        else:
            self._show_battery_warning("Batería baja del mando (menos del 20 %)")

    def _show_toast(self, message: str):
        toast = QLabel(message, self.main_page)
        toast.setStyleSheet(
            f"background: {THEME['bg_card_hover']}; border-radius: 16px; color: #ffffff;"
            "font-size: 15px; font-weight: 600; padding: 14px 24px;"
        )
        toast.adjustSize()
        toast.move(
            (self.main_page.width() - toast.width()) // 2,
            self.main_page.height() - 120
        )
        toast.show(); toast.raise_()
        QTimer.singleShot(3000, toast.deleteLater)

    def _show_battery_warning(self, message: str, urgent: bool = False):
        # Eliminar aviso anterior si existe
        if hasattr(self, "_battery_widget") and self._battery_widget:
            try:
                self._battery_widget.deleteLater()
            except Exception:
                pass

        w = QWidget(self.main_page)
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bg_color = "rgba(140,20,20,0.95)" if urgent else "rgba(120,80,0,0.95)"
        w.setStyleSheet(f"""
            background: {bg_color};
            border-radius: 12px;
        """)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(10)

        icon = QLabel("🪫" if urgent else "🔋")
        icon.setStyleSheet("font-size:18px; background:transparent;")
        lay.addWidget(icon)

        txt = QLabel(message)
        txt.setStyleSheet("color:#fff; font-size:14px; font-weight:600; background:transparent;")
        lay.addWidget(txt, stretch=1)

        close = QPushButton("✕")
        close.setFixedSize(22, 22)
        close.setStyleSheet(
            "QPushButton{background:transparent;border:none;color:rgba(255,255,255,0.5);"
            "font-size:12px;border-radius:11px;}"
            "QPushButton:hover{color:#fff;background:rgba(255,255,255,0.15);}")
        close.clicked.connect(w.deleteLater)
        lay.addWidget(close)

        w.adjustSize()
        w.setFixedWidth(400)
        w.move((self.main_page.width() - 400) // 2, 76)
        w.show(); w.raise_()
        self._battery_widget = w

        # Auto-ocultar después de 8 segundos (urgente: 12)
        QTimer.singleShot(12000 if urgent else 8000, lambda: w.deleteLater() if w else None)

    def _kill_current_game(self):
        """Mata el emulador activo y vuelve a Manor Arcade (START+SELECT)."""
        if hasattr(self, 'monitor') and self.monitor and self.monitor.process:
            try:
                self.monitor.process.terminate()
                print("[MANOR] Juego cerrado por combo START+SELECT")
            except Exception as e:
                print(f"[MANOR] Error al cerrar juego: {e}")

    def _request_exit(self):
        """Mostrar diálogo de confirmación de salida."""
        if self._exit_dialog and self.stacked.currentIndex() == 1:
            self._exit_dialog.setGeometry(0, 0,
                self.main_page.width(), self.main_page.height())
            self._exit_dialog.show_dialog()
            self._exit_dialog.raise_()

    def _quit_app(self):
        self._stop_video()
        THEME.save()
        self._info_loader.stop()
        shutdown_loader()
        self._restore_taskbar()
        self.gamepad_thread.stop()
        self.gamepad_thread.wait()
        QApplication.quit()

    def _restore_taskbar(self):
        if self._kiosk_enabled:
            self._disable_kiosk()
        try:
            from kiosk import show_taskbar
            show_taskbar()
        except Exception:
            pass
        self.showNormal()
        self.hide()
        QApplication.processEvents()

    def _restart_app(self):
        self._stop_video()

        # Liberar audio antes de salir
        if hasattr(self, "_music"):
            try: self._music.stop()
            except Exception: pass

        self._restore_taskbar()
        self.hide()
        QApplication.processEvents()

        self.gamepad_thread.stop()
        self.gamepad_thread.wait()

        # Lanzar nueva instancia ANTES de cerrar la actual
        import subprocess
        if getattr(sys, "frozen", False):
            # Exe compilado: sys.executable ya ES la app
            _cmd = [sys.executable] + sys.argv[1:]
        else:
            # Desarrollo: sys.executable es python.exe, argv[0] es el script
            _cmd = [sys.executable] + sys.argv
        subprocess.Popen(_cmd)

        # Salir limpiamente — libera todos los recursos (audio, video, handles)
        QApplication.quit()

    def _resume_from_exit(self):
        pass  # Solo cerrar el diálogo, ya lo hace ExitDialog

    def _minimize_app(self):
        """Minimiza Manor Arcade a la barra de tareas sin cerrarlo."""
        if self._kiosk_enabled:
            self._disable_kiosk()
        self.showMinimized()

    def _show_setup_wizard(self):
        from setup_wizard import SetupWizard
        if hasattr(self, "main_page"):
            self.main_page.hide()
        self._wizard = SetupWizard(self)
        self._wizard.setGeometry(0, 0, self.width(), self.height())
        self._wizard.finished.connect(self._on_wizard_done)
        self._wizard.show()
        self._wizard.raise_()

    def _on_wizard_done(self, config: dict):
        if hasattr(self, "_wizard"):
            self._wizard.hide()
            self._wizard.deleteLater()
            del self._wizard
        if hasattr(self, "main_page"):
            self.main_page.show()
        # Aplicar modo kiosco si el usuario lo eligió
        if config.get("kiosk"):
            self._enable_kiosk()

    def _enable_kiosk(self):
        try:
            from kiosk import enable_kiosk
            enable_kiosk(self)
            self._kiosk_enabled = True
            # Agregar botón para salir del kiosco en ajustes
        except Exception as e:
            print(f"[KIOSK] {e}")

    def _disable_kiosk(self):
        try:
            from kiosk import disable_kiosk
            disable_kiosk(self)
            self._kiosk_enabled = False
        except Exception as e:
            print(f"[KIOSK] {e}")

    def _update_header_focus(self):
        """Actualiza el estilo de los botones del header según el foco."""
        for i, b in enumerate(self._header_items):
            on = i == self._header_focus
            if on or getattr(b, "_hl", False):
                b.setStyleSheet(ui_kit.soft_qss(focused=on))
            b._hl = on

    def _on_music_vol_hdr(self, value: int):
        """Slider de volumen de música en el header."""
        v = value / 100.0
        self._music.set_volume(v)
        self.music_vol_hdr_slider.setToolTip(f"Volumen de la música: {value}%")
        # Persistir en settings
        from settings_screen import load_settings, save_settings
        data = load_settings()
        data.setdefault("general", {})["music_volume"] = v
        save_settings(data)

    def _toggle_music(self):
        """Pausa o reanuda la música de fondo."""
        if not hasattr(self, "_music"): return
        from PyQt6.QtMultimedia import QMediaPlayer
        playing = self._music._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if playing:
            self._music._player.pause()
            self.btn_music_hdr.setIcon(ui_kit.icon(Icon.PAUSE))
        else:
            self._music._player.play()
            self.btn_music_hdr.setIcon(ui_kit.icon(Icon.MUSIC))

    def _open_scraper(self):
        self._stop_video()
        if self.notif_bar: self._notif_dismiss()
        if self._pause_menu and self._pause_menu.isVisible():
            self._pause_menu.hide_menu()
        # Si había un scraping en background, reconectar la UI
        if self.scraper_page.is_scraping():
            self.scraper_page.reattach_if_running()
        self.scraper_overlay.show_panel()

    def _close_scraper(self):
        self.scraper_overlay.hide_panel()
        self._on_system_changed(self.carousel.current_system())

    def _open_stats(self):
        self._stop_video()
        if self.notif_bar: self._notif_dismiss()
        if self._pause_menu and self._pause_menu.isVisible():
            self._pause_menu.hide_menu()
        self.stats_page.refresh()
        self.stats_overlay.show_panel()

    def _close_stats(self):
        self.stats_overlay.hide_panel()

    def _launch_random(self):
        """Elige un juego al azar de la biblioteca actual y lo lanza."""
        card = self.game_grid.select_random()
        if not card:
            self._show_toast("No hay juegos para elegir")
            return
        rom, sys_display = card.rom_path, self.carousel.current_system()
        QTimer.singleShot(400, lambda: self._launch_game(rom, sys_display))

    def _open_cheats(self):
        rom    = getattr(self, "_current_cheat_rom", "")
        title  = getattr(self, "_current_cheat_title", "")
        system = getattr(self, "_current_cheat_system", "")
        if not rom:
            return
        self._stop_video()
        if self.notif_bar: self._notif_dismiss()
        if self._pause_menu and self._pause_menu.isVisible():
            self._pause_menu.hide_menu()
        self.cheat_page.set_game(rom, title, system)
        self.cheat_overlay.show_panel()

    def _close_cheats(self):
        self.cheat_overlay.hide_panel()
        # Refrescar el botón de trucos con el nuevo conteo
        rom = getattr(self, "_current_cheat_rom", "")
        if rom:
            self._refresh_cheats_button(cheat_manager.get_active_count(rom))

    def _on_scraper_overlay_closed(self):
        pass

    def _on_scraping_bg(self, running: bool):
        """Muestra u oculta el badge de scraping en el botón de portadas."""
        self.btn_scraper.full_text = "  Descargando…" if running else "  Portadas"
        self.btn_scraper.setIcon(
            ui_kit.icon(Icon.DOWNLOAD if running else Icon.PHOTO,
                        THEME["accent"] if running else "#F4F6FB"))
        self._fit_header()

    def _on_scraping_done(self):
        """Toast de notificación cuando el scraping termina en background."""
        toast = QLabel("Listo: portadas y videos descargados", self.main_page)
        toast.setStyleSheet(
            "background: rgba(20,160,80,0.93); border-radius: 10px; color: white; "
            "font-size: 13px; font-weight: bold; padding: 12px 24px;")
        toast.adjustSize()
        toast.move((self.main_page.width() - toast.width()) // 2,
                   self.main_page.height() - 90)
        toast.show(); toast.raise_()
        QTimer.singleShot(4000, toast.deleteLater)
        self._refresh_game_list()

    # ══════════════════════════════════════════════════════════════════════════
    # GAMEPAD
    # ══════════════════════════════════════════════════════════════════════════

    @pyqtSlot(str)
    def handle_gamepad_move(self, direction):
        self._reset_inactivity()
        if hasattr(self, "_screensaver") and self._screensaver.isVisible():
            self._screensaver._dismiss(); return
        if self.stacked.currentIndex() == 0:
            self.intro.skip(); return
        # Teclado virtual tiene prioridad máxima
        if hasattr(self, "game_grid") and hasattr(self.game_grid, "_kb") and self.game_grid._kb.isVisible():
            self.game_grid._kb.handle_gamepad_move(direction); return
        if self._personalize.isVisible():
            self._personalize.handle_gamepad_move(direction); return
        # Pause menu tiene prioridad
        if self._pause_menu and self._pause_menu.isVisible():
            self._pause_menu.navigate(direction); return
        # Exit dialog
        if self._exit_dialog and self._exit_dialog.isVisible():
            self._exit_dialog.handle_gamepad_move(direction); return
        # Settings overlay
        if self.settings_overlay.isVisible():
            self.settings_page.handle_gamepad_move(direction); return
        # Console settings overlay
        if self.console_settings_overlay.isVisible():
            self.console_settings_page.handle_gamepad_move(direction); return
        # Scraper overlay
        if self.scraper_overlay.isVisible():
            self.scraper_page.handle_gamepad_move(direction); return
        # Novedades overlay
        if self.update_overlay.isVisible():
            self.update_page.handle_gamepad_move(direction); return
        # Estadísticas overlay
        if self.stats_overlay.isVisible():
            self.stats_page.handle_gamepad_move(direction); return
        # Perfil overlay
        if hasattr(self, "profile_overlay") and self.profile_overlay.isVisible():
            self.profile_page.handle_gamepad_move(direction); return
        if self.stacked.currentIndex() != 1: return

        if self.current_focus_area == "HEADER":
            if direction == "LEFT":
                self._header_focus = max(0, (self._header_focus or 1) - 1)
                self._update_header_focus()
            elif direction == "RIGHT":
                self._header_focus = min(len(self._header_items) - 1,
                                         (self._header_focus or 0) + 1)
                self._update_header_focus()
            elif direction == "DOWN":
                self._leave_header()
            return

        if self.current_focus_area == "CAROUSEL":
            if direction == "UP":
                # Subir en el sidebar vertical
                if self.carousel._current_index > 0:
                    self.carousel.move_left()
                    self.play_click_sound()
                else:
                    self._enter_header("CAROUSEL")
            elif direction == "DOWN":
                # Bajar en el sidebar vertical
                if self.carousel._current_index < len(self.carousel._items) - 1:
                    self.carousel.move_right()
                    self.play_click_sound()
                # Al final de la lista no hace nada (no cae al grid accidentalmente)
            elif direction == "RIGHT":
                # Derecha = entrar al grid de juegos
                if self.game_grid.has_games():
                    self.current_focus_area = "GRID"
                    self.game_grid.focus_current()
                    self._update_zone_ui("GRID")
                    self.play_click_sound()
            elif direction == "LEFT":
                # Izquierda en sidebar: no hace nada (ya estamos en el borde izq)
                pass

        elif self.current_focus_area == "SEARCH_BAR":
            if direction == "UP":
                self.game_grid.set_search_focused(False)
                self.current_focus_area = "CAROUSEL"
                self._update_zone_ui("CAROUSEL")
                self.play_click_sound()
            elif direction == "DOWN":
                self.game_grid.set_search_focused(False)
                if self.game_grid.has_games():
                    self.current_focus_area = "GRID"
                    self.game_grid.focus_current()
                    self._update_zone_ui("GRID")
                    self.play_click_sound()

        elif self.current_focus_area == "GRID":
            result = self.game_grid.move(direction)
            if result == "moved":
                self.play_click_sound()
            elif result == "left":      # borde izquierdo → consolas
                self._leave_grid()
            elif result == "up":        # primera fila → cabecera
                self._stop_video()
                self.game_grid.clear_selection()
                self._enter_header("GRID")

    def _enter_header(self, origin: str):
        self._header_origin = origin
        self.current_focus_area = "HEADER"
        self._header_focus = 0
        self._update_header_focus()
        self._update_zone_ui("HEADER")
        self.play_click_sound()

    def _leave_header(self):
        """Vuelve a donde estaba: a la cuadrícula o a las consolas."""
        back_to_grid = self._header_origin == "GRID" and self.game_grid.has_games()
        self.current_focus_area = "GRID" if back_to_grid else "CAROUSEL"
        self._header_focus = None
        self._update_header_focus()
        if back_to_grid:
            self.game_grid.focus_current()
        self._update_zone_ui(self.current_focus_area)
        self.play_click_sound()

    def _leave_grid(self):
        self.game_grid.clear_selection()
        self.current_focus_area = "CAROUSEL"
        self._update_zone_ui("CAROUSEL")
        self.play_click_sound()

    @pyqtSlot(str)
    def handle_gamepad_button(self, button):
        self._reset_inactivity()
        if hasattr(self, "_screensaver") and self._screensaver.isVisible():
            self._screensaver._dismiss(); return
        if self.stacked.currentIndex() == 0:
            self.intro.skip(); return
        # Teclado virtual tiene prioridad máxima
        if hasattr(self, "game_grid") and hasattr(self.game_grid, "_kb") and self.game_grid._kb.isVisible():
            self.game_grid._kb.handle_gamepad_button(button); return
        if self._personalize.isVisible():
            self._personalize.handle_gamepad_button(button); return
        # Pause menu tiene prioridad
        if self._pause_menu and self._pause_menu.isVisible():
            if self._pause_menu._views.currentIndex() == 1:
                # En vista de contenido embebido (Ajustes / Ajustes de consola).
                # BACK se delega primero al widget embebido para que maneje su
                # propia navegación interna (ej. de "ajustes de PS2" -> lista
                # de consolas); solo si el widget emite su señal "closed"/"back"
                # de nivel superior, _close_settings/_close_console_settings
                # detectan que está embebido y llaman a show_menu_view().
                if button == "ACCEPT":
                    self._pause_menu.accept()
                elif self._pause_menu._embedded_widget:
                    self._pause_menu._embedded_widget.handle_gamepad_button(button)
                return
            if button == "ACCEPT": self._pause_menu.accept()
            elif button in ("BACK", "MENU"): self._pause_menu.hide_menu()
            return
        # Exit dialog
        if self._exit_dialog and self._exit_dialog.isVisible():
            self._exit_dialog.handle_gamepad_button(button); return
        # Settings overlay
        if self.settings_overlay.isVisible():
            self.settings_page.handle_gamepad_button(button); return
        # Console settings overlay
        if self.console_settings_overlay.isVisible():
            self.console_settings_page.handle_gamepad_button(button); return
        # Scraper overlay — B para volver, A para iniciar
        if self.scraper_overlay.isVisible():
            self.scraper_page.handle_gamepad_button(button); return
        # Novedades overlay
        if self.update_overlay.isVisible():
            self.update_page.handle_gamepad_button(button); return
        # Estadísticas overlay
        if self.stats_overlay.isVisible():
            self.stats_page.handle_gamepad_button(button); return
        # Perfil overlay
        if hasattr(self, "profile_overlay") and self.profile_overlay.isVisible():
            self.profile_page.handle_gamepad_button(button); return
        if self.stacked.currentIndex() != 1: return

        if button == "ACCEPT":
            if self.current_focus_area == "HEADER":
                self._header_items[self._header_focus or 0].click()
                return
            elif self.current_focus_area == "SEARCH_BAR":
                # Confirmar = abrir teclado virtual
                self.game_grid.open_keyboard()
            elif self.current_focus_area == "CAROUSEL":
                if self.game_grid.has_games():
                    self.current_focus_area = "GRID"
                    self.game_grid.focus_current()
                    self._update_zone_ui("GRID")
                    self.play_click_sound()
            elif self.current_focus_area == "GRID":
                card = self.game_grid.get_current_card()
                if card:
                    self._launch_game(card.rom_path)
        elif button == "BACK":
            if self.current_focus_area == "HEADER":
                self._leave_header()
            elif self.current_focus_area == "SEARCH_BAR":
                self.game_grid.set_search_focused(False)
                self.current_focus_area = "CAROUSEL"
                self._update_zone_ui("CAROUSEL")
                self.play_click_sound()
            elif self.current_focus_area == "GRID":
                self._stop_video()
                self._leave_grid()
        elif button == "FAVORITE": self._toggle_favorite_current()
        elif button == "SEARCH":
            # □ abre el teclado en el grid; si ya está abierto lo cierra
            kb = getattr(self.game_grid, "_kb", None)
            if kb and kb.isVisible():
                kb.close_kb()
            elif self.current_focus_area in ("GRID", "CAROUSEL"):
                self.current_focus_area = "GRID"
                self.game_grid.open_keyboard()
        elif button == "PREV_SYSTEM":

            if self.current_focus_area == "GRID":
                self.game_grid.clear_selection()
            elif self.current_focus_area == "HEADER":
                self._header_focus = None
                self._update_header_focus()
            if self.current_focus_area == "SEARCH_BAR":
                self.game_grid.set_search_focused(False)
            self.carousel.move_left()
            self.current_focus_area = "CAROUSEL"
            self._update_zone_ui("CAROUSEL")
            self._stop_video()
            self.play_click_sound()
        elif button == "NEXT_SYSTEM":

            if self.current_focus_area == "GRID":
                self.game_grid.clear_selection()
            elif self.current_focus_area == "HEADER":
                self._header_focus = None
                self._update_header_focus()
            if self.current_focus_area == "SEARCH_BAR":
                self.game_grid.set_search_focused(False)
            self.carousel.move_right()
            self.current_focus_area = "CAROUSEL"
            self._update_zone_ui("CAROUSEL")
            self._stop_video()
            self.play_click_sound()
        elif button == "KILL_GAME": self._kill_current_game()
        elif button == "MENU":
            # START/OPTIONS: abrir/cerrar menu de pausa
            # No abrir si hay un juego corriendo (Manor Arcade minimizado)
            _game_running = (
                hasattr(self, "monitor") and self.monitor is not None
                and self.monitor.process is not None
                and self.monitor.process.poll() is None
            )
            if self._pause_menu and self._pause_menu.isVisible():
                self._pause_menu.hide_menu()
                if self._current_video_path and hasattr(self, "cover_video"):
                    self.cover_video.show()
            elif not _game_running:
                self._open_pause_menu()
        elif button == "BACK" and self._exit_dialog and self._exit_dialog.isVisible():
            self._exit_dialog._cancel()

    def play_click_sound(self):
        if self._click.volume() > 0:
            self._click.play()

    def mousePressEvent(self, event):
        self._reset_inactivity()
        if hasattr(self, "_screensaver") and self._screensaver.isVisible():
            self._screensaver._dismiss()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._reset_inactivity()
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        self._reset_inactivity()
        if hasattr(self, "_screensaver") and self._screensaver.isVisible():
            self._screensaver._dismiss()
            return
        k = event.key()
        if k == Qt.Key.Key_F5:
            self._refresh_game_list(); return
        if k == Qt.Key.Key_Escape:
            if self._personalize.isVisible():
                self._personalize.close_panel()
            elif self._pause_menu and self._pause_menu.isVisible():
                self._pause_menu.hide_menu()
            elif self.settings_overlay.isVisible():
                self._close_settings()
            elif self.console_settings_overlay.isVisible():
                self._close_console_settings()
            elif self.scraper_overlay.isVisible():
                self._close_scraper()
            elif (self._game_settings_dialog and
                  self._game_settings_dialog.isVisible()):
                self._game_settings_dialog.hide_dialog()
            elif (self._exit_dialog and self._exit_dialog.isVisible()):
                pass  # el diálogo de salida maneja su propio Escape
            elif self.current_focus_area == "GRID":
                self._leave_grid()
            else:
                self._request_exit()
        elif k == Qt.Key.Key_F: self._toggle_favorite_current()
        elif k == Qt.Key.Key_Tab: self._open_scraper()
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self._stop_video()
        THEME.save()
        self._restore_taskbar()
        self.gamepad_thread.stop(); self.gamepad_thread.wait()
        self._info_loader.stop(); shutdown_loader()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Fuente global con fallbacks para emoji y símbolos Unicode
    from PyQt6.QtGui import QFont, QIcon
    _base_font = QFont()
    _base_font.setFamilies(["Segoe UI", "Segoe UI Emoji", "Segoe UI Symbol",
                            "Apple Color Emoji", "Noto Color Emoji", "sans-serif"])
    _base_font.setPointSize(10)
    app.setFont(_base_font)

    # Icono de barra de tareas y título de ventana
    _icon_path = _res("assets/logos/icon.ico")
    if os.path.exists(_icon_path):
        app.setWindowIcon(QIcon(_icon_path))

    window = ManorArcade()
    window.setWindowIcon(app.windowIcon())
    window.show()

    sys.exit(app.exec())