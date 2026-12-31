"""
theme_background.py — Fondo de la interfaz.

Se dibuja UNA vez en un QPixmap y se reutiliza: sólo se vuelve a generar al
cambiar el tamaño, el color, el juego (modo portada) o la imagen. En reposo no
consume CPU.
"""
from PyQt6.QtCore import QObject, QPointF, QRunnable, Qt, QThreadPool, pyqtSignal
from PyQt6.QtGui import (
    QColor, QImage, QImageReader, QLinearGradient, QPainter, QPixmap, QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

from theme_manager import THEME


def _crop_to(img: QImage, w: int, h: int, smooth=True) -> QImage:
    mode = (Qt.TransformationMode.SmoothTransformation if smooth
            else Qt.TransformationMode.FastTransformation)
    s = img.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, mode)
    return s.copy((s.width() - w) // 2, (s.height() - h) // 2, w, h)


def read_scaled(path: str, w: int, h: int) -> QImage:
    """Lee una imagen decodificando sólo lo necesario para cubrir w×h."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and size.width() > w * 2 and size.height() > h * 2:
        reader.setScaledSize(size.scaled(w * 2, h * 2,
                             Qt.AspectRatioMode.KeepAspectRatioByExpanding))
    return reader.read()


def blurred(path: str, w: int, h: int, dim: float = 0.0) -> QImage | None:
    """Imagen muy difuminada a w×h. Reduce a miniatura y amplía por pasos: da
    un desenfoque suave en unos milisegundos, sin filtros costosos."""
    img = read_scaled(path, 64, 36)
    if img.isNull():
        return None
    img = _crop_to(img, 32, 18)
    for step in ((64, 36), (160, 90), (480, 270)):
        img = img.scaled(*step, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    out = img.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                     Qt.TransformationMode.SmoothTransformation
                     ).convertToFormat(QImage.Format.Format_RGB32)
    if dim > 0:
        p = QPainter(out)
        p.fillRect(out.rect(), QColor(0, 0, 0, int(255 * min(dim, 1.0))))
        p.end()
    return out


class _Signals(QObject):
    done = pyqtSignal(int, object)


class _Job(QRunnable):
    """Prepara portada o imagen fuera del hilo de la interfaz."""

    def __init__(self, token, path, blur, w, h, tint, dim):
        super().__init__()
        self.signals = _Signals()
        self._a = (token, path, blur, w, h, tint, dim)

    def run(self):
        token, path, blur, w, h, tint, dim = self._a
        out = None
        try:
            if blur:
                out = blurred(path, w, h)
            else:
                img = read_scaled(path, w, h)
                if not img.isNull():
                    out = _crop_to(img, w, h).convertToFormat(QImage.Format.Format_RGB32)
            if out is not None:
                p = QPainter(out)
                c = QColor(tint)
                c.setAlphaF(max(0.0, min(dim / 100, 1.0)))
                p.fillRect(out.rect(), c)
                p.end()
        except Exception as e:
            print(f"[FONDO] {e}")
        try:
            self.signals.done.emit(token, out)
        except RuntimeError:
            pass        # la ventana ya se cerró


class ThemeBackground(QWidget):
    """Fondo opaco a tamaño completo. Con main=True muestra además la portada
    o la imagen elegida; los paneles internos sólo usan el degradado."""

    def __init__(self, parent=None, animate=False, use_image=False,
                 use_stickers=False, main=False):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self._main   = main
        self._cover: str | None = None
        self._base: QPixmap | None = None      # degradado / liso
        self._photo: QPixmap | None = None     # portada / imagen ya preparada
        self._token  = 0
        self._jobs: dict[int, _Job] = {}
        THEME.changed.connect(self._on_prefs)

    # ── Entradas ──────────────────────────────────────────────────────────────

    def set_cover(self, path: str | None):
        if path == self._cover:
            return
        self._cover = path
        if self._main and THEME.pref("background") == "cover":
            self._request_photo()

    def _on_prefs(self, diff):
        if diff & {"accent", "tone", "background", "image", "dim"}:
            self._base = None
            self._request_photo()
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._base = None
        self._request_photo()

    # ── Generación ────────────────────────────────────────────────────────────

    def _photo_source(self) -> tuple[str | None, bool]:
        mode = THEME.pref("background") if self._main else "glow"
        if mode == "cover":
            return self._cover, True
        if mode == "image":
            return THEME.pref("image") or None, False
        return None, False

    def _request_photo(self):
        self._token += 1
        path, blur = self._photo_source()
        if not path or self.width() < 2 or self.height() < 2:
            if self._photo is not None:
                self._photo = None
                self.update()
            return
        from theme_manager import _base_dir
        dpr = self.devicePixelRatioF()
        job = _Job(self._token, str(_base_dir() / path), blur,
                   round(self.width() * dpr), round(self.height() * dpr),
                   THEME["bg_main"], THEME.pref("dim"))
        job.setAutoDelete(False)
        job.signals.done.connect(self._on_photo)
        self._jobs[self._token] = job
        QThreadPool.globalInstance().start(job)

    def _on_photo(self, token: int, img):
        self._jobs.pop(token, None)
        if token != self._token:
            return
        self._photo = None
        if img is not None:
            self._photo = QPixmap.fromImage(img)
            self._photo.setDevicePixelRatio(self.devicePixelRatioF())
        self.update()

    def _render_base(self) -> QPixmap:
        w, h = self.width(), self.height()
        dpr = self.devicePixelRatioF()
        px = QPixmap(max(1, round(w * dpr)), max(1, round(h * dpr)))
        px.setDevicePixelRatio(dpr)
        bg = THEME.qcolor("bg_main")
        px.fill(bg)
        if THEME.pref("background") == "plain":
            return px
        p = QPainter(px)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, THEME.qcolor("bg_panel"))
        g.setColorAt(0.7, bg)
        p.fillRect(0, 0, w, h, g)
        # Dos resplandores del color elegido
        for fx, fy, fr, a in ((0.16, -0.12, 0.62, 44), (0.94, 1.08, 0.55, 30)):
            r = fr * max(w, h)
            rg = QRadialGradient(QPointF(fx * w, fy * h), r)
            for t, k in ((0.0, 1.0), (0.35, 0.52), (0.7, 0.13), (1.0, 0.0)):
                rg.setColorAt(t, THEME.qcolor("accent", int(a * k)))
            p.fillRect(0, 0, w, h, rg)
        p.drawTiledPixmap(0, 0, w, h, _grain())   # evita bandas en los oscuros
        p.end()
        return px

    def paintEvent(self, event):
        px = self._photo
        if px is None:
            if self._base is None:
                self._base = self._render_base()
            px = self._base
        r = event.rect()
        d = px.devicePixelRatio()
        p = QPainter(self)
        p.drawPixmap(r.topLeft(), px,
                     type(r)(int(r.x() * d), int(r.y() * d),
                             int(r.width() * d), int(r.height() * d)))
        p.end()


_grain_px: QPixmap | None = None


def _grain() -> QPixmap:
    global _grain_px
    if _grain_px is None:
        import random
        rnd = random.Random(3)
        n = 128
        data = bytearray()
        for _ in range(n * n):
            v = 255 if rnd.random() < 0.5 else 0
            a = rnd.randint(0, 4)
            pv = v * a // 255
            data += bytes((pv, pv, pv, a))
        img = QImage(bytes(data), n, n, n * 4, QImage.Format.Format_ARGB32_Premultiplied)
        _grain_px = QPixmap.fromImage(img.copy())
    return _grain_px
