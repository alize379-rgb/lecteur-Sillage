"""Rendu vectoriel de l'écran principal de Sillage, à l'échelle de la fenêtre."""
from __future__ import annotations

import math
from functools import lru_cache
from time import monotonic

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QFontMetricsF,
                           QPainter, QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget, QToolTip

from library import clock

INK = "#101013"
WHITE = "#fff8ed"
MUTED = "#c6bbb4"
ORANGE = "#ff7945"
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
CENTER = Qt.AlignmentFlag.AlignCenter
NO_PEN = Qt.PenStyle.NoPen

ICONS = {
    "search": "M19.2 10.7a8.5 8.5 0 1 1-17 0 8.5 8.5 0 1 1 17 0M16.8 16.8 22 22",
    "heart": "M12 21 3.4 12.3C-1 7.6 2.2 2 7 2.8c2.4.3 3.4 1.8 5 3.5 1.6-1.7 2.6-3.2 5-3.5C21.8 2 25 7.6 20.6 12.3Z",
    "shuffle": "M2 6h3c4.5 0 8.5 12 13 12h4m-3-3 3 3-3 3M2 18h3c1.8 0 3-1.6 4.3-3.2M14.4 9.2C15.9 7 16.9 6 18 6h4m-3-3 3 3-3 3",
    "repeat": "M2 12V10a4 4 0 0 1 4-4h14m-3-3 3 3-3 3M22 12v2a4 4 0 0 1-4 4H4m3-3-3 3 3 3",
    "play": "M6 3.6Q6 1.8 7.7 2.8L21 11Q22.5 12 21 13L7.7 21.2Q6 22.2 6 20.4Z",
    "pause": "M5 4Q5 2 7 2H9Q10 2 10 4V20Q10 22 9 22H7Q5 22 5 20ZM14 4Q14 2 16 2H18Q19 2 19 4V20Q19 22 18 22H16Q14 22 14 20Z",
    "prev": "M2 3a1.5 1.5 0 0 1 3 0v7.5L20 2Q22 1 22 3V21Q22 23 20 22L5 13.5V21a1.5 1.5 0 0 1-3 0Z",
    "next": "M22 3a1.5 1.5 0 0 0-3 0v7.5L4 2Q2 1 2 3V21Q2 23 4 22L19 13.5V21a1.5 1.5 0 0 0 3 0Z",
    "speaker": "M2 9H6L12 4V20L6 15H2ZM16 8Q20 12 16 16M19 5Q26 12 19 19",
    "mute": "M2 9H6L12 4V20L6 15H2ZM16 9l6 6M22 9l-6 6",
    "eq": "M2 5h12m4 0h4M2 12h4m4 0h12M2 19h11m4 0h5M18 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0M10 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0M17 19a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
    "arrow": "M9 5l7 7-7 7",
    "add": "M12 3v18M3 12h18",
    "folder": "M2 6a2 2 0 0 1 2-2h6l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2ZM2 10h20",
    "close": "M6 6l12 12M18 6 6 18",
    "music": "M9 17V5l12-2v12M9 17a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0M21 15a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0",
}

@lru_cache(maxsize=100)
def font(size, bold=False, spacing=0):
    f = QFont("DM Sans")
    f.setPixelSize(round(size))
    f.setBold(bold)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def label(p, x, y, w, h, value, size, color=WHITE, bold=False, align=LEFT, spacing=0):
    f = font(size, bold, spacing)
    p.setFont(f)
    p.setPen(QColor(color))
    value = QFontMetricsF(f).elidedText(str(value), Qt.TextElideMode.ElideRight, max(0, w - 1))
    p.drawText(QRectF(x, y, w, h), align, value)


def rounded(p, box, color, radius, border=None):
    p.setPen(QPen(QColor(border), 1.3) if border else NO_PEN)
    p.setBrush(QColor(color))
    p.drawRoundedRect(box, radius, radius)


def line(p, x1, y1, x2, y2, color, width=1.0):
    pen = QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


@lru_cache(maxsize=120)
def vector(name, color, solid):
    if name == "settings":
        path = '<circle cx="12" cy="12" r="3.5"/>'
        for i in range(8):
            path += (f'<path transform="rotate({i*45} 12 12)" '
                     'd="M8.8 4 9.8 3.6 10 1.7Q12 1.1 14 1.7L14.2 3.6 15.2 4 16.6 4.9"/>')
    else:
        path = f'<path d="{ICONS[name]}"/>'
    fill = color if solid else "none"
    stroke = "none" if solid else color
    xml = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{fill}" '
           f'stroke="{stroke}" stroke-linecap="round" stroke-linejoin="round" '
           f'stroke-width="1.45">{path}</svg>')
    return QSvgRenderer(QByteArray(xml.encode()))


def icon(p, name, x, y, size, color=WHITE, fill=False):
    solid = fill or name in ("play", "pause", "prev", "next")
    vector(name, color, solid).render(p, QRectF(x - size / 2, y - size / 2, size, size))


def art(p, image, x, y, size, radius):
    box = QRectF(x, y, size, size)
    p.save()
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.setClipPath(path)
    p.drawPixmap(box, image, QRectF(image.rect()))
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 242, 222, 52), 1.3))
    p.drawRoundedRect(box, radius, radius)


def logo(p, x, y):
    p.save()
    p.translate(x, y)
    p.setBrush(QColor(ORANGE))
    p.setPen(NO_PEN)
    for n in range(3):
        curve = QPainterPath(QPointF(0, 10))
        curve.cubicTo(32, -19, 51, 24, 80, 0)
        curve.cubicTo(54, 35, 29, -5, 0, 10)
        p.drawPath(curve)
        p.translate(0, 10)
    p.restore()
    label(p, x + 91, y - 16, 236, 61, "Sillage", 47, WHITE, True, spacing=-2)


@lru_cache(maxsize=1)
def vinyl():
    """Les sillons concentriques et la réflexion de la pièce restent stables."""
    disc = QPixmap(1300, 1300)
    disc.fill(Qt.GlobalColor.transparent)
    p = QPainter(disc)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(650, 650)
    gradient = QConicalGradient(0, 0, 0)
    for t, color in [(0, "#0b090c"), (.029, "#211c1c"), (.050, "#49403c"),
                     (.062, "#81756e"), (.073, "#413936"), (.12, "#1a1517"),
                     (.19, "#100d0e"), (.5, "#373336"), (.78, "#171616"),
                     (.903, "#3d3230"), (.94, "#1c181b"), (1, "#0b090c")]:
        gradient.setColorAt(t, QColor(color))
    p.setPen(QPen(QColor("#514744"), 2))
    p.setBrush(gradient)
    p.drawEllipse(QPointF(), 645, 645)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(636, 208, -4):
        p.setPen(QPen(QColor(2, 1, 3, 60 + (i * 3) % 70), 1.8 if i % 76 else 4))
        p.drawEllipse(QPointF(), i, i)
        p.setPen(QPen(QColor(255, 230, 205, 8 + i % 38), 0.9))
        p.drawEllipse(QPointF(), i - 2, i - 2)
    p.end()
    return disc


@lru_cache(maxsize=1)
def moving_surface():
    """Nappes de lumière et repères du pressage, calculés une seule fois."""
    layer = QPixmap(1300, 1300)
    layer.fill(Qt.GlobalColor.transparent)
    p = QPainter(layer)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(650, 650)
    reflection = QConicalGradient(0, 0, 0)
    # Les zones satinées sont irrégulières pour laisser lire le sens de rotation.
    for center, spread, opacity, rgb in (
        (23, 18, 82, (252, 227, 206)), (59, 9, 22, (255, 182, 136)),
        (115, 24, 55, (228, 223, 229)), (146, 6, 25, (255, 238, 221)),
        (201, 19, 86, (242, 225, 209)), (239, 12, 19, (249, 183, 134)),
        (294, 28, 47, (255, 207, 176)), (334, 9, 20, (233, 223, 222)),
    ):
        for offset, strength in ((-1, 0), (-.50, .14), (-.13, .58), (0, 1),
                                 (.07, .72), (.23, .48), (.56, .13), (1, 0)):
            reflection.setColorAt((center + offset * spread) / 360,
                                  QColor(*rgb, int(opacity * strength)))
    p.setPen(NO_PEN)
    p.setBrush(reflection)
    p.drawEllipse(QPointF(), 641, 641)
    p.setBrush(Qt.BrushStyle.NoBrush)
    # Des arcs à des rayons différents passent sous la pochette. Aucune
    # texture aléatoire n'est recréée d'une image à l'autre.
    for i in range(94):
        radius = 414 + (i * 43) % 216
        start = (i * 137.508) % 360
        p.setPen(QPen(QColor(246, 230, 209, 23 + i % 23), 1.8 + (i % 3)*.51))
        p.drawArc(QRectF(-radius, -radius, 2*radius, 2*radius),
                  round(start*16), (4 + i % 15)*16)
    for start, length, radius, width, tint in (
        (9, 13, 635, 4, "#deff8b50"), (24, 2, 635, 4, "#e8ffaf7a"),
        (100, 8, 632, 3, "#8bded4ce"), (159, 6, 630, 3, "#67ffa673"),
        (186, 16, 637, 3, "#91ede5db"), (263, 9, 634, 4, "#aaff8b50"),
        (275, 2, 634, 4, "#adffba90"), (326, 7, 626, 3, "#77eee6d4"),
    ):
        p.setPen(QPen(QColor(tint), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(-radius, -radius, 2*radius, 2*radius), start*16, length*16)
    p.end()
    return layer


class Turntable:
    """Mouvement indépendant du nombre d'images affichées et de la position audio."""
    SPEED = 360 / 1.8  # 33 1/3 tours par minute
    START = .46
    BRAKE = .32

    def __init__(self):
        self.running = False
        self.since = 0.
        self.start_angle = 0.
        self.start_speed = 0.

    def sample(self, now):
        elapsed = max(0., now - self.since)
        target = self.SPEED if self.running else 0.
        delta = target - self.start_speed
        ramp = (self.START if self.running else self.BRAKE) * abs(delta) / self.SPEED
        # Intégration exacte de l'accélération constante, puis vitesse de croisière.
        t = min(ramp, elapsed)
        speed = target if elapsed >= ramp else self.start_speed + delta * t / ramp
        angle = self.start_angle + t * (self.start_speed + speed) / 2 + (elapsed - t) * target
        return angle % 360, speed

    def set_running(self, on, now):
        if self.running != on:
            self.start_angle, self.start_speed = self.sample(now)
            self.running = on
            self.since = now


class Stage(QWidget):
    """Repère indépendant du DPI. Les zones de clic suivent le dessin."""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(780, 524)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.areas = {}
        self.over = self.pressed = None
        self.drag_value = None
        self.page = "home"
        self.banner = ""
        self.dropping = False
        self.deck = Turntable()
        self.spin_timer = QTimer(self)
        self.spin_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.spin_timer.setInterval(16)
        self.spin_timer.timeout.connect(self.spin_frame)

    def sync_record(self):
        now = monotonic()
        self.deck.set_running(self.engine.playing, now)
        visible = self.page == "home" and self.isVisible() and not self.isMinimized()
        moving = self.deck.running or self.deck.sample(now)[1] > 0
        if moving and visible:
            if not self.spin_timer.isActive():
                self.spin_timer.start()
        elif self.spin_timer.isActive():
            self.spin_timer.stop()

    @staticmethod
    def sleeve_geometry(w, h):
        c = min(597 + 0.55 * (h - 1024), w * .405)
        return (w * .50 - c * 1.20) / 2 + 23, (h - 175 - c) / 2, c

    def record_bounds(self):
        s, left, w, h = self.metrics()
        x, y, c = self.sleeve_geometry(w, h)
        # Inclure le bord de la pochette pour conserver son anticrénelage.
        return QRectF(left + (x+c-3)*s, (y+c*.085)*s,
                      (c*.21+6)*s, c*.84*s).toAlignedRect()

    def spin_frame(self):
        self.sync_record()
        if self.page == "home":
            self.update(self.record_bounds())

    def metrics(self):
        scale = min(self.width() / 1536, self.height() / 1024)
        width = min(1920, self.width() / scale)
        left = (self.width() - width * scale) / 2
        return scale, left, width, self.height() / scale

    def point(self, event):
        s, left, _, _ = self.metrics()
        return QPointF((event.position().x() - left) / s, event.position().y() / s)

    def locate(self, point):
        return next((k for k in reversed(self.areas) if self.areas[k][0].contains(point)), None)

    def fraction(self, key, point):
        rect = self.areas[key][0]
        return min(1.0, max(0.0, (point.x() - rect.left()) / rect.width()))

    def mouseMoveEvent(self, event):
        pos = self.point(event)
        target = self.locate(pos)
        if self.pressed in ("seek", "volume") and self.pressed in self.areas:
            self.drag_value = self.fraction(self.pressed, pos)
            if self.pressed == "volume":
                self.set_volume(self.drag_value)
            self.update()
        if target != self.over:
            self.over = target
            self.setCursor(Qt.CursorShape.PointingHandCursor if target else Qt.CursorShape.ArrowCursor)
            self.setToolTip(self.areas[target][1] if target else "")
            QToolTip.hideText()
            self.update()
        if target == "seek":
            total = self.track.duration if self.track else 0
            self.setToolTip(clock(self.fraction(target, pos) * total))

    def leaveEvent(self, event):
        self.over = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self.pressed = self.locate(self.point(event))
            self.mouseMoveEvent(event)
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        prev, self.pressed = self.pressed, None
        pos = self.point(event)
        if prev in self.areas:
            if prev in ("seek", "volume"):
                value = self.fraction(prev, pos)
                if prev == "seek" and self.track:
                    self.seek(value * self.track.duration)
                elif prev == "volume":
                    self.set_volume(value)
            elif prev == self.locate(pos):
                self.action(prev)
        self.drag_value = None
        self.update()

    def area(self, key, rect, tooltip):
        self.areas[key] = (rect, tooltip)
        return self.over == key

    def button(self, p, key, name, x, y, size, hint, active=False, disabled=False, pad=17):
        hit = QRectF(x - size / 2 - pad, y - size / 2 - pad, size + 2 * pad, size + 2 * pad)
        hover = not disabled and self.area(key, hit, hint)
        color = "#655e5b" if disabled else ORANGE if hover or active else WHITE
        icon(p, name, x, y, size * (1.07 if hover else 1), color, name == "heart" and active)

    def paintEvent(self, event):
        record_only = (self.page == "home" and not self.dropping and not self.banner
                       and self.record_bounds().contains(event.rect()))
        s, left, w, h = self.metrics()
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing |
                         QPainter.RenderHint.TextAntialiasing |
                         QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#0d0d10"))
        p.translate(left, 0)
        p.scale(s, s)
        glow = QRadialGradient(195, h * 0.43, 956)
        colors = ["#70331c", "#492419", "#241816", "#121012", "#0d0d10"]
        for pos, color in zip([0.0, .34, .6, .84, 1.0], colors):
            glow.setColorAt(pos, QColor(color))
        p.setOpacity(1 if self.page == "home" else .45)
        p.fillRect(QRectF(-left / s, 0, w + 2 * left / s, h), glow)
        p.setOpacity(1)
        if record_only:
            self.draw_sleeve(p, w, h)
            p.end()
            return
        self.areas.clear()
        self.header(p, w)
        if self.page == "home":
            self.home(p, w, h)
        else:
            self.mini(p, w, h)
        if self.banner:
            width = min(w - 76, QFontMetricsF(font(23, True)).horizontalAdvance(self.banner) + 72)
            top = 86 if self.page == "home" else h - 172
            box = QRectF((w - width) / 2, top, width, 54)
            rounded(p, box, "#362827", 26, "#805138")
            label(p, box.x() + 14, top, width - 28, 54, self.banner, 23, WHITE, True, CENTER)
        if self.dropping:
            p.fillRect(QRectF(0, 80, w, h - 80), QColor(15, 13, 12, 222))
            label(p, 0, h/2 - 60, w, 120, "Dépose ta musique ici", 56, ORANGE, True, CENTER)
        p.end()

    def header(self, p, w):
        logo(p, 50, 23)
        self.area("logo", QRectF(36, 3, 269, 74), "Revenir au lecteur")
        for key, name, x, tw in (("home", "Lecteur", -170, 105),
                                  ("library", "Bibliothèque", 34, 178),
                                  ("favorites", "Favoris", 234, 103)):
            mid = w / 2 + x
            active = self.page == key
            hover = self.area(key, QRectF(mid - tw / 2 - 21, 0, tw + 42, 79), name)
            label(p, mid - tw / 2 - 18, 8, tw + 36, 58, name, 29,
                  WHITE if active or hover else MUTED, active, CENTER, -0.5)
            if active:
                line(p, mid - tw / 2, 67, mid + tw / 2, 67, ORANGE, 4.5)
        self.button(p, "search", "search", w - 149, 39, 36, "Rechercher  ·  Ctrl+F")
        self.button(p, "settings", "settings", w - 67, 39, 37, "Options et importation")
        line(p, 26, 81, w - 26, 81, "#46dbbead", 1.4)

    def draw_sleeve(self, p, w, h):
        track = self.track
        x, y, c = self.sleeve_geometry(w, h)
        side = c * .99
        p.save()
        # Seule la partie du disque qui dépasse est visible.
        p.setClipRect(QRectF(x+c-3, y, c*.21+6, c), Qt.ClipOperation.IntersectClip)
        p.translate(x + c*.21 + side/2, y + c*.009 + side/2)
        dest = QRectF(-side/2, -side/2, side, side)
        source = QRectF(0, 0, 1300, 1300)
        p.drawPixmap(dest, vinyl(), source)
        p.rotate(self.deck.sample(monotonic())[0])
        p.drawPixmap(dest, moving_surface(), source)
        p.restore()
        for i in range(36, 0, -3):
            rounded(p, QRectF(x - i/2, y + 16 - i/2, c + i, c + i),
                    QColor(0, 0, 0, 9), 18 + i/2)
        art(p, self.cover(track.path if track else None, True), x, y, c, 18)
        if not track:
            self.area("cover_open", QRectF(x, y, c, c), "Choisir des fichiers")

    def home(self, p, w, h):
        track = self.track
        footer = h - 256
        mid = (footer + 81) / 2
        self.draw_sleeve(p, w, h)
        x = w * .528
        r = w - 51
        span = r - x
        playing = self.engine.playing
        for i in range(4):
            high = 8 + i * 5 + (4 * math.sin(self.engine.position * 9 + i * 2) if playing else 0)
            line(p, x+5+i*10, mid-267, x+5+i*10, mid-267-high, ORANGE, 5.4)
        status = "EN LECTURE" if playing else "EN PAUSE" if track else "BIENVENUE"
        label(p, x + 59, mid - 300, span - 61, 50, status, 22, ORANGE, True, spacing=5)
        title = track.title if track else "Ta musique"
        available = span - 84 if track else span
        size = 78
        while size > 42 and QFontMetricsF(font(size, True, -2)).horizontalAdvance(title) > available - 3:
            size -= 2
        label(p, x - 3, mid - 257, available, 107, title, size, WHITE, True, spacing=-2)
        label(p, x, mid - 171, span, 55,
              track.artist if track else "Glisse tes MP3 ou un dossier ici",
              36 if track else 32, MUTED, spacing=-.6)
        if track:
            fav = track.path in self.lib.favorites
            self.button(p, "favorite", "heart", r-25, mid-202, 44,
                        "Retirer des favoris" if fav else "Ajouter aux favoris", fav)
        progress = 0.0
        if track:
            progress = min(1, self.engine.position / max(track.duration, .001))
            if self.pressed == "seek" and self.drag_value is not None:
                progress = self.drag_value
        self.wave(p, x + 6, mid - 42, span - 8, progress, track)
        label(p, x+6, mid - 7, 180, 39, clock(progress * track.duration if track else 0), 24, WHITE)
        label(p, r-181, mid - 7, 181, 39, clock(round(track.duration) if track else 0), 24, WHITE, align=RIGHT)
        self.transport(p, x + span / 2, mid + 112, min(1.15, span/675))
        self.volume_bar(p, x + 6, mid + 227, span - 6)
        self.footer(p, w, footer)

    def wave(self, p, x, y, width, progress, track):
        if track:
            self.area("seek", QRectF(x, y-46, width, 92), "Avancer ou reculer")
        vals = self.wave_heights
        for i, v in enumerate(vals):
            frac = (i + .5) / len(vals)
            length = max(3, 38 * v)
            color = ORANGE if frac <= progress else "#5d5757" if track else "#524543"
            line(p, x+frac*width, y-length, x+frac*width, y+length, color, 5.3)
        if track:
            line(p, x+progress*width, y-35, x+progress*width, y+35, WHITE, 3.4)

    def transport(self, p, x, y, d=1.0, small=False):
        on = self.engine.playing
        if not small:
            self.button(p, "shuffle", "shuffle", x - 262*d, y, 44, "Lecture aléatoire",
                        self.lib.shuffle, not self.track)
            rep = self.lib.repeat
            self.button(p, "repeat", "repeat", x + 262*d, y, 44,
                        ["Répéter la file", "Répéter ce titre", "Désactiver la répétition"][rep],
                        rep != 0, not self.track)
            if rep == 2:
                label(p, x+262*d-11, y-11, 22, 22, "1", 15, ORANGE, True, CENTER)
        size = 34 if small else 47
        self.button(p, "prev", "prev", x-133*d, y, size, "Titre précédent", disabled=not self.track)
        self.button(p, "next", "next", x+133*d, y, size, "Titre suivant", disabled=not self.track)
        radius = 34 if small else 54
        hover = self.area("play", QRectF(x-radius, y-radius, radius*2, radius*2),
                          "Choisir des fichiers" if not self.track else "Pause" if on else "Lecture")
        if self.pressed == "play":
            radius *= .94
        p.setPen(NO_PEN)
        p.setBrush(QColor("#ff9562" if hover else ORANGE))
        p.drawEllipse(QPointF(x, y), radius, radius)
        icon(p, "pause" if on else "play", x+(0 if on else 2), y, radius*.92, INK)

    def volume_bar(self, p, x, y, width):
        value = 0.0 if self.engine.muted else self.engine.volume
        self.button(p, "mute", "mute" if not value else "speaker", x+18, y, 39,
                    "Rétablir le son" if self.engine.muted else "Couper le son")
        self.button(p, "eq", "eq", x+width-21, y, 41, "Égaliseur", any(self.engine.eq.gains))
        x += 65
        length = width - 151
        hover = self.area("volume", QRectF(x, y-30, length, 60), f"Volume {round(value*100)} %")
        line(p, x, y, x+length, y, "#615959", 5.6)
        line(p, x, y, x+length*value, y, WHITE, 5.6)
        p.setPen(NO_PEN)
        p.setBrush(QColor(ORANGE if hover else WHITE))
        p.drawEllipse(QPointF(x+length*value, y), 11, 11)

    def footer(self, p, w, y):
        line(p, 28, y, w-28, y, "#47c2a395", 1.4)
        label(p, 51, y+11, 600, 55, "À suivre" if self.track else "Pour commencer", 35, WHITE, True, spacing=-1)
        if self.track:
            hover = self.area("queue", QRectF(w-212, y+4, 179, 69), "Afficher la file d’attente")
            color = ORANGE if hover else WHITE
            label(p, w-235, y+12, 154, 52, "Voir tout", 26, color, align=RIGHT)
            icon(p, "arrow", w-56, y+39, 26, color)
        if not self.track or not self.next_paths:
            if self.track:
                label(p, 51, y+92, w-829, 84, "Fin de la file d’attente", 31, MUTED)
            start = 51 if not self.track else w-782
            for key, name, glyph, size, primary in [
                    ("open", "Choisir des fichiers", "add", 354, True),
                    ("folder", "Ouvrir un dossier", "folder", 331, False)]:
                box = QRectF(start, y + 101, size, 83)
                hover = self.area(key, box, name)
                bg = (ORANGE if not hover else "#ff945f") if primary else ("#45312b" if hover else "#352724")
                rounded(p, box, bg, 20, None if primary else "#725347")
                icon(p, glyph, start+46, y+142, 33, INK if primary else WHITE)
                label(p, start+80, y+101, size-90, 83, name, 26, INK if primary else WHITE, True)
                start += size + 25
            if not self.track:
                label(p, w-595, y+110, 544, 64, "MP3   ·   FLAC   ·   WAV   ·   OGG", 23, MUTED, align=RIGHT)
            return
        step = (w-54)/3
        for i, path in enumerate(self.next_paths[:3]):
            t = self.lib.tracks[path]
            x = 51+i*step
            hover = self.area("up"+str(i), QRectF(x-13, y+74, step-20, 152), f"{t.title}  ·  {t.artist}")
            if hover:
                rounded(p, QRectF(x-13, y+74, step-20, 152), "#20ffffff", 17)
            art(p, self.cover(path), x, y+85, 130, 12)
            label(p, x+152, y+97, step-286, 53, t.title, 30, WHITE, True, spacing=-.7)
            label(p, x+152, y+144, step-209, 44, t.artist, 26, MUTED)
            label(p, x+step-134, y+103, 87, 47, clock(round(t.duration)), 23, MUTED, align=RIGHT)

    def mini(self, p, w, h):
        y = h - 112
        line(p, 40, y, w-40, y, "#564844", 1.2)
        if self.track:
            t = self.track
            art(p, self.cover(t.path), 51, y+17, 78, 9)
            label(p, 152, y+16, w/2-360, 43, t.title, 26, WHITE, True)
            label(p, 152, y+56, w/2-360, 37, t.artist, 22, MUTED)
            self.area("mini", QRectF(43, y+4, w/2-224, 103), "Afficher le lecteur")
            progress = min(1, self.engine.position / t.duration)
            line(p, 40, y, 40+(w-80)*progress, y, ORANGE, 3)
        else:
            label(p, 51, y+27, 429, 56, "Aucun morceau", 28, MUTED)
        self.transport(p, w/2, y+56, .65, True)
        self.volume_bar(p, w-485, y+56, 433)

