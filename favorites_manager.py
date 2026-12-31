"""
favorites_manager.py
Gestiona favoritos e historial de juegos con persistencia en JSON.
Las rutas se guardan relativas al directorio base para portabilidad total.
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))


DATA_FILE = _base_dir() / "data" / "user_data.json"


def _rel(path: str | None) -> str | None:
    """Convierte ruta absoluta a relativa desde base_dir. Rutas externas quedan absolutas."""
    if not path:
        return path
    try:
        return str(Path(path).relative_to(_base_dir()))
    except ValueError:
        return path


def _abs(path: str | None) -> str | None:
    """Convierte ruta relativa a absoluta usando base_dir actual."""
    if not path:
        return path
    p = Path(path)
    if p.is_absolute():
        # Migración: ruta absoluta de instalación anterior — rebasar al base_dir actual
        # Busca el primer segmento que coincida con la estructura interna (roms/, assets/, etc.)
        for anchor in ("roms", "assets", "saves", "bios", "emulators"):
            parts = p.parts
            for i, part in enumerate(parts):
                if part == anchor:
                    relative = Path(*parts[i:])
                    candidate = _base_dir() / relative
                    if candidate.exists():
                        return str(candidate)
        return str(p)  # No se pudo rebasar, devolver tal cual
    return str(_base_dir() / p)


def _normalize_entry(e: dict) -> dict:
    """Convierte rutas de un entry a absolutas (para uso interno)."""
    out = dict(e)
    out["rom"] = _abs(e.get("rom"))
    out["cover"] = _abs(e.get("cover"))
    return out


def _relativize_entry(e: dict) -> dict:
    """Convierte rutas de un entry a relativas (para guardar en JSON)."""
    out = dict(e)
    out["rom"] = _rel(e.get("rom"))
    out["cover"] = _rel(e.get("cover"))
    return out


def _unique(entries: list[dict]) -> list[dict]:
    """Quita juegos repetidos conservando el primero (el más reciente)."""
    seen, out = set(), []
    for e in entries:
        if e["rom"] not in seen:
            seen.add(e["rom"])
            out.append(e)
    return out


def _load() -> dict:
    if DATA_FILE.exists():
        try:
            raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            # Normalizar rutas a absolutas al cargar
            raw["favorites"] = _unique([_normalize_entry(f) for f in raw.get("favorites", [])])
            raw["history"]   = _unique([_normalize_entry(h) for h in raw.get("history", [])])
            # game_settings tiene las rutas como claves
            if "game_settings" in raw:
                raw["game_settings"] = {
                    _abs(k): v for k, v in raw["game_settings"].items()
                }
            return raw
        except (json.JSONDecodeError, OSError):
            pass
    return {"favorites": [], "history": []}


def _save(data: dict):
    # Relativizar rutas antes de persistir
    out = dict(data)
    out["favorites"] = [_relativize_entry(f) for f in data.get("favorites", [])]
    out["history"]   = [_relativize_entry(h) for h in data.get("history", [])]
    if "game_settings" in data:
        out["game_settings"] = {
            _rel(k): v for k, v in data["game_settings"].items()
        }
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")


# ── FAVORITOS ──────────────────────────────────────────────────────────────────

# La interfaz usa rutas relativas ("roms/ps2/…") y el archivo se carga con rutas
# absolutas: todas las funciones públicas pasan por _abs() para compararlas.

_fav_cache: tuple | None = None       # (marca del archivo, conjunto de rutas)


def is_favorite(rom_path: str) -> bool:
    global _fav_cache
    try:
        st = DATA_FILE.stat()
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return False
    if _fav_cache is None or _fav_cache[0] != stamp:
        _fav_cache = (stamp, {f["rom"] for f in _load()["favorites"]})
    return _abs(rom_path) in _fav_cache[1]


def toggle_favorite(title: str, system: str, rom_path: str, cover_path: str | None = None) -> bool:
    """Agrega o quita de favoritos. Retorna True si quedó como favorito."""
    rom_path = _abs(rom_path)
    data = _load()
    existing = next((i for i, f in enumerate(data["favorites"]) if f["rom"] == rom_path), None)

    if existing is not None:
        data["favorites"].pop(existing)
        _save(data)
        return False
    else:
        data["favorites"].append({
            "title": title,
            "system": system,
            "rom": rom_path,
            "cover": cover_path,
            "added": datetime.now().isoformat()
        })
        _save(data)
        return True


def get_favorites() -> list[dict]:
    return _load()["favorites"]


# ── HISTORIAL ─────────────────────────────────────────────────────────────────

MAX_HISTORY = 30


def register_play(title: str, system: str, rom_path: str, cover_path: str | None = None):
    """Registra una partida. Mueve al inicio si ya existía."""
    rom_path = _abs(rom_path)
    data = _load()
    history = data["history"]

    history = [h for h in history if h["rom"] != rom_path]

    history.insert(0, {
        "title": title,
        "system": system,
        "rom": rom_path,
        "cover": cover_path,
        "last_played": datetime.now().isoformat()
    })

    data["history"] = history[:MAX_HISTORY]
    _save(data)


def get_history() -> list[dict]:
    return _load()["history"]


def clear_history():
    data = _load()
    data["history"] = []
    _save(data)


# ── AJUSTES POR JUEGO ─────────────────────────────────────────────────────────

def get_game_settings(rom_path: str) -> dict:
    """Retorna ajustes específicos guardados para este juego (puede ser {})."""
    rom_path = _abs(rom_path)
    data = _load()
    return data.get("game_settings", {}).get(rom_path, {})


def save_game_settings(rom_path: str, settings: dict):
    """Guarda (o sobreescribe) los ajustes de un juego. settings={} los borra."""
    rom_path = _abs(rom_path)
    data = _load()
    if "game_settings" not in data:
        data["game_settings"] = {}
    if settings:
        data["game_settings"][rom_path] = settings
    else:
        data["game_settings"].pop(rom_path, None)
    _save(data)


def has_game_settings(rom_path: str) -> bool:
    return bool(get_game_settings(rom_path))
