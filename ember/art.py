"""Finds, checks, saves and draws game artwork."""

import hashlib
import time

from PySide6.QtCore import QBuffer, QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter, QPainterPath
from PySide6.QtQuick import QQuickImageProvider

from ember import net, storage
from ember.sources import STEAM

KINDS = ("cover", "hero", "wide")  # tall card, page background, wide card
STEAM_NAMES = {
    "cover": ("library_600x900", "library_capsule"),
    "hero": ("library_hero",),
    "wide": ("library_header", "header"),
}
FORMATS = {b"jpeg", b"png", b"webp"}
MAX_SIDE = 8192
MAX_FILE = 25 * net.MB

# Picture code -> file, or the picture itself for previews. Screens can only show these.
_paths, _previews = {}, {}


def _code(path):
    code = hashlib.sha256(f"{path}{path.stat().st_mtime_ns}".encode()).hexdigest()[:20]
    _paths[code] = str(path)
    return code


def show(path):
    """A code for a picture file that's already on this computer."""
    return _code(path)


def _open(source):
    """A picture reader for a file name or for downloaded data."""
    if isinstance(source, str):
        reader = QImageReader(source)
    else:
        buffer = QBuffer()
        buffer.setData(QByteArray(source))
        buffer.open(QBuffer.OpenModeFlag.ReadOnly)
        reader = QImageReader(buffer)
        reader.buffer = buffer  # keep the data alive as long as the reader
    reader.setDecideFormatFromContent(True)
    return reader


def preview(data):
    """Check a small downloaded picture and return a code to show it with."""
    check(data)
    code = f"p{hashlib.sha256(data).hexdigest()[:20]}"
    _previews[code] = data
    return code


def forget_previews():
    _previews.clear()


def remember(url):
    """A shop picture for Home, kept in the cache folder. Returns a code to show it with."""
    path = storage.CACHE / "pictures" / hashlib.sha256(url.encode()).hexdigest()
    if not path.is_file():
        data = net.fetch(url, limit=8 * net.MB)
        check(data)
        storage.write_bytes(path, data)
    return _code(path)


def forget_old_pictures(days=14):
    """Clear shop pictures that haven't been needed lately."""
    for path in (storage.CACHE / "pictures").glob("*"):
        if time.time() - path.stat().st_mtime > days * 86400:
            path.unlink(missing_ok=True)


def find(game):
    """Codes for a game's pictures: your own choice first, then Steam's, then downloaded."""
    steam_files = {}
    if game.store == "steam":
        for path in (STEAM / "appcache/librarycache" / game.id).rglob("*.jpg"):
            steam_files.setdefault(path.stem, path)
    result = {}
    for kind in KINDS:
        choices = [
            storage.ART / "custom" / game.key / kind,
            *(steam_files.get(name) for name in STEAM_NAMES[kind]),
            storage.ART / "downloaded" / game.key / kind,
        ]
        path = next((p for p in choices if p and p.is_file()), None)
        result[kind] = _code(path) if path else ""
    return result


def check(data):
    """Prove that this really is a picture, and not something else or a trap."""
    reader = _open(bytes(data))
    size = reader.size()
    if (
        len(data) > MAX_FILE
        or reader.format().data() not in FORMATS
        or not 0 < size.width() <= MAX_SIDE
        or not 0 < size.height() <= MAX_SIDE
        or reader.read().isNull()
    ):
        raise ValueError("That file isn't a usable JPEG, PNG or WebP picture")


def save(data, game_key, kind, group="custom"):
    if kind not in KINDS:
        raise ValueError("Unknown artwork type")
    check(data)
    storage.write_bytes(storage.ART / group / game_key / kind, data)


def remove_choice(game_key, kind):
    """Forget your chosen picture. Only ever removes Ember's own copy."""
    if kind in KINDS and game_key:
        (storage.ART / "custom" / game_key / kind).unlink(missing_ok=True)


def download_missing(game, links):
    """Download any artwork the game doesn't have yet. Returns True if any was added."""
    have, added = find(game), False
    for kind, urls in links.items():
        for url in [] if have[kind] else urls:
            try:
                save(net.fetch(url, limit=MAX_FILE), game.key, kind, "downloaded")
                added = True
                break
            except (OSError, ValueError, net.Blocked):
                continue  # not every game has every picture
    return added


class ArtProvider(QQuickImageProvider):
    """Draws pictures for the screens at exactly the size needed.

    Addresses look like image://art/card/200x300x12/<code>, where the last
    number is how round the corners are. "blur" gives a soft backdrop, "fit" never crops.
    """

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, address, size, requested):
        try:
            mode, shape, code = address.split("/")
            width, height, radius = (min(MAX_SIDE, max(0, int(n))) for n in shape.split("x"))
            image = self._draw(_previews.get(code) or _paths[code], max(1, width), max(1, height), radius, mode)
        except (KeyError, ValueError):
            image = QImage(1, 1, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image

    @staticmethod
    def _draw(source, width, height, radius, mode):
        reader = _open(source)
        if reader.format().data() not in FORMATS:
            raise ValueError("Not a picture")
        original = reader.size()
        target = QSize(width, height)
        if mode == "fit" and original.isValid():  # the whole picture, however it's shaped
            target = original.scaled(target, Qt.AspectRatioMode.KeepAspectRatio)
            width, height = target.toTuple()
        fill = Qt.AspectRatioMode.KeepAspectRatioByExpanding
        smooth = Qt.TransformationMode.SmoothTransformation
        if original.isValid():
            reader.setScaledSize(original.scaled(target, fill))
        picture = reader.read()
        if mode == "blur":  # shrink to almost nothing, then grow back in soft steps
            # 16-bit colour while resizing, or dark areas show faint stripes.
            picture = picture.convertToFormat(QImage.Format.Format_RGBA64_Premultiplied)
            side = 12
            while side < max(width, height):
                picture = picture.scaled(QSize(side, side), Qt.AspectRatioMode.KeepAspectRatio, smooth)
                side = side * 3 // 2
            picture = picture.scaled(target, fill, smooth)

        result = QImage(target, QImage.Format.Format_ARGB32_Premultiplied)
        result.fill(Qt.GlobalColor.transparent)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if radius:
            outline = QPainterPath()
            outline.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
            painter.setClipPath(outline)
        painter.drawImage((width - picture.width()) // 2, (height - picture.height()) // 2, picture)
        painter.end()
        return result
