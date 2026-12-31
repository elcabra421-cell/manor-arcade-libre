"""
version.py — Versión de Manor Arcade y de dónde se actualiza.

Antes de publicar: sube VERSION, compila con build.bat y crea en GitHub un
Release con la etiqueta vX.Y que lleve los ZIP de la carpeta release/.
"""

VERSION = "2.0"

# Repositorio público (USUARIO/REPOSITORIO)
REPO = "elcabra421-cell/manor-arcade-libre"

PROJECT_URL  = f"https://github.com/{REPO}"
RELEASES_URL = f"{PROJECT_URL}/releases/latest"

# Vacío ("") desactiva las actualizaciones desde la app.
UPDATE_MANIFEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
