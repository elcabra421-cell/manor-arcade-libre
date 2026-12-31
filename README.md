# Manor Arcade

Todos tus juegos retro en una sola pantalla, para manejar con el control desde
el sillón. Software libre y gratuito para Windows: sin clave, sin registro.

![Pantalla principal](docs/principal.png)

- 16 consolas: PS1, PS2, PS3, PSP, NES, SNES, N64, GameCube, Wii, Wii U,
  Game Boy, GBA, DS, Genesis, Dreamcast y Xbox.
- Se maneja completo con control (PlayStation, Xbox o genérico) o con teclado.
- Apariencia a tu gusto: color, tono, fondo o imagen propia, tamaño de portadas.
- Favoritos, recientes, búsqueda, trucos, estadísticas y perfil.
- Descarga portadas, videos y descripciones de ScreenScraper con tu cuenta.
- Se actualiza desde la propia app.

![Personalizar](docs/personalizar.png)

## Descargar

En la página de [versiones](../../releases/latest):

| Archivo | Para qué |
|---|---|
| `ManorArcade-completo.zip` | Primera instalación. Trae los emuladores listos. |
| `ManorArcade-update.zip` | Solo la app, para actualizar a mano. |

1. Descomprime `ManorArcade` donde quieras, menos en *Archivos de programa*.
2. En una PC nueva instala `VC_redist.x64.exe`, que viene en la carpeta.
3. Copia tus juegos en `roms/`, en la carpeta de cada consola.
4. Abre `ManorArcade.exe`.

Los juegos y las BIOS no vienen incluidos porque tienen derechos de autor.
[Qué consolas necesitan BIOS](docs/BIOS.txt).

## Actualizar

En la app: **Novedades → Verificar ahora → Descargar e instalar**. Tus juegos,
partidas y ajustes se quedan como están.

## Usar o modificar el código

Con Python 3.14 en Windows:

```powershell
pip install -r requirements.txt
python main.py
```

Los emuladores van en `emulators/`; puedes copiar esa carpeta del paquete
completo. Para descargar portadas desde el código fuente necesitas tus propias
claves: copia `scraper_keys.example.py` como `scraper_keys.py`.

`build.bat` compila y deja en `release/` los dos ZIP para publicar.

## Licencia

Copyright (C) 2026 Torres Custom Manor.

[GPL-3.0](LICENSE): puedes usarlo, copiarlo, modificarlo y compartirlo. Si
distribuyes una versión modificada, comparte también su código con la misma
licencia. El nombre y el logotipo de Torres Custom Manor no están incluidos en
ese permiso.

Los emuladores y bibliotecas tienen sus propias licencias: [TERCEROS.md](TERCEROS.md).
