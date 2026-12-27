"""Fichiers audio, illustrations et ordre de lecture. Aucune écriture dans les morceaux."""
from __future__ import annotations

import base64
import os
import random
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import miniaudio as ma
import mutagen
from mutagen.flac import Picture
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader

FORMATS = {".mp3", ".flac", ".wav", ".ogg"}
IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
ASSETS = Path(__file__).resolve().parent / "assets"


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def natural(text):
    return [int(s) if s.isdigit() else s for s in re.split(r"(\d+)", text.casefold())]


def candidates(sources, cancelled=lambda: False):
    seen = set()
    for source in sources:
        p = Path(source).expanduser().absolute()
        if p.is_dir():
            def walk(root):
                for folder, dirs, names in os.walk(root, followlinks=False):
                    if cancelled():
                        return
                    dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=natural)
                    for name in sorted(names, key=natural):
                        if not name.startswith("."):
                            yield Path(folder, name)
            items = walk(p)
        else:
            items = [p]
        for item in items:
            if cancelled():
                return
            if item.suffix.lower() not in FORMATS:
                continue
            key = os.path.normcase(str(item))
            if key not in seen:
                seen.add(key)
                yield str(item)


def clock(seconds):
    m, s = divmod(max(0, int(seconds)), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


@dataclass
class Track:
    path: str
    title: str
    artist: str
    album: str
    duration: float

    @property
    def search(self):
        return normalized(" ".join((self.title, self.artist, self.album, Path(self.path).name)))


def scan_track(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    try:
        audio = mutagen.File(path, easy=True)
    except (mutagen.MutagenError, ValueError):
        audio = None
    tags = getattr(audio, "tags", None) or {}
    seconds = float(getattr(getattr(audio, "info", None), "length", 0))
    if seconds <= 0:
        seconds = ma.get_file_info(path).duration
    if seconds <= 0:
        raise ValueError("Durée nulle")

    def get(*keys):
        for key in keys:
            value = tags.get(key)
            if value:
                if isinstance(value, list):
                    value = value[0]
                return " ".join(str(value).split())[:500]
        return ""

    return Track(path, get("title", "TIT2") or Path(path).stem,
                 get("artist", "TPE1", "albumartist") or "Artiste inconnu",
                 get("album", "TALB"), seconds)


def embedded(path):
    audio = mutagen.File(path)
    tags = getattr(audio, "tags", None)
    pictures = list(getattr(audio, "pictures", []))
    if hasattr(tags, "getall"):
        pictures.extend(tags.getall("APIC"))
    elif tags:
        for encoded in tags.get("metadata_block_picture", []):
            pictures.append(Picture(base64.b64decode(encoded)))
        for encoded in tags.get("coverart", []):
            yield base64.b64decode(encoded)
    for pic in sorted(pictures, key=lambda pic: pic.type != 3):
        yield pic.data


def cover_sources(path):
    try:
        yield from embedded(path)
    except Exception:
        # Une balise endommagée ne doit pas masquer la pochette du dossier.
        pass
    p = Path(path)
    if not p.parent.is_dir():
        return
    files = {f.name.casefold(): f for f in p.parent.iterdir() if f.suffix.lower() in IMAGES}
    for base in (p.stem.casefold(), "cover", "folder", "front", "pochette", "album"):
        for suffix in (".jpg", ".jpeg", ".png", ".webp"):
            other = files.get(base + suffix)
            if other and other.is_file() and other.stat().st_size < 32 * 1024 * 1024:
                yield other.read_bytes()


def cover_image(path, size):
    """Décodage limité, rognage carré centré. Appelé hors du fil graphique."""
    for data in cover_sources(path):
        if not data or len(data) > 32 * 1024 * 1024:
            continue
        buf = QBuffer()
        buf.setData(QByteArray(data))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(buf)
        reader.setAutoTransform(True)
        dims = reader.size()
        if not dims.isValid() or min(dims.width(), dims.height()) < 1:
            continue
        if dims.width() * dims.height() > 72000000:
            continue
        if min(dims.width(), dims.height()) > size:
            dims.scale(QSize(size, size), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            reader.setScaledSize(dims)
        image = reader.read()
        if image.isNull():
            continue
        w, h = image.width(), image.height()
        s = min(w, h)
        return image.copy((w - s) // 2, (h - s) // 2, s, s)
    return QImage()


class Library:
    """L'ordre de navigation est distinct de l'ordre d'importation."""
    def __init__(self):
        self.tracks = {}
        self.favorites = set()
        self.order = []
        self.current = None
        self.shuffle = False
        self.repeat = 0  # 0 = arrêt, 1 = toute la file, 2 = un morceau

    def add(self, tracks):
        for track in tracks:
            if track.path not in self.tracks:
                self.order.append(track.path)
            self.tracks[track.path] = track
            if self.current is None:
                self.current = track.path

    def rearrange(self):
        order = list(self.tracks)
        if self.shuffle and self.current:
            order.remove(self.current)
            random.shuffle(order)
            order.insert(0, self.current)
        self.order = order

    def remove(self, path):
        if self.current == path:
            index = self.order.index(path)
            self.current = self.order[(index + 1) % len(self.order)] if len(self.order) > 1 else None
        del self.tracks[path]
        self.order.remove(path)
        self.favorites.discard(path)

    def upcoming(self):
        if not self.current:
            return []
        idx = self.order.index(self.current)
        return self.order[idx + 1:] + (self.order[:idx] if self.repeat == 1 else [])

    def step(self, direction=1, automatic=False):
        if not self.current:
            return None
        if automatic and self.repeat == 2:
            return self.current
        idx = self.order.index(self.current) + direction
        if automatic and idx >= len(self.order) and not self.repeat:
            return None
        return self.order[idx % len(self.order)]
