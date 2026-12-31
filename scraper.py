"""
scraper.py
Motor de scraping usando ScreenScraper.fr API v2.
Descarga: portada (box-2D), video snap oficial, metadatos completos.
"""

import json
import re
import time
import hashlib
import requests
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal

import sys, os as _os

def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(_os.path.dirname(_os.path.abspath(__file__)))

META_FILE = _base_dir() / "data" / "metadata.json"

# ── Credenciales de desarrollador de ScreenScraper ────────────────────────────
# No van en el código público: se leen de scraper_keys.py (ver
# scraper_keys.example.py) o de variables de entorno.
try:
    from scraper_keys import DEV_ID, DEV_PASS
except ImportError:
    DEV_ID   = _os.environ.get("SCREENSCRAPER_DEVID", "")
    DEV_PASS = _os.environ.get("SCREENSCRAPER_DEVPASSWORD", "")

API_BASE  = "https://www.screenscraper.fr/api2"
SOFT_NAME = "ManorArcade"
TIMEOUT   = 30

SS_SYSTEM_IDS = {
    "ps2":      "58",
    "ps1":      "57",
    "n64":      "14",
    "snes":     "4",
    "nes":      "3",
    "gamecube": "13",
    "wii":      "16",
    "psp":      "61",
    "gba":      "12",
    "gb":       "9",
    "nds":      "15",
    "genesis":  "1",
    "dreamcast":"23",
    "xbox":     "32",
    "ps3":      "59",
    "wiiu":     "38",
}

SYSTEM_NAMES = {
    "ps2": "PlayStation 2", "ps1": "PlayStation",
    "n64": "Nintendo 64",   "snes": "Super Nintendo",
    "gamecube": "GameCube", "psp": "PSP",
    "xbox":    "Xbox",
    "ps3":     "PlayStation 3",
}


# ── Utilidades ──────────────────────────────────────────────────────────────

# El archivo pesa cientos de KB y se consulta en cada juego: se relee sólo
# cuando cambia en disco.
_meta_cache: tuple | None = None      # ((mtime_ns, tamaño), datos)


def _metadata() -> dict:
    global _meta_cache
    try:
        st = META_FILE.stat()
    except OSError:
        return {}
    stamp = (st.st_mtime_ns, st.st_size)
    cached = _meta_cache
    if cached is None or cached[0] != stamp:
        try:
            cached = (stamp, json.loads(META_FILE.read_text(encoding="utf-8")))
        except Exception:
            return {}
        _meta_cache = cached
    return cached[1]


def load_metadata() -> dict:
    return dict(_metadata())


def save_metadata(data: dict):
    META_FILE.parent.mkdir(parents=True, exist_ok=True)
    META_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def get_game_metadata(rom_path: str) -> dict:
    return _metadata().get(rom_path, {})


def _full_md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _clean_name(title: str) -> str:
    clean = re.sub(r'\s*[\(\[].*?[\)\]]', '', title)
    return re.sub(r'\s{2,}', ' ', clean).strip()


# ── Hilo de scraping ───────────────────────────────────────────────────────

class ScraperThread(QThread):
    progress    = pyqtSignal(int, int, str)
    log         = pyqtSignal(str)
    finished_ok = pyqtSignal()

    def __init__(self, ss_user: str, ss_pass: str, systems: list, roms_root: Path):
        super().__init__()
        self.ss_user   = ss_user
        self.ss_pass   = ss_pass
        self.dev_id    = DEV_ID
        self.dev_pass  = DEV_PASS
        self.systems   = systems
        self.roms_root = roms_root
        self._stop     = False

    def stop(self):
        self._stop = True

    def run(self):
        from game_scanner import scan_games

        if not self.dev_id:
            self.log.emit("⚠️  Esta copia no trae claves de ScreenScraper (ver scraper_keys.example.py).")
            self.finished_ok.emit()
            return

        self.log.emit("🔑  Conectando a ScreenScraper...")

        # Recopilar juegos
        all_games = []
        for system in self.systems:
            for game in scan_games(system):
                all_games.append((system, game))

        total = len(all_games)
        if total == 0:
            self.log.emit("⚠️  No se encontraron ROMs en las carpetas seleccionadas.")
            self.finished_ok.emit()
            return

        meta = load_metadata()

        # Filtrar meta a solo los ROMs de los sistemas seleccionados
        selected_set = set(self.systems)
        meta_filtered = {
            k: v for k, v in meta.items()
            if any(f"/{s}/" in k.replace("\\", "/") or f"\\{s}\\" in k
                   for s in selected_set)
        }

        self.log.emit(f"🎮  {total} juegos encontrados. Iniciando scraping...")

        for idx, (system, game) in enumerate(all_games):
            if self._stop:
                self.log.emit("⏹️  Scraping detenido.")
                break

            title    = game["title"]
            rom_path = game["rom"]
            self.progress.emit(idx + 1, total, title)

            existing = meta_filtered.get(rom_path, {})
            cover_ok = existing.get("cover") and Path(existing["cover"]).exists()
            # Verificar que la portada existente no sea demasiado oscura (captura mala)
            if cover_ok:
                cover_ok = not self._is_dark_cover(existing["cover"])
                if not cover_ok:
                    self.log.emit(f"  🔄 {title}  (portada oscura — re-descargando)")
                    try:
                        Path(existing["cover"]).unlink(missing_ok=True)
                    except Exception:
                        pass
            video_ok = existing.get("video") and Path(existing["video"]).exists()
            if cover_ok and video_ok and existing.get("description"):
                self.log.emit(f"  ✅ {title}  (ya scrapeado)")
                time.sleep(0.05)
                continue

            self.log.emit(f"  🔍 {title}")

            jeu = self._fetch(system, title, rom_path)
            if not jeu:
                jeu = self._fetch(system, _clean_name(title), rom_path)

            if not jeu:
                self.log.emit(f"  ❌ No encontrado en ScreenScraper")
                time.sleep(1.5)
                continue

            found_name = self._get_noms(jeu)
            self.log.emit(f"  ✅ {found_name or title}")

            entry = self._extract_meta(jeu)

            # Portada
            if not cover_ok:
                cover = self._download_media(jeu, "box-2D",
                    Path(f"assets/covers/{system}/{title}.jpg"))
                if cover:
                    entry["cover"] = str(cover)
                    self.log.emit(f"    🖼️  Portada OK")
                else:
                    # Fallback: screenshot si no hay caja 2D
                    cover = self._download_media(jeu, "ss",
                        Path(f"assets/covers/{system}/{title}.jpg"))
                    if cover:
                        entry["cover"] = str(cover)
                        self.log.emit(f"    🖼️  Portada OK (screenshot)")
            else:
                entry["cover"] = existing["cover"]

            # Video
            if not video_ok:
                video = self._download_media(jeu, "video",
                    Path(f"assets/videos/{system}/{title}.mp4"))
                if video:
                    entry["video"] = str(video)
                    self.log.emit(f"    🎬  Video OK")
                else:
                    self.log.emit(f"    ⚠️  Sin video en ScreenScraper")
            else:
                entry["video"] = existing["video"]

            meta[rom_path] = entry          # actualiza el dict completo
            save_metadata(meta)              # guarda preservando otras consolas
            time.sleep(1.5)  # Respetar límite SS: ~1 req/seg cuentas gratuitas

        self.log.emit("✅  Scraping completado.")
        self.finished_ok.emit()

    # ── Detectar portada oscura ───────────────────────────────────────────

    def _is_dark_cover(self, path: str) -> bool:
        """Devuelve True si la imagen es demasiado oscura (captura de gameplay negra)."""
        try:
            from PIL import Image
            img = Image.open(path).convert("RGB")
            img = img.resize((20, 20))
            pixels = list(img.getdata())
            avg = sum((r + g + b) / 3 for r, g, b in pixels) / len(pixels)
            return avg < 22
        except Exception:
            return False

    # ── Verificar credenciales ────────────────────────────────────────────

    def _check_credentials(self) -> bool:
        try:
            r = requests.get(
                f"{API_BASE}/ssuserInfos.php",
                params={
                    "devid": self.dev_id, "devpassword": self.dev_pass,
                    "softname": SOFT_NAME, "output": "json",
                    "ssid": self.ss_user, "sspassword": self.ss_pass,
                },
                timeout=TIMEOUT
            )
            if r.status_code == 200:
                data = json.loads(r.content.decode("utf-8"))
                user = data.get("response", {}).get("ssuser", {})
                if user:
                    req_today = user.get("requeststoday", 0)
                    req_max   = user.get("maxrequestsperday", 0)
                    self.log.emit(f"    Requests hoy: {req_today} / {req_max}")
                    return True
            return False
        except Exception as e:
            self.log.emit(f"    ⚠️  Error: {e}")
            return False

    # ── Llamada a la API ─────────────────────────────────────────────────

    def _fetch(self, system: str, title: str, rom_path: str) -> dict | None:
        system_id = SS_SYSTEM_IDS.get(system)
        if not system_id:
            return None

        base = {
            "devid": self.dev_id, "devpassword": self.dev_pass,
            "softname": SOFT_NAME, "output": "json",
            "ssid": self.ss_user, "sspassword": self.ss_pass,
            "systemeid": system_id,
        }

        is_dir = Path(rom_path).is_dir()

        # Intento 1: MD5 completo (solo para archivos)
        if not is_dir:
            try:
                md5 = _full_md5(rom_path)
                jeu = self._api_call({**base,
                    "rommd5": md5, "romnom": Path(rom_path).name})
                if jeu:
                    return jeu
            except Exception:
                pass

        # Extensiones que ScreenScraper indexa para cada sistema de carpetas
        DIR_EXTS = {
            "wiiu": [".wux", ".wud", ".rpx"],
            "ps3":  [".pkg", ".iso"],
        }

        # Intento 2: nombre del archivo/carpeta
        jeu = self._api_call({**base, "romnom": Path(rom_path).name})
        if jeu:
            return jeu

        # Intento 3: título limpio con extensiones del sistema (para carpetas)
        if is_dir:
            for ext in DIR_EXTS.get(system, [""]):
                jeu = self._api_call({**base, "romnom": title + ext})
                if jeu:
                    return jeu
            return None

        # Intento 3 (archivos): título limpio + extensión original
        jeu = self._api_call({**base, "romnom": title + Path(rom_path).suffix})
        return jeu

    def _api_call(self, params: dict) -> dict | None:
        for attempt in range(3):
            try:
                r = requests.get(f"{API_BASE}/jeuInfos.php",
                                 params=params, timeout=TIMEOUT)

                if r.status_code == 200:
                    data = json.loads(r.content.decode("utf-8"))
                    jeu  = data.get("response", {}).get("jeu")
                    if jeu:
                        return jeu
                    warn = data.get("response", {}).get("avertissement", "")
                    if warn and "non trouvé" not in warn.lower():
                        self.log.emit(f"    ℹ️  SS: {warn}")
                    return None
                elif r.status_code == 429:
                    wait = 60 + attempt * 30
                    self.log.emit(f"    ⏳ Límite de API. Esperando {wait}s...")
                    time.sleep(wait)
                    continue
                elif r.status_code == 401:
                    self.log.emit("    ❌ Credenciales de desarrollador inválidas.")
                    self._stop = True
                    return None
                elif r.status_code == 403:
                    self.log.emit("    ❌ HTTP 403 — devid/devpassword inválidos.")
                    self.log.emit("    👉 Registra Manor Arcade en: screenscraper.fr/forumsujets.php?frub=12")
                    self._stop = True
                    return None
                elif r.status_code == 404:
                    return None  # juego no encontrado en SS — sin warning
                else:
                    self.log.emit(f"    ⚠️  HTTP {r.status_code}")
                    return None
            except Exception as e:
                msg = str(e)
                if attempt < 2:
                    self.log.emit(f"    ⚠️  {msg} — reintentando ({attempt+2}/3)...")
                    time.sleep(5 + attempt * 5)
                else:
                    self.log.emit(f"    ⚠️  {msg}")
        return None

    # ── Extracción de metadatos ──────────────────────────────────────────

    def _get_text(self, field, lang="es") -> str:
        """Extrae texto de un campo de SS que puede ser str, dict, o lista."""
        if not field:
            return ""
        if isinstance(field, str):
            return field
        if isinstance(field, list):
            # Buscar el idioma pedido primero
            for item in field:
                if isinstance(item, dict) and item.get("langue") == lang:
                    return item.get("text", "")
            # Fallback: primer texto disponible
            for item in field:
                if isinstance(item, dict) and item.get("text"):
                    return item["text"]
            return ""
        if isinstance(field, dict):
            return field.get("text", "")
        return str(field)

    def _get_noms(self, jeu: dict) -> str:
        """Obtiene el nombre del juego tolerando los distintos formatos de SS."""
        noms = jeu.get("noms", {})
        if isinstance(noms, list):
            # Formato: "noms": [{"region":"wor","text":"..."}, ...]
            return self._get_text(noms)
        if isinstance(noms, dict):
            nom = noms.get("nom", [])
            if isinstance(nom, list):
                return self._get_text(nom)
            if isinstance(nom, dict):
                return nom.get("text", "")
            if isinstance(nom, str):
                return nom
        return ""

    def _extract_meta(self, jeu: dict) -> dict:
        # Géneros
        genres_raw = jeu.get("genres", {})
        if isinstance(genres_raw, dict):
            genres_raw = genres_raw.get("genre", [])
        if isinstance(genres_raw, dict):
            genres_raw = [genres_raw]
        if not isinstance(genres_raw, list):
            genres_raw = []
        genres = []
        for g in genres_raw:
            if isinstance(g, dict):
                g_noms = g.get("noms", {})
                if isinstance(g_noms, dict):
                    genres.append(self._get_text(g_noms.get("nom", [])))
                elif isinstance(g_noms, list):
                    genres.append(self._get_text(g_noms))

        # Synopsis
        syn = jeu.get("synopsis", {})
        if isinstance(syn, dict):
            desc = self._get_text(syn.get("synopsis", []))
        elif isinstance(syn, list):
            desc = self._get_text(syn)
        else:
            desc = ""

        # Desarrollador
        dev = jeu.get("developpeur", {})
        if isinstance(dev, dict):
            developer = self._get_text(dev.get("developpeur", []))
        elif isinstance(dev, list):
            developer = self._get_text(dev)
        elif isinstance(dev, str):
            developer = dev
        else:
            developer = ""

        return {
            "title":       self._get_noms(jeu),
            "description": desc,
            "year":        str(jeu.get("dates", {}).get("date", "") if isinstance(jeu.get("dates"), dict) else "")[:4],
            "genre":       ", ".join(g for g in genres[:2] if g),
            "players":     str(jeu.get("joueurs", {}).get("joueurs", "") if isinstance(jeu.get("joueurs"), dict) else ""),
            "rating":      str(jeu.get("note", {}).get("note", "") if isinstance(jeu.get("note"), dict) else ""),
            "developer":   developer,
        }

    # ── Descarga de media ────────────────────────────────────────────────

    def _download_media(self, jeu: dict, media_type: str, dest: Path) -> Path | None:
        if dest.exists():
            return dest

        # medias puede ser dict{"media":[...]} o lista directa
        raw = jeu.get("medias", [])
        if isinstance(raw, dict):
            medias = raw.get("media", [])
        elif isinstance(raw, list):
            medias = raw
        else:
            medias = []

        if isinstance(medias, dict):
            medias = [medias]

        url = None
        for m in medias:
            if m.get("type") == media_type:
                url = m.get("url")
                break

        if not url:
            return None

        for attempt in range(3):
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                r = requests.get(url, timeout=120, stream=True)
                if r.status_code == 200:
                    with open(dest, "wb") as f:
                        for chunk in r.iter_content(65536):
                            if self._stop:
                                break
                            f.write(chunk)
                    if dest.exists() and dest.stat().st_size > 1000:
                        return dest
                    break
                elif r.status_code == 429:
                    time.sleep(30)
                    continue
            except Exception as e:
                if attempt < 2:
                    time.sleep(5)
                else:
                    self.log.emit(f"    ⚠️  Error descarga: {e}")

        return None


# ── Scraper de un solo juego (para descarga bajo demanda) ─────────────────────

class SingleGameScraper(ScraperThread):
    """Descarga portada y metadata de un único juego en segundo plano."""
    cover_ready = pyqtSignal(str)   # path de la portada descargada
    failed      = pyqtSignal(str)   # mensaje de error

    def __init__(self, system: str, title: str, rom_path: str,
                 ss_user: str, ss_pass: str):
        super().__init__(ss_user=ss_user, ss_pass=ss_pass,
                         systems=[], roms_root=_base_dir() / "roms")
        self.system   = system
        self.title    = title
        self.rom_path = rom_path

    def run(self):
        jeu = self._fetch(self.system, self.title, self.rom_path)
        if not jeu:
            jeu = self._fetch(self.system, _clean_name(self.title), self.rom_path)
        if not jeu:
            self.failed.emit("No encontrado en ScreenScraper")
            return

        dest = _base_dir() / "assets" / "covers" / self.system / f"{self.title}.jpg"
        cover = self._download_media(jeu, "box-2D", dest)
        if not cover:
            cover = self._download_media(jeu, "ss", dest)
        if not cover:
            self.failed.emit("Sin imagen disponible en ScreenScraper")
            return

        meta_all = load_metadata()
        entry = meta_all.get(self.rom_path, {})
        entry["cover"] = str(cover)
        if not entry.get("description"):
            extra = self._extract_meta(jeu)
            for k in ("description", "year", "genre", "players", "rating", "developer"):
                if extra.get(k):
                    entry[k] = extra[k]
        meta_all[self.rom_path] = entry
        save_metadata(meta_all)

        self.cover_ready.emit(str(cover))