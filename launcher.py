"""
launcher.py — Usa emuladores en la carpeta emulators/ junto al exe.
"""
import subprocess
import sys
import os
from pathlib import Path


def _clean_env() -> dict:
    """Entorno limpio para emuladores: sin variables Qt ni paths internos de PyInstaller."""
    env = os.environ.copy()
    # Quitar variables Qt que confunden a emuladores Qt
    for key in ["QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH",
                "QT_QPA_PLATFORM", "QTDIR", "QT_AUTO_SCREEN_SCALE_FACTOR",
                # Quitar vars SDL que Manor Arcade setea para su propio mando —
                # heredarlas rompe XInput/fullscreen en Cemu y otros emuladores SDL
                "SDL_XINPUT_ENABLED", "SDL_JOYSTICK_RAWINPUT"]:
        env.pop(key, None)
    # Quitar del PATH la carpeta _internal de PyInstaller para que los emuladores
    # usen el VCRUNTIME140.dll del sistema en lugar del bundleado
    mei = getattr(sys, "_MEIPASS", None)
    if mei:
        internal = str(Path(sys.executable).parent / "_internal")
        sep = os.pathsep
        paths = env.get("PATH", "").split(sep)
        paths = [p for p in paths if p not in (mei, internal)]
        env["PATH"] = sep.join(paths)
    return env

# Evita ventanas CMD parpadeantes en el exe compilado
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

# Ruta base siempre relativa al exe (funciona en cualquier ubicación)
def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))

BASE_MA  = _base_dir() / "emulators"
BASE_RB  = Path(r"F:\retrobat\emulators")   # fallback opcional

RA_EXE   = BASE_MA / "retroarch" / "retroarch.exe"
RA_CORES = BASE_MA / "retroarch" / "cores"

# Cores de RetroArch por sistema
RA_CORES_MAP = {
    "ps1":      "swanstation_libretro.dll",
    "nes":      "mesen_libretro.dll",
    "snes":     "snes9x_libretro.dll",
    "n64":      "mupen64plus_next_libretro.dll",
    "genesis":  "genesis_plus_gx_libretro.dll",
    "dreamcast":"flycast_libretro.dll",
    "gamecube": "dolphin_libretro.dll",
    "gba":      "mgba_libretro.dll",
    "gb":       "gambatte_libretro.dll",
    # wii usa Dolphin standalone (dolphin_libretro se queda colgado en Mario Kart)
    "nds":      "melonds_libretro.dll",
}

# folder: (carpeta, exe, fullscreen_flag, es_dolphin)
DEFAULTS = {
    "ps2":      ("pcsx2",    "pcsx2-qt.exe",                       "-fullscreen",  False),
    "ps1":      ("ps1",      "duckstation-qt-x64-ReleaseLTCG.exe", "-fullscreen",  False),
    "n64":      ("n64",      "Project64.exe",                      "",             False),
    "snes":     ("snes",     "snes9x-x64.exe",                     "-fullscreen",  False),
    "nes":      ("nes",      "Mesen.exe",                          "--fullscreen", False),
    "gamecube": ("gamecube", "Dolphin.exe",                        "",             True),
    "wii":      ("gamecube", "Dolphin.exe",                        "",             True),
    "psp":      ("ppsspp",   "PPSSPPWindows64.exe",                "--fullscreen", False),
    "gba":      ("gba",      "mGBA.exe",                           "-f",           False),
    "nds":      ("nds",      "melonDS.exe",                        "--fullscreen", False),
    "gb":       ("retroarch","retroarch.exe",                      "-f",           False),
    "genesis":  ("retroarch","retroarch.exe",                      "-f",           False),
    "dreamcast":("dreamcast","flycast.exe",                        "--fullscreen", False),
    "xbox":     ("xemu",          "xemu.exe",          "-full-screen",  False),
    "ps3":      ("rpcs3",        "rpcs3.exe",          "--fullscreen",  False),
    "wiiu":     ("wiiu",         "Cemu.exe",           "-f",            False),
}

SKIP_FLAGS = {
    "ps2":      "--nogui",
    "ps1":      "--nogui",
    "gamecube": "--batch",
}


def _find_exe(folder: str, exe: str) -> str | None:
    """Busca el exe primero en Manor Arcade, luego en RetroBat."""
    for base in [BASE_MA, BASE_RB]:
        p = base / folder / exe
        if p.exists():
            return str(p)
    return None


def _get_monitor_index_for(system_folder: str, rom_path: str) -> int:
    """Devuelve el índice de monitor (0-based) según el ajuste de consola."""
    try:
        from console_settings import load_console_settings
        mon_val = load_console_settings().get(system_folder, {}).get("monitor", "Monitor 1")
        parts = mon_val.split()
        return max(0, int(parts[1]) - 1) if len(parts) >= 2 else 0
    except Exception:
        return 0


def _get_screen_geometry(mon_idx: int):
    """Devuelve (x, y, w, h) del monitor indicado. Debe llamarse desde el hilo principal."""
    # Intento Qt (hilo principal)
    try:
        from PyQt6.QtWidgets import QApplication
        screens = QApplication.screens()
        if mon_idx < len(screens):
            g = screens[mon_idx].geometry()
            return g.x(), g.y(), g.width(), g.height()
    except Exception:
        pass
    # Intento Win32
    if sys.platform == "win32":
        try:
            import ctypes
            rects = []
            RECT = ctypes.c_long * 4
            MonitorEnumProc = ctypes.WINFUNCTYPE(
                ctypes.c_bool, ctypes.c_ulong, ctypes.c_ulong,
                ctypes.POINTER(RECT), ctypes.c_double)
            def _cb(hM, hD, lp, d):
                r = lp.contents
                rects.append((r[0], r[1], r[2]-r[0], r[3]-r[1]))
                return True
            ctypes.windll.user32.EnumDisplayMonitors(None, None, MonitorEnumProc(_cb), 0)
            if mon_idx < len(rects):
                return rects[mon_idx]
        except Exception:
            pass
    return None


def _relocate_window_to_monitor(process, mon_idx: int):
    """Mueve la ventana del emulador al monitor indicado usando Win32.
    Para fullscreen borderless (PCSX2, Dolphin) también redimensiona.
    Las geometrías se capturan en el hilo principal; el bucle corre en daemon."""
    if sys.platform != "win32":
        return

    geo = _get_screen_geometry(mon_idx)
    if not geo:
        return

    gx, gy, gw, gh = geo

    import threading
    import time
    import ctypes

    pid = process.pid

    def _worker():
        user32 = ctypes.windll.user32
        WinEnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_size_t, ctypes.c_size_t)
        found = [0]

        def _enum_cb(hwnd, _lp):
            buf = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(buf))
            if buf.value == pid and user32.IsWindowVisible(hwnd):
                if user32.GetWindowTextLengthW(hwnd) > 0:
                    found[0] = hwnd
                    return False
            return True

        cb = WinEnumProc(_enum_cb)
        SWP_NOZORDER     = 0x0004
        SWP_FRAMECHANGED = 0x0020
        # Esperar hasta 8 s para que aparezca la ventana del emulador
        for attempt in range(80):
            time.sleep(0.1)
            found[0] = 0
            user32.EnumWindows(cb, 0)
            if found[0]:
                hwnd = found[0]
                # Mover Y redimensionar al monitor destino (cubre fullscreen borderless)
                user32.SetWindowPos(hwnd, 0, gx, gy, gw, gh,
                                    SWP_NOZORDER | SWP_FRAMECHANGED)
                print(f"[LAUNCHER] Ventana movida → Monitor {mon_idx+1} "
                      f"({gx},{gy} {gw}×{gh}) intento={attempt+1}")
                break

    threading.Thread(target=_worker, daemon=True).start()


def _activate_xemu_window(process):
    """Da foco a xemu en cuanto aparece su ventana para que SDL inicialice
    el fullscreen correctamente sin pantalla negra."""
    if sys.platform != "win32":
        return
    import threading, time, ctypes
    def _worker():
        user32    = ctypes.windll.user32
        kernel32  = ctypes.windll.kernel32
        WinEnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_size_t, ctypes.c_size_t)
        pid = process.pid
        hwnd_found = [0]

        def _cb(hwnd, _lp):
            buf = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(buf))
            if buf.value == pid and user32.IsWindowVisible(hwnd):
                if user32.GetWindowTextLengthW(hwnd) > 0:
                    hwnd_found[0] = hwnd
                    return False
            return True

        cb = WinEnumProc(_cb)
        # Buscar la ventana lo antes posible (sin esperar)
        for _ in range(150):
            time.sleep(0.05)
            hwnd_found[0] = 0
            user32.EnumWindows(cb, 0)
            if hwnd_found[0]:
                break
        if not hwnd_found[0]:
            return

        hwnd = hwnd_found[0]
        # Permitir que xemu robe el foco (normalmente Windows lo bloquea)
        user32.AllowSetForegroundWindow(pid)
        # Dar foco inmediatamente — SDL necesita foco para inicializar el swap chain
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
        print("[LAUNCHER] xemu: foco concedido")
    threading.Thread(target=_worker, daemon=True).start()


def _launch_retroarch(system: str, rom_path: str, monitor: int = 0):
    """Lanza RetroArch con el core correcto en fullscreen."""
    if not RA_EXE.exists():
        print(f"[LAUNCHER] RetroArch no encontrado en {RA_EXE}")
        return None

    core_name = RA_CORES_MAP.get(system)
    if not core_name:
        print(f"[LAUNCHER] Sin core RetroArch para {system}")
        return None

    core_path = RA_CORES / core_name
    if not core_path.exists():
        print(f"[LAUNCHER] Core no encontrado: {core_path}")
        return None

    rom_abs  = str(Path(rom_path).absolute())
    base     = _base_dir()
    save_dir = base / "saves" / system
    save_dir.mkdir(parents=True, exist_ok=True)
    (save_dir / "savestates").mkdir(parents=True, exist_ok=True)

    def _fwd(p): return str(p).replace("\\", "/")

    override_cfg = RA_EXE.parent / "manor_paths.cfg"
    try:
        override_cfg.write_text(
            f'system_directory = "{_fwd(base / "bios")}"\n'
            f'savefile_directory = "{_fwd(save_dir)}"\n'
            f'savestate_directory = "{_fwd(save_dir / "savestates")}"\n',
            encoding="utf-8"
        )
    except Exception as _e:
        print(f"[LAUNCHER] No se pudo escribir manor_paths.cfg: {_e}")
        override_cfg = None

    command = [str(RA_EXE), "--fullscreen"]
    if override_cfg and override_cfg.exists():
        command += ["--appendconfig", str(override_cfg)]
    command += ["-L", str(core_path), rom_abs]
    print(f"[LAUNCHER] {' '.join(command)}")
    try:
        # RetroArch es Qt — sin CREATE_NO_WINDOW y con entorno limpio
        return subprocess.Popen(command, cwd=str(RA_EXE.parent),
                                creationflags=0, env=_clean_env())
    except Exception as e:
        print(f"[LAUNCHER] Error RetroArch: {e}")
        return None


def _merge_game_overrides(base: dict, rom_path: str) -> dict:
    """Fusiona los ajustes por juego encima de los ajustes de consola."""
    try:
        from favorites_manager import get_game_settings
        overrides = get_game_settings(rom_path)
    except Exception:
        return base

    if not overrides:
        return base

    merged = dict(base)

    # "2x (720p)" → "2",  "3x (1080p)" → "3",  "1x (Nativa)" → "1", etc.
    if "resolution_override" in overrides:
        raw = overrides["resolution_override"]
        merged["resolution"] = raw.split("x")[0].strip()

    # "16:9" / "4:3" / "Auto" — ya están en el formato que espera config_writers
    if "aspect_override" in overrides:
        merged["aspect"] = overrides["aspect_override"]

    for key in ("skip_bios", "bilinear"):
        if key in overrides:
            merged[key] = overrides[key]

    return merged


def _configure_xemu(rom_path: str = ""):
    """Escribe xemu.toml con rutas absolutas de BIOS.
    xemu 0.8.134: dvd_path y -full-screen van como CLI args, no en toml."""
    xemu_dir  = BASE_MA / "xemu"
    bios_dir  = _base_dir() / "bios" / "xbox"
    toml_path = xemu_dir / "xemu.toml"
    hdd_path  = bios_dir / "xbox_hdd.qcow2"
    eeprom    = bios_dir / "eeprom.bin"
    mcpx      = bios_dir / "mcpx_1.0.bin"
    bios_file = next((bios_dir / f for f in ["Complex_4627.bin", "Complex_4627v1.03.bin"]
                      if (bios_dir / f).exists()), None)
    if not mcpx.exists() or not bios_file:
        print("[LAUNCHER] xemu: faltan archivos BIOS en bios/xbox/")
        return
    if not hdd_path.exists():
        print("[LAUNCHER] xemu: xbox_hdd.qcow2 no encontrado — xemu puede no arrancar")
    def _p(path): return str(path).replace("\\", "/")

    # Preservar sección [input] existente (bindings de controles que xemu guarda)
    input_block = ""
    if toml_path.exists():
        try:
            lines = toml_path.read_text(encoding="utf-8").splitlines()
            in_input, collected = False, []
            for line in lines:
                header = line.strip()
                if header.startswith("[input"):
                    in_input = True
                elif header.startswith("[") and not header.startswith("[input"):
                    in_input = False
                if in_input:
                    collected.append(line)
            if collected:
                input_block = "\n" + "\n".join(collected) + "\n"
        except Exception:
            pass

    toml_content = f"""[general]
show_welcome = false
skip_boot_anim = true

[general.updates]
check = false
{input_block}
[display.ui]
show_menubar = false
show_notifications = false
aspect_ratio = '16x9'

[sys]
mem_limit = '128'

[sys.files]
bootrom_path = '{_p(mcpx)}'
flashrom_path = '{_p(bios_file)}'
eeprom_path = '{_p(eeprom)}'
hdd_path = '{_p(hdd_path)}'
"""
    try:
        toml_path.write_text(toml_content, encoding="utf-8")
        print(f"[LAUNCHER] xemu.toml actualizado")
    except Exception as e:
        print(f"[LAUNCHER] No se pudo escribir xemu.toml: {e}")


def _detect_controllers() -> list[tuple[str, str]]:
    """Devuelve lista de (handler, device) para cada control detectado.
    Orden de prioridad: DualSense → DualShock4 → XInput → SDL."""
    if sys.platform != "win32":
        return [("SDL", "SDL Pad #0")]

    import ctypes
    results = []

    # ── PS5 DualSense y PS4 DualShock 4 via HID ──────────────────────────────
    SONY_VID = 0x054C
    PS_DEVICES = {
        0x0CE6: ("DualSense",    "DualSense Pad #{}"),
        0x0DF2: ("DualSense",    "DualSense Pad #{}"),  # DualSense Edge
        0x09CC: ("DualShock 4",  "DS4 Pad #{}"),        # DS4 v2
        0x05C4: ("DualShock 4",  "DS4 Pad #{}"),        # DS4 v1
    }
    try:
        import struct, uuid as _uuid
        setupapi = ctypes.windll.setupapi
        hid      = ctypes.windll.hid
        # restype=c_void_p evita truncar el puntero HDEVINFO a 32 bits en x64
        setupapi.SetupDiGetClassDevsA.restype = ctypes.c_void_p
        setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
        _hid_guid = _uuid.UUID('{4D1E55B2-F16F-11CF-88CB-001111000030}').bytes_le
        GUID_DEVINTERFACE_HID = ctypes.create_string_buffer(_hid_guid, 16)
        hDevInfo = setupapi.SetupDiGetClassDevsA(
            GUID_DEVINTERFACE_HID, None, None, 0x12)
        _INVALID = ctypes.c_void_p(-1).value
        if hDevInfo and hDevInfo != _INVALID:
            _hdi = ctypes.c_void_p(hDevInfo)
            vid_counts: dict[tuple, int] = {}
            idx = 0
            while True:
                SP_DEVICE_INTERFACE_DATA = ctypes.create_string_buffer(32)
                struct.pack_into('<I', SP_DEVICE_INTERFACE_DATA, 0, 32)
                if not setupapi.SetupDiEnumDeviceInterfaces(
                        _hdi, None, GUID_DEVINTERFACE_HID,
                        idx, SP_DEVICE_INTERFACE_DATA):
                    break
                idx += 1
                size = ctypes.c_ulong(0)
                setupapi.SetupDiGetDeviceInterfaceDetailA(
                    _hdi, SP_DEVICE_INTERFACE_DATA, None, 0, ctypes.byref(size), None)
                if size.value < 8:
                    continue
                detail = ctypes.create_string_buffer(size.value)
                struct.pack_into('<I', detail, 0, 8)
                if not setupapi.SetupDiGetDeviceInterfaceDetailA(
                        _hdi, SP_DEVICE_INTERFACE_DATA,
                        detail, size.value, None, None):
                    continue
                path = detail.raw[4:size.value].split(b'\x00')[0].decode('ascii', errors='ignore')
                try:
                    h = ctypes.windll.kernel32.CreateFileA(
                        path.encode(), 0, 3, None, 3, 0, None)
                    if h and h != ctypes.c_void_p(-1).value:
                        attrs = ctypes.create_string_buffer(36)
                        struct.pack_into('<I', attrs, 0, 36)
                        if hid.HidD_GetAttributes(h, attrs):
                            vid = int.from_bytes(attrs.raw[4:6], 'little')
                            pid = int.from_bytes(attrs.raw[6:8], 'little')
                            if vid == SONY_VID and pid in PS_DEVICES:
                                handler, dev_fmt = PS_DEVICES[pid]
                                key = (handler, pid)
                                n = vid_counts.get(key, 0)
                                vid_counts[key] = n + 1
                                results.append((handler, dev_fmt.format(n + 1)))
                        ctypes.windll.kernel32.CloseHandle(h)
                except Exception:
                    pass
            setupapi.SetupDiDestroyDeviceInfoList(_hdi)
    except Exception:
        pass

    # ── XInput (Xbox y genéricos compatibles) ─────────────────────────────────
    try:
        xi = ctypes.windll.xinput1_4
    except Exception:
        try:
            xi = ctypes.windll.xinput9_1_0
        except Exception:
            xi = None
    if xi:
        class _STATE(ctypes.Structure):
            _fields_ = [("dwPacketNumber", ctypes.c_ulong),
                        ("Gamepad", ctypes.c_byte * 12)]
        xi_idx = 0
        for i in range(4):
            s = _STATE()
            if xi.XInputGetState(i, ctypes.byref(s)) == 0:
                results.append(("XInput", f"XInput Pad #{xi_idx}"))
                xi_idx += 1

    if not results:
        results.append(("SDL", "SDL Pad #0"))

    return results


def _rpcs3_player_block(player_n: int, handler: str, device: str) -> str:
    """Genera un bloque YAML de jugador para RPCS3 según el tipo de handler."""
    is_ds5 = handler == "DualSense"
    is_ds4 = handler == "DualShock 4"
    is_ps  = is_ds5 or is_ds4
    is_xi  = handler == "XInput"

    sq = "Square"   if is_ps else ("X" if is_xi else "X")
    cr = "Cross"    if is_ps else ("A" if is_xi else "A")
    ci = "Circle"   if is_ps else ("B" if is_xi else "B")
    tr = "Triangle" if is_ps else ("Y" if is_xi else "Y")
    r1 = "R1" if is_ps else ("RB" if is_xi else "Right Shoulder")
    r2 = "R2" if is_ps else ("RT" if is_xi else "Right Trigger")
    r3 = "R3" if is_ps else ("RS" if is_xi else "Right Thumb")
    l1 = "L1" if is_ps else ("LB" if is_xi else "Left Shoulder")
    l2 = "L2" if is_ps else ("LT" if is_xi else "Left Trigger")
    l3 = "L3" if is_ps else ("LS" if is_xi else "Left Thumb")
    st = "Options" if is_ps else "Start"
    sl = "Share"   if is_ps else "Back"
    # PS button: combos de RetroBat para PS; Guide simple para XInput/SDL
    if is_ds5:
        ps = '"Cross&Share,PS Button"'
    elif is_ds4:
        ps = '"Cross&Select,PS Button"'
    elif is_xi:
        ps = '"Back&A,Guide"'
    else:
        ps = 'Guide'

    dz_ls = 80   if is_ps else (80 if is_xi else 80)
    dz_rs = 80   if is_ps else (80 if is_xi else 80)
    adz   = 0
    lt_th = 0    if is_ps else (30 if is_xi else 0)
    rt_th = 0    if is_ps else (30 if is_xi else 0)

    extra_ps = """    IR Nose: ""
    IR Tail: ""
    IR Left: ""
    IR Right: ""
    Tilt Left: ""
    Tilt Right: ""
""" if is_ps else ""

    return f"""Player {player_n} Input:
  Handler: {handler}
  Device: "{device}"
  Config:
    Left Stick Left: LS X-
    Left Stick Down: LS Y-
    Left Stick Right: LS X+
    Left Stick Up: LS Y+
    Right Stick Left: RS X-
    Right Stick Down: RS Y-
    Right Stick Right: RS X+
    Right Stick Up: RS Y+
    Start: {st}
    Select: {sl}
    PS Button: {ps}
    Square: {sq}
    Cross: {cr}
    Circle: {ci}
    Triangle: {tr}
    Left: Left
    Down: Down
    Right: Right
    Up: Up
    R1: {r1}
    R2: {r2}
    R3: {r3}
    L1: {l1}
    L2: {l2}
    L3: {l3}
{extra_ps}    Motion Sensor X:
      Axis: ""
      Mirrored: false
      Shift: 0
    Motion Sensor Y:
      Axis: ""
      Mirrored: false
      Shift: 0
    Motion Sensor Z:
      Axis: ""
      Mirrored: false
      Shift: 0
    Motion Sensor G:
      Axis: ""
      Mirrored: false
      Shift: 0
    Pressure Intensity Button: ""
    Pressure Intensity Percent: 50
    Pressure Intensity Toggle Mode: false
    Pressure Intensity Deadzone: 0
    Analog Limiter Button: ""
    Analog Limiter Toggle Mode: false
    Left Stick Multiplier: 100
    Right Stick Multiplier: 100
    Left Stick Deadzone: {dz_ls}
    Right Stick Deadzone: {dz_rs}
    Left Stick Anti-Deadzone: {adz}
    Right Stick Anti-Deadzone: {adz}
    Left Trigger Threshold: {lt_th}
    Right Trigger Threshold: {rt_th}
    Left Pad Squircling Factor: 4000
    Right Pad Squircling Factor: 4000
    Color Value R: 0
    Color Value G: 0
    Color Value B: 20
    Rumble Small Motor: true
    Rumble Large Motor: true
    Led battery indicator: false
    Led battery indicator brightness: 10
    Player LED enabled: true
  Buddy Device: "Null"
"""


def _read_ps3_serial(rom_path: str) -> str | None:
    """Lee el TITLE_ID (serial) del PARAM.SFO de un juego PS3.
    Soporta juegos en carpeta (PS3_GAME/PARAM.SFO) e ISO (busca el archivo dentro)."""
    import struct
    candidates = [
        Path(rom_path) / "PS3_GAME" / "PARAM.SFO",
        Path(rom_path) / "PARAM.SFO",
    ]
    sfo_path = next((p for p in candidates if p.exists()), None)
    if sfo_path is None:
        return None
    try:
        data = sfo_path.read_bytes()
        if data[:4] != b"\x00PSF":
            return None
        key_start  = struct.unpack_from("<I", data, 8)[0]
        data_start = struct.unpack_from("<I", data, 12)[0]
        n_entries  = struct.unpack_from("<I", data, 16)[0]
        for i in range(n_entries):
            off = 20 + i * 16
            key_off  = struct.unpack_from("<H", data, off)[0]
            data_len = struct.unpack_from("<I", data, off + 4)[0]
            data_off = struct.unpack_from("<I", data, off + 12)[0]
            key = data[key_start + key_off:].split(b"\x00")[0].decode("utf-8", errors="ignore")
            if key == "TITLE_ID":
                val = data[data_start + data_off: data_start + data_off + data_len]
                return val.rstrip(b"\x00").decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"[LAUNCHER] No se pudo leer PARAM.SFO: {e}")
    return None


def _apply_rpcs3_game_preset(rom_path: str):
    """Si existe un preset para el serial del juego, escribe el custom config YAML de RPCS3."""
    import json, re
    serial = _read_ps3_serial(rom_path)
    if not serial:
        print("[LAUNCHER] RPCS3: serial no detectado, sin preset de juego")
        return

    presets_path = _base_dir() / "data" / "ps3_presets.json"
    if not presets_path.exists():
        return

    try:
        presets = json.loads(presets_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[LAUNCHER] ps3_presets.json error: {e}")
        return

    preset = presets.get(serial)
    if not preset:
        print(f"[LAUNCHER] RPCS3: sin preset para {serial}")
        return

    # Construir YAML mínimo con solo las secciones presentes en el preset
    def _yml_val(v):
        if isinstance(v, bool): return "true" if v else "false"
        return str(v)

    lines = []
    for section, settings in preset.items():
        if section == "_title": continue
        lines.append(f"{section}:")
        for k, v in settings.items():
            lines.append(f"  {k}: {_yml_val(v)}")
    yaml_content = "\n".join(lines) + "\n"

    custom_cfg_dir = BASE_MA / "rpcs3" / "config" / "custom_configs"
    custom_cfg_dir.mkdir(parents=True, exist_ok=True)
    out = custom_cfg_dir / f"{serial}.yml"
    try:
        out.write_text(yaml_content, encoding="utf-8")
        title = preset.get("_title", serial)
        print(f"[LAUNCHER] RPCS3 preset aplicado: {title} ({serial})")
    except Exception as e:
        print(f"[LAUNCHER] No se pudo escribir preset RPCS3: {e}")


def _configure_rpcs3_pads():
    """Detecta controles y escribe ManorArcade.yml antes de lanzar (igual que RetroBat)."""
    cfg_dir  = BASE_MA / "rpcs3" / "config" / "input_configs" / "global"
    out_path = cfg_dir / "ManorArcade.yml"
    cfg_dir.mkdir(parents=True, exist_ok=True)

    controllers = _detect_controllers()
    print(f"[LAUNCHER] RPCS3 controles detectados: {controllers}")

    yml = ""
    for i, (handler, device) in enumerate(controllers[:7], start=1):
        yml += _rpcs3_player_block(i, handler, device)
    for i in range(len(controllers) + 1, 8):
        yml += f"Player {i} Input:\n  Handler: Null\n  Device: \"\"\n  Config: {{}}\n"

    try:
        out_path.write_text(yml, encoding="utf-8")
        # active_input_configurations.yml le dice a RPCS3 qué perfil cargar
        active_path = BASE_MA / "rpcs3" / "config" / "input_configs" / "active_input_configurations.yml"
        active_path.write_text(
            "Active Configurations:\n  global: ManorArcade\n", encoding="utf-8")
        print(f"[LAUNCHER] RPCS3 ManorArcade.yml escrito ({len(controllers)} control(es))")
    except Exception as e:
        print(f"[LAUNCHER] No se pudo escribir config de RPCS3: {e}")




def _fix_dolphin_nand_path():
    """Actualiza NANDRootPath en Dolphin.ini con la ruta real del ejecutable.
    Necesario para que funcione en cualquier instalación de cliente."""
    ini_path = BASE_MA / "gamecube" / "User" / "Config" / "Dolphin.ini"
    nand_path = str(BASE_MA / "gamecube" / "User" / "Wii")
    if not ini_path.exists():
        return
    try:
        import re
        text = ini_path.read_text(encoding="utf-8")
        if f"NANDRootPath = {nand_path}" in text:
            return  # ya está correcto
        text = re.sub(r"(?i)nandrootpath\s*=.*", lambda _: f"NANDRootPath = {nand_path}", text)
        if "NANDRootPath" not in text:
            text = text.replace("[General]", f"[General]\nNANDRootPath = {nand_path}", 1)
        ini_path.write_text(text, encoding="utf-8")
        print(f"[LAUNCHER] Dolphin NANDRootPath → {nand_path}")
    except Exception as e:
        print(f"[LAUNCHER] No se pudo actualizar NANDRootPath: {e}")


def _configure_dolphin_wii_pads():
    """Detecta el control y escribe WiimoteNew.ini — misma config que RetroBat."""
    controllers = _detect_controllers()
    handler, _ = controllers[0] if controllers else ("SDL", "SDL Pad #0")

    if handler in ("DualSense", "DualShock 4"):
        device    = "SDL/0/DualSense Wireless Controller" if handler == "DualSense" else "SDL/0/DualShock 4"
        btn_a     = "`Button S`"   # Cross
        btn_b     = "`Button E`"   # Circle
        btn_1     = "`Button W`"   # Square
        btn_2     = "`Button N`"   # Triangle
        btn_minus = "`Shoulder L`" # L1
        btn_plus  = "`Shoulder R`" # R1
        btn_home  = "Back"
        ir_hold   = "`Thumb L`"
        tilt_mod  = "`Thumb R`"
    else:
        device    = "XInput/0/Gamepad"
        btn_a     = "`A`"
        btn_b     = "`B`"
        btn_1     = "`X`"
        btn_2     = "`Y`"
        btn_minus = "`Left Shoulder`"
        btn_plus  = "`Right Shoulder`"
        btn_home  = "`Guide`"
        ir_hold   = "`Left Thumb`"
        tilt_mod  = "`Right Thumb`"

    ini = f"""[Wiimote1]
Device = {device}
Source = 1
Buttons/2 = {btn_2}
Buttons/A = {btn_a}
Buttons/1 = {btn_1}
Buttons/B = {btn_b}
Buttons/- = {btn_minus}
Buttons/+ = {btn_plus}
Buttons/Home = {btn_home}
D-Pad/Up = `Pad W`
D-Pad/Down = `Pad E`
D-Pad/Left = `Pad S`
D-Pad/Right = `Pad N`
IR/Up = `Left Y+`
IR/Down = `Left Y-`
IR/Left = `Left X-`
IR/Right = `Left X+`
Tilt/Forward = `Right Y+`
Tilt/Backward = `Right Y-`
Tilt/Left = `Right X-`
Tilt/Right = `Right X+`
IR/Relative Input Hold = {ir_hold}
Tilt/Modifier = {tilt_mod}
Classic/Right Stick/Dead Zone = 15.
Classic/Left Stick/Dead Zone = 15.
IR/Dead Zone = 15.
Tilt/Dead Zone = 15.
Swing/Dead Zone = 15.
IMUGyroscope/Dead Zone = 15.
Nunchuk/Tilt/Dead Zone = 15.
Nunchuk/Swing/Dead Zone = 15.
Nunchuk/Stick/Dead Zone = 15.
IR/Relative Input = True

[Wiimote2]
Source = 0

[Wiimote3]
Source = 0

[Wiimote4]
Source = 0

[BalanceBoard]
Source = 0
"""
    out = BASE_MA / "gamecube" / "User" / "Config" / "WiimoteNew.ini"
    try:
        out.write_text(ini, encoding="utf-8")
        print(f"[LAUNCHER] WiimoteNew.ini escrito para {handler}")
    except Exception as e:
        print(f"[LAUNCHER] No se pudo escribir WiimoteNew.ini: {e}")


def launch_game(system_folder: str, rom_path: str, title: str = ""):
    # Cargar ajustes de consola y aplicar al emulador
    _cs = {}   # console settings disponibles en todo el scope
    try:
        from console_settings import load_console_settings
        from config_writers import apply_settings, WRITERS
        _cs = load_console_settings().get(system_folder, {})
        _cs = _merge_game_overrides(_cs, rom_path)
        if system_folder in WRITERS:
            apply_settings(system_folder, _cs)
            import time
            time.sleep(0.3)
    except Exception as e:
        import traceback
        print(f"[LAUNCHER] No se pudo aplicar ajustes de consola: {e}")
        traceback.print_exc()

    # ── Trucos ───────────────────────────────────────────────────────────────
    try:
        import cheat_manager as _cm
        if system_folder in RA_CORES_MAP:
            _cheat_exe = str(RA_EXE)
        elif system_folder in DEFAULTS:
            _cheat_exe = _find_exe(*DEFAULTS[system_folder][:2]) or ""
        else:
            _cheat_exe = ""
        _cm.apply_cheats_for_launch(rom_path, system_folder, title, _cheat_exe)
    except Exception as _ce:
        print(f"[LAUNCHER] Cheats: {_ce}")

    # ── Wii — crear NAND, permisos y config de controles ────────────────────
    if system_folder == "wii":
        _wii_nand = BASE_MA / "gamecube" / "User" / "Wii"
        for _sub in ["title", "ticket", "sys", "tmp"]:
            (_wii_nand / _sub).mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            try:
                subprocess.run(
                    ["icacls", str(_wii_nand), "/grant", "Everyone:(OI)(CI)F", "/T"],
                    creationflags=_NO_WINDOW, capture_output=True
                )
            except Exception:
                pass
        _configure_dolphin_wii_pads()
        _fix_dolphin_nand_path()

    # ── Xbox clásico (xemu) ──────────────────────────────────────────────────
    if system_folder == "xbox":
        _configure_xemu(rom_path)


    # ── PS3 (RPCS3) — detectar controles y escribir config ───────────────────
    if system_folder == "ps3":
        # Garantizar que la estructura de dev_hdd0 exista (trofeos, saves, etc.)
        _hdd0 = BASE_MA.parent / "saves" / "ps3" / "rpcs3" / "dev_hdd0"
        for _sub in [
            "home/00000001/trophy",
            "home/00000001/savedata",
            "home/00000001/exdata",
            "game",
            "tmp",
        ]:
            (_hdd0 / _sub).mkdir(parents=True, exist_ok=True)
        # Eliminar lock file que deja RPCS3 si crasheó sin cerrarse limpiamente
        _buf = BASE_MA / "rpcs3" / "RPCS3.buf"
        if _buf.exists():
            try:
                _buf.unlink()
                print("[LAUNCHER] RPCS3.buf eliminado (instancia previa crasheó)")
            except Exception as _e:
                print(f"[LAUNCHER] No se pudo eliminar RPCS3.buf: {_e}")
        _apply_rpcs3_game_preset(rom_path)
        _configure_rpcs3_pads()

    # ── Sistemas que usan RetroArch ──────────────────────────────────────────
    if system_folder in RA_CORES_MAP:
        mon_idx = _get_monitor_index_for(system_folder, rom_path)
        proc = _launch_retroarch(system_folder, rom_path, mon_idx)
        if proc:
            _relocate_window_to_monitor(proc, mon_idx)
        return proc

    try:
        from settings_screen import load_settings
        emu_cfg = load_settings().get("emulators", {}).get(system_folder, {})
    except Exception:
        emu_cfg = {}

    # Ruta personalizada en ajustes
    custom = emu_cfg.get("path", "")
    if custom and Path(custom).exists():
        exe = custom
        cfg = DEFAULTS.get(system_folder, ("","","",False))
    else:
        cfg = DEFAULTS.get(system_folder)
        if not cfg:
            print(f"[LAUNCHER] Sistema '{system_folder}' no registrado.")
            return None
        folder, exe_name, _, _ = cfg
        exe = _find_exe(folder, exe_name)
        if not exe:
            print(f"[LAUNCHER] No encontrado: {folder}/{exe_name}")
            print(f"           Busqué en: {BASE_MA} y {BASE_RB}")
            return None

    args = []

    # ps3: --no-gui + perfil de controles generado por Manor Arcade
    if system_folder == "ps3":
        args += ["--no-gui", "--input-config", "ManorArcade"]

    # Pantalla completa
    if emu_cfg.get("fullscreen", True) and cfg[2]:
        args.append(cfg[2])

    # Skip intro
    if emu_cfg.get("skip_intro", False):
        flag = SKIP_FLAGS.get(system_folder, "")
        if flag:
            args.append(flag)

    # Args extra
    extra = emu_cfg.get("extra_args", "").strip()
    if extra:
        args += extra.split()

    # ROM con ruta absoluta
    rom_abs = str(Path(rom_path).absolute())
    if cfg[3]:  # Dolphin
        args += ["-b", "-e", rom_abs]
    elif system_folder == "xbox":
        args += ["-dvd_path", rom_abs]
    elif system_folder == "wiiu":
        args += ["-g", rom_abs]  # acepta .rpx, .wux o .wud
    elif system_folder == "ps3":
        args.append(rom_abs)  # xenia/rpcs3: ROM directo como argumento
    else:
        args.append(rom_abs)

    mon_idx = _get_monitor_index_for(system_folder, rom_path)

    # RPCS3 soporta selección de monitor vía CLI
    if system_folder == "ps3" and mon_idx > 0:
        args += ["--game-screen", str(mon_idx)]

    command = [exe] + args
    print(f"[LAUNCHER] {' '.join(command)}")
    _QT_EMUS = {"duckstation", "pcsx2", "ppsspp", "dolphin", "rpcs3"}
    is_qt = any(k in exe.lower() for k in _QT_EMUS)
    if system_folder == "xbox":
        # xemu es SDL2/OpenGL — lanzarlo igual que un doble-clic (flags=0).
        # CREATE_NO_WINDOW altera el contexto de proceso y puede impedir que SDL
        # tome el foreground necesario para inicializar el swap chain en fullscreen.
        flags = 0
    else:
        flags = 0 if is_qt else _NO_WINDOW
    env   = _clean_env()   # siempre limpio — quita vars Qt y SDL propias de Manor Arcade

    # Para emuladores SDL-based: variable de entorno directa
    env["SDL_VIDEO_FULLSCREEN_DISPLAY"] = str(mon_idx)
    # Para emuladores SDL2 modernos (nombre alternativo)
    env["SDL_VIDEO_DISPLAY"]            = str(mon_idx)

    try:
        proc = subprocess.Popen(command, cwd=str(Path(exe).parent),
                                creationflags=flags, env=env)
        if system_folder != "xbox":
            _relocate_window_to_monitor(proc, mon_idx)
        return proc
    except Exception as e:
        print(f"[LAUNCHER] Error: {e}")
        return None