"""
updater.py — Verificación y descarga de actualizaciones de Manor Arcade.
Soporta manifiestos JSON propios y GitHub Releases API.

Flujo:
  1. UpdateChecker (QThread) → compara versiones → emite update_available(manifest)
  2. UpdateDownloader (QThread) → descarga con progreso → emite finished(path)
  3. apply_update(zip_path) → lanza un ayudante que instala y reabre la app
"""
import hashlib
import json
import re
import sys
import os
from pathlib import Path

import requests
from PyQt6.QtCore import QThread, pyqtSignal

from version import VERSION, UPDATE_MANIFEST_URL

TIMEOUT          = 15       # segundos para la petición de manifiesto
DOWNLOAD_TIMEOUT = 120      # segundos para la descarga completa
CHECK_INTERVAL   = 86400    # 24 h entre comprobaciones automáticas

def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.dirname(os.path.abspath(__file__)))

_LAST_CHECK_FILE = _base_dir() / "data" / "last_update_check.txt"
_UPDATE_DIR      = _base_dir() / "data" / "update_cache"


# ── Comparación semántica de versiones ────────────────────────────────────────

def _parse(v: str) -> tuple:
    """'1.2.3' → (1, 2, 3)  |  '0.4' → (0, 4, 0)"""
    parts = re.split(r"[.\-]", str(v).strip().lstrip("v").lstrip("."))
    result = []
    for p in parts[:3]:
        try:
            result.append(int(p))
        except ValueError:
            result.append(0)
    while len(result) < 3:
        result.append(0)
    return tuple(result)


def is_newer(remote: str, local: str = VERSION) -> bool:
    return _parse(remote) > _parse(local)


# ── Resolución del manifiesto ─────────────────────────────────────────────────

def _update_asset(assets: list) -> dict:
    """El ZIP de actualización del release; nunca el paquete completo con emuladores."""
    zips = [a for a in assets if a.get("name", "").lower().endswith(".zip")]
    for a in zips:
        if "update" in a["name"].lower():
            return a
    return next((a for a in zips if "completo" not in a["name"].lower()), {})


def _fetch_manifest(url: str) -> dict:
    """Descarga y normaliza el manifiesto desde la URL dada."""
    r = requests.get(url, timeout=TIMEOUT,
                     headers={"User-Agent": f"ManorArcade/{VERSION}"})
    r.raise_for_status()
    data = r.json()

    # GitHub Releases API
    if "tag_name" in data:
        asset = _update_asset(data.get("assets", []))
        return {"version":      data["tag_name"].lstrip("v"),
                "changelog":    data.get("body") or "",
                "download_url": asset.get("browser_download_url", ""),
                "checksum":     asset.get("digest") or ""}

    # Formato propio
    return {
        "version":      str(data.get("version", "")),
        "changelog":    str(data.get("changelog", "")),
        "download_url": str(data.get("download_url", "")),
        "checksum":     str(data.get("checksum", "")),
    }


# ── Hilo de verificación ──────────────────────────────────────────────────────

class UpdateChecker(QThread):
    """Verifica si hay una actualización disponible en background."""

    update_available = pyqtSignal(dict)   # emitido si hay versión más nueva
    up_to_date       = pyqtSignal(str)    # emitido con la versión remota actual
    check_failed     = pyqtSignal(str)    # emitido con mensaje de error

    def __init__(self, url: str = "", parent=None):
        super().__init__(parent)
        self._url = url or UPDATE_MANIFEST_URL

    def run(self):
        if not self._url:
            self.check_failed.emit("URL de actualización no configurada.")
            return
        try:
            manifest = _fetch_manifest(self._url)
            remote   = manifest.get("version", "")
            if not remote:
                self.check_failed.emit("El servidor no devolvió una versión válida.")
                return
            _save_last_check()
            if is_newer(remote):
                self.update_available.emit(manifest)
            else:
                self.up_to_date.emit(remote)
        except requests.exceptions.ConnectionError:
            self.check_failed.emit("Sin conexión a internet.")
        except requests.exceptions.Timeout:
            self.check_failed.emit("Tiempo de espera agotado al verificar actualizaciones.")
        except requests.exceptions.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            self.check_failed.emit({
                404: "Todavía no hay versiones publicadas.",
                403: "GitHub pide esperar un poco. Intenta más tarde.",
                429: "GitHub pide esperar un poco. Intenta más tarde.",
            }.get(code, f"El servidor respondió con un error ({code})."))
        except Exception as e:
            self.check_failed.emit(f"Error: {str(e)[:80]}")


# ── Hilo de descarga ──────────────────────────────────────────────────────────

class UpdateDownloader(QThread):
    """Descarga el ZIP de la actualización con progreso."""

    progress    = pyqtSignal(int)    # 0-100
    speed_label = pyqtSignal(str)    # "1.2 MB/s  (4.5 / 12.0 MB)"
    finished_ok = pyqtSignal(str)    # ruta local del ZIP descargado
    failed      = pyqtSignal(str)    # mensaje de error

    def __init__(self, url: str, checksum: str = "", parent=None):
        super().__init__(parent)
        self._url      = url
        self._checksum = checksum
        self._stop     = False

    def stop(self):
        self._stop = True

    def run(self):
        _UPDATE_DIR.mkdir(parents=True, exist_ok=True)
        dest = _UPDATE_DIR / _filename_from_url(self._url)

        try:
            r = requests.get(self._url, stream=True, timeout=DOWNLOAD_TIMEOUT,
                             headers={"User-Agent": f"ManorArcade/{VERSION}"})
            r.raise_for_status()

            total = int(r.headers.get("content-length", 0))
            done  = 0
            import time
            t0 = time.time()

            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    if self._stop:
                        dest.unlink(missing_ok=True)
                        self.failed.emit("Descarga cancelada.")
                        return
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        self.progress.emit(int(done / total * 100))
                    elapsed = time.time() - t0 or 0.001
                    speed   = done / elapsed
                    self.speed_label.emit(
                        f"{_fmt_size(speed)}/s  "
                        f"({_fmt_size(done)} / {_fmt_size(total)})"
                    )

            self.progress.emit(100)

            # Verificar checksum opcional
            if self._checksum and ":" in self._checksum:
                algo, expected = self._checksum.split(":", 1)
                if not _verify_checksum(dest, algo, expected):
                    dest.unlink(missing_ok=True)
                    self.failed.emit("Error de integridad: el archivo descargado está corrupto.")
                    return

            self.finished_ok.emit(str(dest))

        except requests.exceptions.ConnectionError:
            self.failed.emit("Conexión perdida durante la descarga.")
        except Exception as e:
            self.failed.emit(f"Error de descarga: {str(e)[:80]}")


# ── Aplicar actualización ─────────────────────────────────────────────────────

_HELPER = r"""
param([int]$AppPid, [string]$AppDir, [string]$ZipFile, [string]$ExeName)
$ErrorActionPreference = 'Stop'
$new = Join-Path $AppDir 'data\update_cache\nuevo'
$log = Join-Path $AppDir 'data\update_cache\actualizacion.log'
try {
    # Esperar a que la app se cierre
    $limit = (Get-Date).AddSeconds(60)
    while (Get-Process -Id $AppPid -ErrorAction SilentlyContinue) {
        if ((Get-Date) -gt $limit) { throw 'Manor Arcade no se cerro a tiempo' }
        Start-Sleep -Milliseconds 300
    }
    # Extraer aparte: si el ZIP esta mal, la instalacion actual queda intacta
    if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Recurse -Force }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($ZipFile, $new)
    if (-not (Test-Path -LiteralPath (Join-Path $new $ExeName))) { throw "El ZIP no trae $ExeName" }
    robocopy $new $AppDir /E /R:10 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "No se pudieron copiar los archivos (robocopy $LASTEXITCODE)" }
    Remove-Item -LiteralPath $new -Recurse -Force
    Remove-Item -LiteralPath $ZipFile -Force
    "$(Get-Date -Format s) OK" | Out-File -LiteralPath $log -Encoding utf8
} catch {
    "$(Get-Date -Format s) ERROR $_" | Out-File -LiteralPath $log -Encoding utf8
}
Start-Process -FilePath (Join-Path $AppDir $ExeName) -WorkingDirectory $AppDir
"""


def apply_update(zip_path: str) -> bool:
    """
    Lanza un ayudante que espera a que la app se cierre, instala el ZIP encima y
    la vuelve a abrir. No toca juegos, partidas ni ajustes. Devuelve True si el
    ayudante arrancó (la app debe cerrarse entonces).
    """
    if not getattr(sys, "frozen", False):
        return False            # desde el código fuente se actualiza con git
    import subprocess
    app_dir = Path(sys.executable).parent
    script  = _UPDATE_DIR / "instalar.ps1"
    try:
        _UPDATE_DIR.mkdir(parents=True, exist_ok=True)
        script.write_text(_HELPER, encoding="utf-8-sig")
        subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-File", str(script),
             "-AppPid", str(os.getpid()), "-AppDir", str(app_dir),
             "-ZipFile", str(Path(zip_path).absolute()),
             "-ExeName", Path(sys.executable).name],
            cwd=str(app_dir), creationflags=subprocess.CREATE_NO_WINDOW)
        return True
    except Exception as e:
        print(f"[UPDATER] Error aplicando actualización: {e}")
        return False


# ── Comprobación automática (periodicidad) ────────────────────────────────────

def should_auto_check() -> bool:
    """Devuelve True si han pasado más de CHECK_INTERVAL segundos desde la última comprobación."""
    if not UPDATE_MANIFEST_URL:
        return False
    if not _LAST_CHECK_FILE.exists():
        return True
    try:
        import time
        last = float(_LAST_CHECK_FILE.read_text(encoding="utf-8").strip())
        return (time.time() - last) > CHECK_INTERVAL
    except Exception:
        return True


def _save_last_check():
    import time
    _LAST_CHECK_FILE.parent.mkdir(parents=True, exist_ok=True)
    _LAST_CHECK_FILE.write_text(str(time.time()), encoding="utf-8")


# ── Utilidades ────────────────────────────────────────────────────────────────

def _filename_from_url(url: str) -> str:
    name = url.split("/")[-1].split("?")[0]
    return name if name.endswith(".zip") else "ManorArcade_update.zip"


def _fmt_size(b: float) -> str:
    if b >= 1024 ** 3:
        return f"{b/(1024**3):.1f} GB"
    if b >= 1024 ** 2:
        return f"{b/(1024**2):.1f} MB"
    if b >= 1024:
        return f"{b/1024:.0f} KB"
    return f"{b:.0f} B"


def _verify_checksum(path: Path, algo: str, expected: str) -> bool:
    try:
        h = hashlib.new(algo.lower())
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest().lower() == expected.lower()
    except Exception:
        return False
