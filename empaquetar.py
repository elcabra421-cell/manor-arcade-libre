"""
empaquetar.py — Arma los ZIP públicos de Manor Arcade en la carpeta release/.

  ManorArcade-update.zip     app sola; es el que descarga el actualizador
  ManorArcade-completo.zip   app + emuladores, lista para descomprimir y usar

Se usa después de compilar (build.bat lo llama solo). Al paquete completo nunca
entran BIOS, firmware, claves de consola, juegos, partidas, portadas ni música:
se copia una lista cerrada de emuladores sin sus datos de usuario, y al final
se revisa archivo por archivo. Si aparece algo prohibido, el ZIP no se crea.
"""
import fnmatch
import hashlib
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

BASE    = Path(__file__).resolve().parent
RELEASE = BASE / "release"
APP     = RELEASE / "app" / "ManorArcade"       # salida de PyInstaller
STAGE   = RELEASE / "completo" / "ManorArcade"
LIMIT   = 2 * 1024 ** 3                         # máximo por archivo en GitHub

SYSTEMS = ("dreamcast gamecube gb gba genesis n64 nds nes ps1 ps2 ps3 psp "
           "snes wii wiiu xbox").split()

# Núcleos de RetroArch que usa launcher.py
CORES = ("swanstation mesen snes9x mupen64plus_next genesis_plus_gx flycast "
         "dolphin mgba gambatte melonds").split()

# Emulador → rutas que NO se copian (datos de usuario, cachés, claves, firmware)
EMULATORS = {
    "retroarch": ["cores/*", "database/*", "downloads/*", "logs/*", "manor_paths.cfg",
                  "overlays/*", "playlists/*", "platforms/*", "recordings/*", "records/*",
                  "saves/*", "screenshots/*", "states/*", "system/*", "thumbnails/*",
                  "cheats/*", "custom-overlay.cfg", "config/record/*"],
    "pcsx2":     ["cache/*", "covers/*", "logs/*", "memcards/*", "snaps/*", "sstates/*",
                  "videos/*", "cheats/*", "gamesettings/*", "inis/playtime.dat"],
    "gamecube":  ["User/*"],
    "ppsspp":    ["PPSSPPWindows.exe", "memstick/*"],
    "rpcs3":     ["cache/*", "captures/*", "dev_*", "games/*", "log/*", "ppu_progs/*",
                  "spu_progs/*", "savestates/*", "shaderlog/*", "test/*", "RPCS3.buf",
                  "GuiConfigs/*", "config/*"],
    "wiiu":      ["portable/*"],
    "xemu":      ["shader_cache_list", "shaders/*", "xemu.log", "xemu.toml"],
}
# Excepciones: ajustes de fábrica que sí conviene incluir
KEEP = {
    "gamecube": ["User/Config/Dolphin.ini", "User/Config/GFX.ini", "User/Config/GCPadNew.ini",
                 "User/Config/Hotkeys.ini", "User/Config/WiimoteNew.ini"],
    "ppsspp":   ["memstick/PSP/SYSTEM/ppsspp.ini", "memstick/PSP/SYSTEM/controls.ini"],
    "rpcs3":    ["config/config.yml", "config/vfs.yml"],
    "wiiu":     ["portable/settings.xml", "portable/controllerProfiles/*",
                 "portable/graphicPacks/*"],
}
TEXT = {".ini", ".cfg", ".yml", ".xml", ".toml", ".conf"}

# Nunca pueden aparecer en un paquete público
FORBIDDEN = ["keys.txt", "prod.keys", "title.keys", "otp.bin", "seeprom.bin", "*.nvm", "*.mec",
             "*.erom", "*.rom0", "*.rom1", "*.pup", "mcpx*", "complex_*", "*.qcow2", "scph*",
             "dc_boot*", "dc_flash*", "bios7*", "bios9*", "firmware.bin", "gba_bios*",
             "*.iso", "*.chd", "*.wux", "*.wua", "*.wbfs", "*.rvz", "*.cso", "*.nsp", "*.sav",
             "*.srm", "*.ps2", "*.mcd", "rpcn.yml", "license.dat", "scraper_keys*", "*.bak"]


def _match(rel: str, patterns) -> bool:
    return any(fnmatch.fnmatch(rel.lower(), p.lower()) for p in patterns)


def _clean_text(text: str) -> str:
    """Quita de un archivo de ajustes las rutas de esta PC y los datos de cuenta."""
    text = re.sub(r"<mlc_path>[^<]*</mlc_path>", "<mlc_path></mlc_path>", text)
    out = []
    for line in text.splitlines():
        if re.search(r"(?i)\b[a-z]:[\\/]", line) and "http" not in line.lower():
            continue
        if re.match(r"(?i)\s*(id|wirelessmac)\s*=", line):      # identificadores de esta PC
            continue
        out.append(re.sub(r"(?i)^(\s*\w*(?:cheevos_|achievements|infrastructure|netplay_|webdav_)?"
                          r"(?:username|password|token|nickname)\s*=\s*).*$",
                          lambda m: m.group(1) + ('""' if '"' in line else ""), line))
    return "\n".join(out) + "\n"


def _copy(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in TEXT and src.stat().st_size < 4_000_000:
        try:
            text = src.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            pass
        else:
            clean = _clean_text(text)
            if clean.split() != text.split():
                dst.write_text(clean, encoding="utf-8")
                return
    shutil.copy2(src, dst)


def copy_emulators():
    root = BASE / "emulators"
    for name, skip in EMULATORS.items():
        src = root / name
        if not src.is_dir():
            print(f"  [AVISO] falta emulators/{name}: no irá en el paquete")
            continue
        n = 0
        for f in src.rglob("*"):
            rel = f.relative_to(src).as_posix()
            if not f.is_file() or f.suffix.lower() == ".bak":
                continue
            if _match(rel, skip) and not _match(rel, KEEP.get(name, [])):
                continue
            _copy(f, STAGE / "emulators" / name / rel)
            n += 1
        print(f"  {name}: {n} archivos")
    for core in CORES:
        _copy(root / "retroarch" / "cores" / f"{core}_libretro.dll",
              STAGE / "emulators" / "retroarch" / "cores" / f"{core}_libretro.dll")
    for marker in ("pcsx2/portable.ini", "ppsspp/portable.ini", "rpcs3/portable.txt",
                   "gamecube/portable.txt", "wiiu/portable.txt"):
        p = STAGE / "emulators" / marker
        if p.parent.is_dir() and not p.exists():
            p.touch()


def make_structure():
    for s in SYSTEMS:
        d = STAGE / "roms" / s
        d.mkdir(parents=True, exist_ok=True)
        note = BASE / "roms" / s / "AQUÍ_VAN_TUS_JUEGOS.txt"
        if note.exists():
            shutil.copy2(note, d / note.name)
        else:
            (d / "AQUÍ_VAN_TUS_JUEGOS.txt").write_text("Copia aquí tus juegos.\n", encoding="utf-8")
        (STAGE / "saves" / s).mkdir(parents=True, exist_ok=True)
    for d in ("saves/gamecube/EUR", "saves/wiiu/cemu/mlc01", "saves/ps3/rpcs3/dev_hdd0",
              "bios/ps1", "bios/ps2", "bios/xbox", "bios/nds", "bios/gba", "bios/dc",
              "assets/music", "data"):
        (STAGE / d).mkdir(parents=True, exist_ok=True)
    (STAGE / "assets" / "music" / "PON_AQUI_TU_MUSICA.txt").write_text(
        "Los .mp3, .ogg, .wav, .m4a o .flac de esta carpeta suenan de fondo en el menú.\n",
        encoding="utf-8")
    shutil.copy2(BASE / "docs" / "BIOS.txt", STAGE / "bios" / "LEEME.txt")
    presets = BASE / "data" / "ps3_presets.json"
    if presets.exists():
        shutil.copy2(presets, STAGE / "data" / presets.name)
    redist = BASE / "VC_redist.x64.exe"
    if redist.exists():
        shutil.copy2(redist, STAGE / redist.name)
    else:
        print("  [AVISO] falta VC_redist.x64.exe: descárgalo de aka.ms/vs/17/release/vc_redist.x64.exe")


def copy_docs(dest: Path):
    shutil.copy2(BASE / "LICENSE", dest / "LICENSE.txt")
    shutil.copy2(BASE / "docs" / "LEEME.txt", dest / "LEEME.txt")
    shutil.copy2(BASE / "TERCEROS.md", dest / "TERCEROS.txt")


def audit(folder: Path) -> list[str]:
    """Revisa cada archivo; devuelve la lista de problemas."""
    def sha(p):
        with open(p, "rb") as f:
            return hashlib.file_digest(f, "sha1").digest()

    # Contenido idéntico a algún archivo de bios/, aunque tenga otro nombre
    bios = {(p.stat().st_size, sha(p)) for p in (BASE / "bios").rglob("*")
            if p.is_file() and p.stat().st_size > 1024} if (BASE / "bios").is_dir() else set()
    sizes = {s for s, _ in bios}
    user, keys = Path.home().name.encode(), []
    try:
        import scraper_keys
        keys = [v.encode() for v in (scraper_keys.DEV_ID, scraper_keys.DEV_PASS) if v]
    except ImportError:
        pass
    bad = []
    for p in folder.rglob("*"):
        if not p.is_file():
            continue
        rel, size = p.relative_to(folder).as_posix(), p.stat().st_size
        if _match(p.name, FORBIDDEN):
            bad.append(f"{rel}: tipo de archivo no permitido")
        if size in sizes and (size, sha(p)) in bios:
            bad.append(f"{rel}: es una copia de un archivo de bios/")
        if p.suffix.lower() in {".exe", ".dll", ".pyd"} or size > 40_000_000:
            continue
        data, text = p.read_bytes(), p.suffix.lower() in TEXT | {".json", ".txt", ".md", ".log"}
        if any(k in data for k in keys):
            bad.append(f"{rel}: contiene tus claves de ScreenScraper")
        if text and ((len(user) > 3 and user in data)
                     or re.search(rb"(?i)[a-z]:[\\/]+users[\\/]+(?!\{|public|user)\w", data)):
            bad.append(f"{rel}: contiene datos de esta PC")
    return bad


def make_zip(src: Path, dest: Path, prefix: str = ""):
    tmp = dest.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(src.rglob("*")):
            rel = prefix + p.relative_to(src).as_posix()
            if p.is_file():
                z.write(p, rel)
            elif not any(p.iterdir()):
                z.writestr(rel + "/", b"")          # carpetas vacías
    if tmp.stat().st_size >= LIMIT:
        sys.exit(f"[ERROR] {dest.name} pasa de 2 GB y GitHub no lo acepta.")
    os.replace(tmp, dest)
    print(f"  {dest.name}: {dest.stat().st_size / 1024**2:.0f} MB")


def main():
    if not (APP / "ManorArcade.exe").exists():
        sys.exit("[ERROR] Primero compila con build.bat")
    # Los emuladores necesitan el runtime de Visual C++ del sistema, no estas copias
    for dll in ("VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "MSVCP140.dll"):
        (APP / "_internal" / dll).unlink(missing_ok=True)
    copy_docs(APP)

    print("Copiando la app y los emuladores...")
    if STAGE.parent.exists():
        shutil.rmtree(STAGE.parent)
    shutil.copytree(APP, STAGE)
    copy_emulators()
    make_structure()

    print("Revisando que no vaya nada privado ni protegido...")
    bad = audit(APP) + audit(STAGE)
    if bad:
        print("\n".join("  [NO] " + b for b in bad))
        sys.exit("[ERROR] No se crearon los ZIP: corrige lo de arriba.")

    print("Creando los ZIP...")
    make_zip(APP, RELEASE / "ManorArcade-update.zip")
    make_zip(STAGE, RELEASE / "ManorArcade-completo.zip", "ManorArcade/")
    print("Listo. Sube los dos ZIP de release/ a un Release de GitHub.")


if __name__ == "__main__":
    main()
