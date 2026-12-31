"""
image_loader.py — Portadas en segundo plano.

El hilo entrega la imagen ya escalada, encajada y con esquinas redondeadas; la
interfaz sólo tiene que pintarla.
"""
import queue

from PyQt6.QtCore import QRectF, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath

from theme_background import _crop_to, read_scaled

# Caché: (ruta, ancho, alto, radio, dpr) → QImage lista para pintar.
# La escribe el hilo y la lee la interfaz; las operaciones de dict son atómicas.
_cache: dict[tuple, QImage] = {}
MAX_CACHE = 400


def get_cached(path: str, spec: tuple) -> QImage | None:
    return _cache.get((path, *spec))


def clear_cache():
    _cache.clear()


def _brightness(img: QImage) -> float:
    w, h = img.width(), img.height()
    pts = [img.pixelColor(w * i // 4, h * j // 4) for i in (1, 2, 3) for j in (1, 2, 3)]
    return sum(c.red() + c.green() + c.blue() for c in pts) / (3 * len(pts))


def compose_cover(path: str, w: int, h: int, radius: float, dpr: float = 1.0,
                  always_fit: bool = False) -> QImage | None:
    """Portada a w×h. Si la proporción se parece, la recorta un poco; si no
    (cajas apaisadas o cuadradas), la muestra entera sobre su propio desenfoque."""
    pw, ph = max(1, round(w * dpr)), max(1, round(h * dpr))
    img = read_scaled(path, pw, ph)
    if img.isNull():
        return None

    shape = (img.width() / img.height()) / (pw / ph)
    out = QImage(pw, ph, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing |
                     QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, pw, ph), radius * dpr, radius * dpr)
    p.setClipPath(clip)

    if not always_fit and 0.78 <= shape <= 1.28:
        body = _crop_to(img, pw, ph)
        p.drawImage(0, 0, body)
        glare = _brightness(body)
        if glare > 205:          # portadas casi blancas deslumbran sobre oscuro
            p.fillRect(out.rect(), QColor(0, 0, 0, min(70, int((glare - 205) * 1.4))))
    else:
        tiny = _crop_to(img, 12, 16).scaled(
            48, 64, Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        p.drawImage(QRectF(0, 0, pw, ph), tiny)
        p.fillRect(out.rect(), QColor(0, 0, 0, 105))
        fit = img.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        p.drawImage((pw - fit.width()) // 2, (ph - fit.height()) // 2, fit)
    p.end()
    out.setDevicePixelRatio(dpr)
    return out


class ImageLoader(QThread):
    """Cola de portadas. Lo último pedido se carga primero, así lo que está en
    pantalla nunca espera a lo que ya se pasó de largo."""
    image_ready = pyqtSignal(str, object)   # (clave, QImage | None)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._q: queue.LifoQueue = queue.LifoQueue()
        self._gen = 0

    def enqueue(self, key: str, path: str, spec: tuple, always_fit: bool = False):
        self._q.put((key, path, spec, always_fit, self._gen))

    def cancel_all(self):
        self._gen += 1
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass

    def stop(self):
        self.cancel_all()
        self._q.put(None)
        self.wait(1000)

    def run(self):
        while True:
            item = self._q.get()
            if item is None:
                return
            key, path, spec, always_fit, gen = item
            if gen != self._gen:
                continue
            img = _cache.get((path, *spec))
            if img is None:
                try:
                    img = compose_cover(path, *spec, always_fit=always_fit)
                except Exception as e:
                    print(f"[PORTADA] {path}: {e}")
                if img is not None:
                    _cache[(path, *spec)] = img
                    if len(_cache) > MAX_CACHE:
                        _cache.pop(next(iter(_cache)), None)
            if gen == self._gen:
                self.image_ready.emit(key, img)
