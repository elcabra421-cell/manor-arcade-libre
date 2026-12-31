"""
gamepad_reader.py
Lector de mando con reconexión automática en caliente.
Soporta layout PlayStation, Xbox y mandos genéricos DirectInput (Steren, etc.)
"""
import time
import os
from PyQt6.QtCore import QThread, pyqtSignal


def _detect_layout(name: str, num_buttons: int) -> str:
    """
    Devuelve el tipo de layout según el nombre del mando:
    'ps'      → DualShock / DualSense
    'xbox'    → Xbox / XInput
    'generic' → Cualquier otro (DirectInput genérico, Steren, etc.)
    """
    n = name.lower()
    if any(x in n for x in ["dualshock", "dualsense", "sony",
                              "wireless controller", "ps3", "ps4", "ps5"]):
        return "ps"
    if any(x in n for x in ["xbox", "xinput", "microsoft", "045e"]):
        return "xbox"
    return "generic"


# ── Mapas de botones por layout ───────────────────────────────────────────────
#
#  PlayStation (DualShock 4 / DualSense via SDL):
#    0=Cross  1=Circle  2=Square  3=Triangle
#    4=L1  5=R1  6=L2  7=R2  8=Share  9=Options  10=L3  11=R3
#
#  Xbox (XInput via SDL):
#    0=A  1=B  2=X  3=Y
#    4=LB  5=RB  6=Back  7=Start  8=LS  9=RS
#
#  Genérico DirectInput (Steren STN-154, clones PS2, etc.):
#    0=□  1=×  2=○  3=△   (o 0=A 1=B 2=X 3=Y según fabricante)
#    4=L1  5=R1  6=L2  7=R2  8=Select  9=Start  10=L3  11=R3

_BUTTON_MAPS = {
    # SDL en Windows con HIDAPI pasa los mandos conocidos por su base de datos de
    # controladores, usando la numeración estándar SDL GameController:
    #   0=A/Cross  1=B/Circle  2=X/Square  3=Y/Triangle
    #   4=Back  5=Guide  6=Start/Options  7=L3  8=R3
    #   9=L1  10=R1  11=D-Up  12=D-Down  13=D-Left  14=D-Right
    #
    # Los D-pad como botones (11-14) son manejados en la lógica de movimiento,
    # no aquí.  L1/R1 raw (4/5) se mantienen como alias por compatibilidad.
    "ps": {
        0: "ACCEPT",       # Cross
        1: "BACK",         # Circle
        2: "SEARCH",       # Square
        3: "FAVORITE",     # Triangle
        4: "PREV_SYSTEM",  # L1 (raw DirectInput fallback)
        5: "NEXT_SYSTEM",  # R1 (raw DirectInput fallback)
        6: "MENU",         # Options/Start (SDL game controller estándar)
        9: "PREV_SYSTEM",  # L1 (SDL game controller estándar)
        10: "NEXT_SYSTEM", # R1 (SDL game controller estándar)
    },
    "xbox": {
        0: "ACCEPT",       # A
        1: "BACK",         # B
        2: "SEARCH",       # X
        3: "FAVORITE",     # Y
        4: "PREV_SYSTEM",  # LB (raw) / Back (game controller - aceptable)
        5: "NEXT_SYSTEM",  # RB (raw) / Guide (game controller - aceptable)
        6: "MENU",         # Start (SDL game controller estándar)
        7: "MENU",         # Start vía XInput raw
        9: "PREV_SYSTEM",  # LB (SDL game controller estándar)
        10: "NEXT_SYSTEM", # RB (SDL game controller estándar)
    },
    "generic": {
        0: "ACCEPT",       # A / South (SDL game controller estándar)
        1: "BACK",         # B / East
        2: "SEARCH",       # X / West
        3: "FAVORITE",     # Y / North
        4: "PREV_SYSTEM",  # L1 raw / Back (game controller - aceptable)
        5: "NEXT_SYSTEM",  # R1 raw / Guide (game controller - aceptable)
        6: "MENU",         # Start (SDL game controller estándar)
        8: "MENU",         # Select / R3 (backup para mandos DirectInput puros)
        9: "PREV_SYSTEM",  # L1 (SDL game controller estándar)
        10: "NEXT_SYSTEM", # R1 (SDL game controller estándar)
    },
}

# Combo para cerrar el emulador: buttons que deben estar presionados
_KILL_COMBOS = {
    "ps":      (4, 6),    # L1 (raw) + Options
    "xbox":    (4, 6),    # LB (raw) + Start
    "generic": (4, 6),    # L1 (raw) + Start
}


class GamepadReader(QThread):
    move_signal          = pyqtSignal(str)
    button_signal        = pyqtSignal(str)
    connected_signal     = pyqtSignal(str)
    disconnected_signal  = pyqtSignal()

    DEADZONE           = 0.45
    DELAY_ENTRE_MOVS   = 0.20
    RECONNECT_INTERVAL = 2.0

    def __init__(self):
        super().__init__()
        self.running             = True
        self.last_move_time      = 0
        self._kill_combo_active  = False

    def stop(self):
        self.running = False

    def run(self):
        # XInput causa reset USB en mandos genéricos (Steren y clones Xbox 360)
        # produciendo un loop infinito de conecta/desconecta.  DirectInput/HID
        # no envía el paquete de inicialización que provoca el reset.
        os.environ["SDL_XINPUT_ENABLED"]    = "0"
        os.environ["SDL_JOYSTICK_RAWINPUT"] = "0"
        os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

        import pygame
        pygame.init()
        pygame.joystick.init()

        joystick       = None
        layout         = "generic"
        btn_map        = _BUTTON_MAPS["generic"]
        kill_combo     = _KILL_COMBOS["generic"]
        clock          = pygame.time.Clock()
        last_reconnect = 0
        connected_at   = 0   # timestamp de la última conexión (debounce)

        while self.running:
            clock.tick(60)

            # ── Intentar conectar mando ────────────────────────────────────────
            if joystick is None:
                now = time.time()
                if now - last_reconnect >= self.RECONNECT_INTERVAL:
                    last_reconnect = now
                    pygame.joystick.quit()
                    pygame.joystick.init()
                    if pygame.joystick.get_count() > 0:
                        joystick = pygame.joystick.Joystick(0)
                        joystick.init()
                        name        = joystick.get_name()
                        n_buttons   = joystick.get_numbuttons()
                        n_axes      = joystick.get_numaxes()
                        n_hats      = joystick.get_numhats()
                        layout      = _detect_layout(name, n_buttons)
                        btn_map     = _BUTTON_MAPS[layout]
                        kill_combo  = _KILL_COMBOS[layout]
                        connected_at = time.time()
                        self.connected_signal.emit(name)
                        print(f"[MANDO] Conectado: {name!r}  "
                              f"layout={layout}  "
                              f"botones={n_buttons}  ejes={n_axes}  hats={n_hats}")
                continue

            # ── Procesar eventos ───────────────────────────────────────────────
            try:
                for event in pygame.event.get():
                    if not self.running:
                        break

                    if event.type == pygame.JOYDEVICEREMOVED:
                        elapsed = time.time() - connected_at
                        joystick.quit()
                        joystick = None
                        if elapsed < 1.5:
                            # Reset rápido de XInput en mandos genéricos —
                            # reconectar silenciosamente sin notificar a la UI
                            print("[MANDO] Reset rápido detectado, reconectando...")
                            last_reconnect = 0   # forzar intento inmediato
                        else:
                            print("[MANDO] Desconectado.")
                            self.disconnected_signal.emit()
                        break

                    if event.type == pygame.JOYBUTTONDOWN:
                        print(f"[MANDO] Botón: {event.button}")
                        action = btn_map.get(event.button)
                        if action:
                            self.button_signal.emit(action)

                # Combo para cerrar emulador
                if joystick:
                    n = joystick.get_numbuttons()
                    b0, b1 = kill_combo
                    if n > max(b0, b1):
                        combo_held = joystick.get_button(b0) and joystick.get_button(b1)
                        if combo_held and not self._kill_combo_active:
                            self._kill_combo_active = True
                            self.button_signal.emit("KILL_GAME")
                            try:
                                import subprocess
                                EMULATORS = [
                                    "PPSSPPWindows64.exe", "pcsx2-qt.exe",
                                    "duckstation-qt-x64-ReleaseLTCG.exe",
                                    "Project64.exe", "snes9x-x64.exe",
                                    "Mesen.exe", "Dolphin.exe",
                                    "melonDS.exe", "mGBA.exe", "flycast.exe",
                                    "Cemu.exe", "xemu.exe", "rpcs3.exe",
                                ]
                                _NO_WIN = 0x08000000
                                for exe in EMULATORS:
                                    subprocess.run(
                                        ["taskkill", "/F", "/IM", exe],
                                        capture_output=True,
                                        creationflags=_NO_WIN
                                    )
                            except Exception as e:
                                print(f"[MANDO] Error al cerrar emulador: {e}")
                        elif not combo_held:
                            self._kill_combo_active = False

                if joystick is None:
                    continue

                # ── Movimiento con cooldown ────────────────────────────────────
                now = time.time()
                if now - self.last_move_time > self.DELAY_ENTRE_MOVS:
                    direction = None

                    # Palanca izquierda (ejes 0/1)
                    if joystick.get_numaxes() >= 2:
                        ax = joystick.get_axis(0)
                        ay = joystick.get_axis(1)
                        if   ay < -self.DEADZONE: direction = "UP"
                        elif ay >  self.DEADZONE: direction = "DOWN"
                        elif ax < -self.DEADZONE: direction = "LEFT"
                        elif ax >  self.DEADZONE: direction = "RIGHT"

                    # Cruceta HAT (el más fiable en mandos genéricos)
                    if not direction and joystick.get_numhats() > 0:
                        hx, hy = joystick.get_hat(0)
                        if   hy ==  1: direction = "UP"
                        elif hy == -1: direction = "DOWN"
                        elif hx == -1: direction = "LEFT"
                        elif hx ==  1: direction = "RIGHT"

                    # Cruceta como botones (DualSense/DS4 modo raw: 11-14)
                    if not direction and joystick.get_numbuttons() >= 15:
                        if   joystick.get_button(11): direction = "UP"
                        elif joystick.get_button(12): direction = "DOWN"
                        elif joystick.get_button(13): direction = "LEFT"
                        elif joystick.get_button(14): direction = "RIGHT"

                    if direction:
                        self.move_signal.emit(direction)
                        self.last_move_time = now

            except Exception as e:
                print(f"[MANDO] Error: {e}")
                joystick = None
                self.disconnected_signal.emit()

        try:
            pygame.joystick.quit()
            pygame.quit()
        except Exception:
            pass
