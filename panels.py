"""Bibliothèque, file, favoris et réglages audio."""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, QSize, Qt, QEvent
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListView, QPushButton, QSlider, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from audio import BANDS, PRESETS, Equalizer
from design import WHITE, ORANGE, MUTED, RIGHT, art, icon, label, rounded
from library import clock, normalized

STYLE = """
QWidget { color: #fff8ed; font-family: "DM Sans"; font-size: 15px; }
QDialog, QMessageBox {background-color: #1d1919;}
QToolTip {color: #fff8ed; background: #312725; border: 1px solid #6c4a3b; padding: 5px;}
QMenu {background: #211e20; border: 1px solid #473932; border-radius: 10px; padding: 6px;}
QMenu::item {border-radius: 5px; padding: 9px 22px 9px 13px;}
QMenu::item:selected {color: #ff9167; background: #42302b;}
QMenu::separator {background: #4a3e3a; margin: 5px 10px; height: 1px;}
QPushButton, QLineEdit {border: 1px solid #56453e; border-radius: 10px; background: #2a2424;
                        padding: 10px 15px; selection-background-color: #a64c27;}
QPushButton {font-weight: bold;}
QPushButton:hover {background: #48322a;}
QPushButton#primary {background: #ff7945; color: #161113; border: 1px solid #ff7945;}
QPushButton#primary:hover {background: #ff9365;}
QPushButton:focus, QLineEdit:focus {border: 1px solid #ff9371;}
QListView {background: transparent; outline: 0; border: none;}
QScrollBar:vertical {border: none; background: transparent; width: 9px; margin: 0;}
QScrollBar::handle:vertical {background: #655653; border-radius: 4px; min-height: 28px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height: 0;}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background: none;}
QSlider::groove:vertical {background: #494143; width: 6px; border-radius: 3px;}
QSlider::add-page:vertical {background: #ff7945; border-radius: 3px;}
QSlider::handle:vertical {height: 16px; margin: 0 -5px; border-radius: 8px; background: #fff8ed;}
"""


def push(title, callback, primary=False):
    button = QPushButton(title)
    if primary:
        button.setObjectName("primary")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(callback)
    return button


class TrackModel(QAbstractListModel):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.paths = []

    def replace(self, paths):
        self.beginResetModel()
        self.paths = paths
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.paths)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.paths):
            return None
        path = self.paths[index.row()]
        if role == Qt.ItemDataRole.UserRole:
            return path
        if role == Qt.ItemDataRole.ToolTipRole:
            return path
        if role == Qt.ItemDataRole.DisplayRole:
            t = self.win.lib.tracks.get(path)
            if t:
                return f"{t.title} — {t.artist}"
        return None


class TrackRows(QStyledItemDelegate):
    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def sizeHint(self, option, index):
        return QSize(400, 79)

    def paint(self, p, option, index):
        path = index.data(Qt.ItemDataRole.UserRole)
        t = self.win.lib.tracks.get(path)
        if not t:
            return
        selected = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        w, y = option.rect.width(), option.rect.top()
        current = path == self.win.lib.current
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if selected or current:
            rounded(p, option.rect.adjusted(0, 2, -4, -2), "#39302e" if selected else "#34231f", 11)
        art(p, self.win.cover(path), 12, y+10, 58, 8)
        color = ORANGE if current else WHITE
        end = w*.5 if w >= 785 else w-184
        label(p, 88, y+12, end-103, 30, t.title, 18, color, True)
        label(p, 88, y+40, end-103, 25, t.artist, 15, MUTED)
        if w >= 785:
            label(p, end, y+15, w-end-210, 48, t.album, 15, MUTED)
        label(p, w-205, y+15, 85, 49, clock(round(t.duration)), 16, MUTED, align=RIGHT)
        fav = path in self.win.lib.favorites
        icon(p, "heart", w-79, y+39, 23, ORANGE if fav else MUTED, fav)
        if self.win.page == "library":
            icon(p, "close", w-30, y+39, 22, MUTED)
        p.restore()

    def editorEvent(self, event, model, option, index):
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            path = index.data(Qt.ItemDataRole.UserRole)
            from_right = option.rect.width() - event.position().x()
            if 55 < from_right < 104:
                self.win.favorite(path)
            elif from_right <= 55 and self.win.page == "library":
                self.win.remove(path)
            else:
                self.win.choose(path)
            return True
        return False

    def helpEvent(self, event, view, option, index):
        from PySide6.QtWidgets import QToolTip
        d = option.rect.right() - event.pos().x()
        if 54 < d < 103:
            QToolTip.showText(event.globalPos(), "Ajouter ou retirer des favoris")
            return True
        if d <= 54 and self.win.page == "library":
            QToolTip.showText(event.globalPos(), "Retirer de la bibliothèque, sans supprimer le fichier")
            return True
        return super().helpEvent(event, view, option, index)


class Browser(QWidget):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        top = QHBoxLayout()
        self.heading = QLabel()
        self.heading.setStyleSheet("font-size: 29px; font-weight: bold;")
        top.addWidget(self.heading)
        self.count = QLabel()
        self.count.setStyleSheet("color: #c5b7ad;")
        top.addWidget(self.count)
        top.addStretch()
        top.addWidget(push("Ouvrir un dossier", win.open_folder))
        top.addWidget(push("+  Fichiers", win.open_files, True))
        layout.addLayout(top)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText("Rechercher un titre, un artiste ou un album…")
        self.query.textChanged.connect(self.refresh)
        self.query.returnPressed.connect(self.play_first)
        layout.addWidget(self.query)
        self.rows = QListView()
        self.rows.setMouseTracking(True)
        self.rows.setUniformItemSizes(True)
        self.rows.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.model = TrackModel(win)
        self.rows.setModel(self.model)
        self.rows.setItemDelegate(TrackRows(win))
        self.rows.activated.connect(lambda idx: win.choose(idx.data(Qt.ItemDataRole.UserRole)))
        self.empty = QLabel()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setStyleSheet("color: #c5b7ad; font-size: 18px;")
        layout.addWidget(self.rows, 1)
        layout.addWidget(self.empty, 1)
        self.hide()

    def play_first(self):
        if self.model.paths:
            self.win.choose(self.model.paths[0])

    def refresh(self):
        win = self.win
        if win.page == "home":
            return
        title, placeholder = {
            "library": ("Bibliothèque", "Choisis des fichiers ou dépose un dossier dans la fenêtre."),
            "favorites": ("Favoris", "Clique sur le cœur d’un morceau pour le retrouver ici."),
            "queue": ("À suivre", "La file d’attente est vide."),
        }[win.page]
        self.heading.setText(title)
        lib = win.lib
        paths = win.next_paths if win.page == "queue" else list(lib.tracks)
        if win.page == "favorites":
            paths = [k for k in paths if k in lib.favorites]
        words = normalized(self.query.text()).split()
        if words:
            paths = [k for k in paths if all(w in lib.tracks[k].search for w in words)]
        self.count.setText(f"  {len(paths)} titre" + ("s" if len(paths) != 1 else ""))
        self.model.replace(paths)
        self.rows.setVisible(bool(paths))
        self.empty.setVisible(not paths)
        self.empty.setText("Aucun résultat pour cette recherche." if words else placeholder)


class Mixer(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Sillage — Égaliseur")
        self.win = win
        self.setMinimumWidth(495)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        title = QLabel("Égaliseur")
        title.setStyleSheet("font-size: 27px; font-weight: bold;")
        layout.addWidget(title)
        sub = QLabel("Les réglages s’appliquent pendant l’écoute.")
        sub.setStyleSheet("color:#bfb5ae;")
        layout.addWidget(sub)
        layout.addSpacing(15)
        sliders = QHBoxLayout()
        layout.addLayout(sliders)
        self.columns = []
        for freq, gain in zip(BANDS, win.engine.eq.gains):
            column = QVBoxLayout()
            sliders.addLayout(column)
            number = QLabel()
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setStyleSheet("color: #ff8653; font-weight: bold;")
            column.addWidget(number)
            slider = QSlider(Qt.Orientation.Vertical)
            slider.setRange(-9, 9)
            slider.setMinimumHeight(155)
            slider.setAccessibleName(f"{freq} Hz")
            slider.setValue(gain)
            slider.valueChanged.connect(self.adjust)
            column.addWidget(slider, 1, Qt.AlignmentFlag.AlignHCenter)
            unit = QLabel(f"{freq} Hz" if freq < 1000 else f"{freq//1000} kHz")
            unit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(unit)
            self.columns.append((slider, number))
        layout.addSpacing(18)
        options = QHBoxLayout()
        layout.addLayout(options)
        for name, gains in PRESETS.items():
            b = push(name, lambda checked=False, values=gains: self.preset(values))
            b.setAutoDefault(False)
            options.addWidget(b)
        layout.addSpacing(8)
        layout.addWidget(push("Terminé", self.accept, True))
        self.adjust()

    def preset(self, gains):
        for (slider, _), n in zip(self.columns, gains):
            slider.blockSignals(True)
            slider.setValue(n)
            slider.blockSignals(False)
        self.adjust()

    def adjust(self):
        values = [slider.value() for slider, _ in self.columns]
        for (_, number), n in zip(self.columns, values):
            number.setText(f"{n:+} dB" if n else "0 dB")
        self.win.engine.eq = Equalizer(values)
        self.win.changed()

