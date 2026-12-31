"""
game_scanner.py
Escanea carpetas de ROMs por sistema.
Estructura esperada: roms/<sistema>/<archivos>
"""
import sys
import os
from pathlib import Path


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


ROMS_FOLDER = Path("roms")

# Para subcarpetas de juego, orden de preferencia del archivo principal
SUBFOLDER_PRIORITY = {
    "dreamcast": [".gdi", ".cue", ".cdi", ".chd"],
    "gamecube":  [".iso", ".rvz", ".gcm", ".chd", ".zip"],
    "wii":       [".iso", ".rvz", ".wbfs", ".chd", ".zip"],
    "ps1":       [".cue", ".iso", ".chd", ".bin"],
    "ps2":       [".iso", ".chd", ".bin"],
    "psp":       [".iso", ".cso", ".chd"],
}

EXTENSIONS = {
    "ps2":      [".iso", ".bin", ".chd"],
    "ps1":      [".bin", ".cue", ".iso", ".img", ".pbp", ".chd"],
    "n64":      [".z64", ".n64", ".v64"],
    "snes":     [".sfc", ".smc"],
    "nes":      [".nes"],
    "gamecube": [".iso", ".gcm", ".rvz", ".wbfs", ".chd"],
    "wii":      [".iso", ".wbfs", ".rvz", ".chd"],
    "psp":      [".iso", ".cso", ".pbp", ".chd"],
    "gba":      [".gba"],
    "gb":       [".gb", ".gbc", ".zip", ".7z"],   # RetroArch — soporta ZIP
    "nds":      [".nds"],
    "genesis":  [".md", ".bin", ".smd", ".zip", ".7z", ".gen"],  # RetroArch — soporta ZIP
    "dreamcast":[".gdi", ".cue", ".cdi", ".chd"],
    "xbox":     [".iso", ".xiso"],
    "ps3":      [".iso", ".pkg"],
    "wiiu":     [".wux", ".wud", ".iso"],
}

# Nombre bonito para mostrar en la UI
DISPLAY_NAMES = {
    "ps2":      "PlayStation 2",
    "ps1":      "PlayStation",
    "n64":      "Nintendo 64",
    "snes":     "Super Nintendo",
    "nes":      "Nintendo",
    "gamecube": "GameCube",
    "wii":      "Wii",
    "psp":      "PSP",
    "gba":      "Game Boy Advance",
    "nds":      "Nintendo DS",
    "genesis":  "Sega Genesis",
    "dreamcast":"Dreamcast",
    "xbox":     "Xbox",
    "ps3":      "PlayStation 3",
    "wiiu":     "Wii U",
}


# ── Caché con invalidación por mtime ─────────────────────────────────────────
# Formato: system_name → (mtime_float, games_list)
# Si la carpeta no cambió (mismo mtime) devuelve el resultado anterior
# al instante sin tocar el disco. Invalida automáticamente cuando se
# añaden/quitan ROMs.
_scan_cache: dict[str, tuple[float, list[dict]]] = {}


def _scan_wiiu(folder: Path) -> list[dict]:
    """Wii U: detecta carpetas extraídas (code/*.rpx) y archivos .wux/.wud sin cifrar."""
    games: list[dict] = []
    seen: set[str] = set()

    def _add(title: str, rom: str):
        key = title.lower()
        if key not in seen:
            seen.add(key)
            games.append({"title": title, "rom": rom})

    for entry in folder.iterdir():
        if entry.is_dir():
            code_dir = entry / "code"
            if code_dir.exists():
                rpx = next((f for f in code_dir.iterdir()
                            if f.suffix.lower() == ".rpx"), None)
                if rpx:
                    _add(entry.name, str(rpx))
        elif entry.is_file() and entry.suffix.lower() in (".wux", ".wud", ".iso"):
            _add(entry.stem, str(entry))

    return sorted(games, key=lambda x: x["title"].lower())


def _scan_ps3(folder: Path) -> list[dict]:
    """PS3: detecta carpetas con PS3_GAME/USRDIR/EBOOT.BIN e ISOs.
    RPCS3 acepta tanto la ruta del EBOOT.BIN como del ISO directamente."""
    games: list[dict] = []
    seen: set[str] = set()

    def _add(title: str, rom: str):
        key = title.lower()
        if key not in seen:
            seen.add(key)
            games.append({"title": title, "rom": rom})

    for entry in folder.iterdir():
        if entry.is_dir():
            eboot = entry / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"
            if eboot.exists():
                _add(entry.name, str(eboot))
        elif entry.is_file() and entry.suffix.lower() in (".iso", ".pkg"):
            _add(entry.stem, str(entry))

    return sorted(games, key=lambda x: x["title"].lower())


def scan_games(system_name: str) -> list[dict]:
    """Escanea la carpeta del sistema y devuelve lista de juegos.
    Busca tanto en la carpeta raíz como en subcarpetas de un nivel
    (útil para juegos de PS2/GameCube/Wii que tienen su propio directorio).
    Resultados cacheados por mtime — segunda llamada es O(1)."""
    folder = ROMS_FOLDER / system_name

    if not folder.exists():
        return []

    # Intentar invalidar por mtime antes de escanear
    try:
        mtime = folder.stat().st_mtime
        cached = _scan_cache.get(system_name)
        if cached is not None and cached[0] == mtime:
            return cached[1]
    except OSError:
        pass

    # Sistemas con estructura de carpetas especial
    if system_name == "ps3":
        result = _scan_ps3(folder)
        try:
            _scan_cache[system_name] = (folder.stat().st_mtime, result)
        except OSError:
            pass
        return result

    if system_name == "wiiu":
        result = _scan_wiiu(folder)
        try:
            _scan_cache[system_name] = (folder.stat().st_mtime, result)
        except OSError:
            pass
        return result

    games: list[dict] = []
    valid_ext = EXTENSIONS.get(system_name, [])
    seen: set[str] = set()

    def _add(file: Path, title: str | None = None):
        t = title or file.stem
        key = t.lower()
        if key not in seen:
            seen.add(key)
            games.append({"title": t, "rom": str(file)})

    def _best_in_folder(subfolder: Path) -> Path | None:
        """Elige el archivo principal dentro de una subcarpeta de juego."""
        priority = SUBFOLDER_PRIORITY.get(system_name, valid_ext)
        for ext in priority:
            for f in subfolder.iterdir():
                if f.is_file() and f.suffix.lower() == ext:
                    return f
        # Fallback: cualquier extensión válida
        for f in subfolder.iterdir():
            if f.is_file() and f.suffix.lower() in valid_ext:
                return f
        return None

    for file in folder.iterdir():
        if file.is_file() and file.suffix.lower() in valid_ext:
            _add(file)
        elif file.is_dir():
            best = _best_in_folder(file)
            if best:
                _add(best, title=file.name)  # título = nombre de la carpeta

    result = sorted(games, key=lambda x: x["title"].lower())
    try:
        _scan_cache[system_name] = (folder.stat().st_mtime, result)
    except OSError:
        pass
    return result


def invalidate_scan_cache(system_name: str | None = None):
    """Fuerza re-escaneo en la próxima llamada. Llamar tras añadir/quitar ROMs."""
    if system_name:
        _scan_cache.pop(system_name, None)
    else:
        _scan_cache.clear()


def get_all_systems() -> list[str]:
    """Retorna los sistemas que tienen al menos una ROM."""
    systems = []
    for system in EXTENSIONS:
        if scan_games(system):
            systems.append(system)
    return systems