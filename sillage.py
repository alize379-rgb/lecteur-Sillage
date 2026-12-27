"""Sillage • lecteur audio de bureau pour Python 3.10+."""
from __future__ import annotations

import json
import os
import sys
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlparse

import miniaudio as ma
from threading import Event

from PySide6.QtCore import (QObject, QPoint, QStandardPaths, QTimer, Qt,
                            Signal, Slot)
from PySide6.QtGui import QFontDatabase, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QMenu, QMessageBox)

from audio import AMBIENCES, Engine, Equalizer, amplitudes, waveform
from cast import CastEngine, discover
from design import Stage
from library import ASSETS, Track, Library, candidates, cover_image, scan_track
from panels import Browser, Mixer, STYLE


class Loader(QObject):
    """Les tâches lourdes produisent seulement des données, jamais des widgets."""
    result = Signal(object, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.closed = Event()
        self.pool = ThreadPoolExecutor(2, thread_name_prefix="sillage-images")
        self.importer = ThreadPoolExecutor(1, thread_name_prefix="sillage-import")
        self.analyzer = ThreadPoolExecutor(1, thread_name_prefix="sillage-onde")
        self.stop_wave = Event()

    def scan(self, sources, autoplay):
        def work():
            failed, success = 0, 0
            batch = []
            for path in candidates(sources, self.closed.is_set):
                if self.closed.is_set():
                    return
                try:
                    batch.append(scan_track(path))
                except Exception:
                    failed += 1
                    continue
                success += 1
                if success == 1 or len(batch) >= 60:
                    self.result.emit("batch", (batch, autoplay and success == 1))
                    batch = []
            if not self.closed.is_set():
                if batch:
                    self.result.emit("batch", (batch, False))
                self.result.emit("done", (success, failed))
        self.importer.submit(work)

    def image(self, path, large):
        def work():
            try:
                image = cover_image(path, 1100 if large else 216)
            except Exception:
                image = None
            if not self.closed.is_set():
                self.result.emit("art", (path, large, image))
        self.pool.submit(work)

    def analyze(self, path):
        self.stop_wave.set()
        stop = self.stop_wave = Event()
        if not path:
            return

        def work():
            if stop.is_set():
                return
            try:
                values = waveform(path, stop.is_set)
            except Exception:
                values = []
            if not stop.is_set():
                self.result.emit("wave", (path, amplitudes(values, 72)))
        self.analyzer.submit(work)

    def close(self):
        self.closed.set()
        self.stop_wave.set()
        for pool in (self.pool, self.importer, self.analyzer):
            pool.shutdown(wait=False, cancel_futures=True)


class Sillage(Stage):
    def __init__(self, data_dir=None, engine=None):
        super().__init__()
        self.setWindowTitle("Sillage")
        self.setWindowIcon(QIcon(str(ASSETS / "sillage.svg")))
        self.engine = engine or Engine()
        self.lib = Library()
        self.loader = Loader(self)
        self.loader.result.connect(self.receive)
        self.closed = False
        self.ambience = "Aucune"
        self.fade = 0  # Fondu enchaîné en secondes, 0 = désactivé.
        self.auto_tv = False
        self.state = Path(data_dir or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation)) / "bibliotheque.json"
        self.last_folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        self.artwork = QPixmap(str(ASSETS / "riviera.png"))
        self.thumbs = OrderedDict()
        self.big = OrderedDict()
        self.pending = set()
        self.wave_heights = amplitudes([], 72)
        self.next_paths = []
        self.banner_timer = QTimer(self, singleShot=True)
        self.banner_timer.timeout.connect(self.hide_banner)
        self.writer = QTimer(self, singleShot=True)
        self.writer.timeout.connect(self.save)
        self.browser = Browser(self)
        self.read_state()
        self.refresh()
        self.loader.analyze(self.lib.current)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(65)
        self.setup_keys()
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(1272, int(screen.width()*.91), int((screen.height()-45)*1.44))
        self.resize(max(780, width), max(524, int(width / 1.5)))

    @property
    def track(self):
        return self.lib.tracks.get(self.lib.current)

    def setup_keys(self):
        for key, fn in [
            (QKeySequence.StandardKey.Open, self.open_files),
            ("Ctrl+Shift+O", self.open_folder),
            (QKeySequence.StandardKey.Find, self.search),
            ("Ctrl+1", lambda: self.show_page("home")),
            ("Ctrl+2", lambda: self.show_page("library")),
            ("Ctrl+3", lambda: self.show_page("favorites")),
            ("Ctrl+E", self.mixer), ("Ctrl+Q", self.close),
            ("Ctrl+Right", lambda: self.step(1)), ("Ctrl+Left", lambda: self.step(-1)),
        ]:
            QShortcut(QKeySequence(key), self).activated.connect(fn)

    def keyPressEvent(self, event):
        k = Qt.Key
        key = event.key()
        if key == k.Key_Escape:
            self.show_page("home")
        elif key in (k.Key_Space, k.Key_MediaPlay, k.Key_MediaTogglePlayPause, k.Key_MediaPause):
            self.toggle()
        elif key in (k.Key_Left, k.Key_Right):
            self.seek(self.engine.position + (-5 if key == k.Key_Left else 5))
        elif key in (k.Key_Up, k.Key_Down):
            self.set_volume(self.engine.volume + (.05 if key == k.Key_Up else -.05))
        elif key == k.Key_M:
            self.action("mute")
        elif key == k.Key_F:
            self.favorite(self.lib.current)
        elif key in (k.Key_MediaNext, k.Key_MediaPrevious):
            self.step(1 if key == k.Key_MediaNext else -1)
        else:
            super().keyPressEvent(event)

    def read_state(self):
        if not self.state.is_file():
            return
        try:
            data = json.loads(self.state.read_text(encoding="utf-8"))
            tracks = [Track(**t) for t in data["tracks"]]
            self.lib.add(tracks)
            self.lib.favorites = set(data["favorites"]).intersection(self.lib.tracks)
            if data.get("current") in self.lib.tracks:
                self.lib.current = data["current"]
            self.lib.repeat = int(data.get("repeat", 0)) % 3
            self.lib.shuffle = bool(data.get("shuffle"))
            order = data.get("order", [])
            if len(order) == len(self.lib.tracks) and set(order) == set(self.lib.tracks):
                self.lib.order = order
            self.last_folder = str(data.get("last_folder", self.last_folder))
            self.engine.volume = min(1.0, max(0.0, float(data.get("volume", .65))))
            self.fade = min(10, max(0, int(data.get("crossfade", 0))))
            self.set_ambience(data.get("ambience", "Aucune"), save=False)
            gains = data.get("eq", [])
            if len(gains) == 5:
                self.engine.eq = Equalizer([min(9, max(-9, int(g))) for g in gains])
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            self.lib = Library()
            self.notify("Lecture de la bibliothèque impossible. Réimporte tes fichiers.", 6000)
            try:
                self.state.rename(self.state.with_suffix(".json.bak"))
            except OSError:
                pass

    def save(self):
        data = {
            "tracks": [asdict(t) for t in self.lib.tracks.values()],
            "current": self.lib.current, "order": self.lib.order,
            "favorites": sorted(self.lib.favorites), "repeat": self.lib.repeat,
            "shuffle": self.lib.shuffle, "volume": self.engine.volume,
            "eq": self.engine.eq.gains, "crossfade": self.fade, "ambience": self.ambience, "last_folder": self.last_folder,
        }
        try:
            self.state.parent.mkdir(exist_ok=True, parents=True)
            tmp = self.state.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.state)
        except OSError:
            self.notify("Impossible d’enregistrer la bibliothèque sur ce disque.", 5000)

    def changed(self):
        self.writer.start(700)
        self.update()

    def refresh(self):
        self.next_paths = self.lib.upcoming()
        self.browser.refresh()
        self.sync_record()
        self.update()

    def cover(self, path, large=False):
        if not path or self.closed:
            return self.artwork
        key = (path, large)
        store = self.big if large else self.thumbs
        if path in store:
            store.move_to_end(path)
            return store[path]
        if key not in self.pending:
            self.pending.add(key)
            self.loader.image(path, large)
        return self.thumbs.get(path, self.artwork)

    @Slot(object, object)
    def receive(self, kind, value):
        if self.closed:
            return
        if kind == "outputs":
            self.choose_output(*value)
        elif kind == "wave":
            path, heights = value
            if self.lib.current == path:
                self.wave_heights = heights
                self.update()
        elif kind == "art":
            path, large, img = value
            self.pending.discard((path, large))
            store = self.big if large else self.thumbs
            store[path] = QPixmap.fromImage(img) if img and not img.isNull() else self.artwork
            if len(store) > (4 if large else 160):
                store.popitem(last=False)
            self.browser.rows.viewport().update()
            self.update()
        elif kind == "batch":
            tracks, autoplay = value
            for t in tracks:
                self.big.pop(t.path, None)
                self.thumbs.pop(t.path, None)
            self.lib.add(tracks)
            if autoplay:
                self.select(tracks[0].path)
            else:
                self.refresh()
                self.changed()
        elif kind == "done":
            total, failed = value
            if not total:
                self.notify("Aucun fichier audio lisible. Essaie un MP3, FLAC, WAV ou OGG.", 5300)
            elif failed:
                self.notify(f"{total} titre(s) lu(s) · {failed} fichier(s) illisible(s)", 4500)
            elif total > 1 and not self.banner:
                self.notify(f"{total} titres dans cette sélection", 2200)

    def open_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choisir des morceaux", self.last_folder,
            "Musique (*.mp3 *.flac *.wav *.ogg *.MP3 *.FLAC *.WAV *.OGG);;Tous les fichiers (*)")
        if paths:
            self.last_folder = str(Path(paths[0]).parent)
            self.import_files(paths)

    def open_folder(self):
        directory = QFileDialog.getExistingDirectory(self, "Ouvrir un dossier de musique", self.last_folder)
        if directory:
            self.last_folder = directory
            self.import_files([directory])

    def import_files(self, paths):
        play = not self.track or self.page == "home"
        if play:
            self.show_page("home")
        self.notify("Lecture des fichiers…", 2500)
        self.loader.scan(paths, play)

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.dropping = True
            self.browser.hide()
            self.update()

    def dragLeaveEvent(self, event):
        self.dropping = False
        self.browser.setVisible(self.page != "home")
        self.update()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.dragLeaveEvent(event)
        if files:
            event.acceptProposedAction()
            self.import_files(files)

    def notify(self, message, duration=2800):
        self.banner = message
        self.banner_timer.start(duration)
        self.update()

    def hide_banner(self):
        self.banner = ""
        self.update()

    def select(self, path, play=True, fade=0):
        if not path or path not in self.lib.tracks:
            return
        self.hide_banner()
        if self.lib.current != path or self.engine.voice is None:
            self.wave_heights = amplitudes([], 72)
            self.loader.analyze(path)
        self.lib.current = path
        if not fade:
            self.engine.clear()
        if play:
            self.load_audio(0, True, fade)
        self.refresh()
        self.changed()

    def load_audio(self, position, play, fade=0):
        if not self.track:
            return
        path = self.track.path
        try:
            if fade:
                self.engine.load(path, position, play, fade=fade)
            else:
                self.engine.load(path, position, play)
            self.setWindowTitle(f"{self.track.title} — {self.track.artist}  ·  Sillage")
        except Exception as exc:
            self.engine.clear()
            if not Path(path).is_file():
                message = "Fichier introuvable. Vérifie son emplacement ou réimporte le morceau."
            elif "device" in str(exc).lower() or "sortie audio" in str(exc).lower():
                message = "Sortie audio indisponible. Vérifie tes haut-parleurs ou ton casque."
            else:
                message = "Impossible de lire ce fichier. Vérifie son format ou son intégrité."
            self.notify(message, 6000)
            print(f"Sillage — {exc}", file=sys.stderr)
        self.sync_record()
        self.update()

    def choose(self, path):
        if path in self.lib.tracks:
            self.show_page("home")
            self.select(path)

    def toggle(self):
        if not self.track:
            self.open_files()
        elif self.engine.playing:
            self.engine.pause()
        elif self.engine.voice and not self.engine.voice.ended:
            try:
                self.engine.play()
            except Exception:
                self.notify("Impossible de démarrer la sortie audio.")
        else:
            self.load_audio(0, True)
        self.sync_record()
        self.update()

    def seek(self, position):
        if self.track:
            to = max(0, min(position, self.track.duration-.06))
            self.load_audio(to, self.engine.playing)

    def step(self, direction):
        if self.track:
            self.select(self.lib.step(direction))

    def set_volume(self, value):
        self.engine.volume = min(1.0, max(0.0, value))
        self.engine.muted = False
        self.changed()

    def tick(self):
        if not self.engine.playing:
            return
        voice = self.engine.voice
        if voice and voice.ended:
            self.engine.pause()
            target = self.lib.step(automatic=True)
            if voice.error:
                self.notify("Lecture interrompue. Vérifie le fichier.")
            elif target:
                self.select(target)
            self.sync_record()
            self.update()
            return
        # Fondu : lancer le suivant avant la fin (sorties du PC uniquement).
        if (self.fade and voice and self.track and isinstance(self.engine, Engine)
                and self.track.duration > 2 * self.fade
                and self.track.duration - self.engine.position <= self.fade):
            target = self.lib.step(automatic=True)
            if target and target != self.lib.current:
                self.select(target, fade=self.fade)
                return
        if not self.spin_timer.isActive() and self.page == "home":
            self.sync_record()
        s, left, w, h = self.metrics()
        if self.page == "home":
            self.update(int(left+w*.515*s), int((h/2-411)*s), int(w*.485*s), int(536*s))
        else:
            self.update(0, int((h-120)*s), self.width(), int(120*s)+1)

    def favorite(self, path):
        if path not in self.lib.tracks:
            return
        self.lib.favorites.symmetric_difference_update([path])
        if self.page == "favorites":
            self.browser.refresh()
        else:
            self.browser.rows.viewport().update()
        self.changed()

    def remove(self, path):
        if path not in self.lib.tracks:
            return
        selected = self.lib.current == path
        play = selected and self.engine.playing
        self.lib.remove(path)
        if selected:
            self.engine.clear()
            if self.track:
                self.select(self.lib.current, play)
            else:
                self.setWindowTitle("Sillage")
                self.loader.analyze(None)
                self.wave_heights = amplitudes([], 72)
        self.refresh()
        self.changed()
        self.notify("Titre retiré de la bibliothèque. Le fichier est conservé.")

    def show_page(self, page):
        self.page = page
        self.sync_record()
        self.over = self.pressed = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setToolTip("")
        self.browser.setVisible(page != "home")
        self.browser.query.clear()
        self.browser.refresh()
        self.browser.rows.scrollToTop()
        self.setFocus()
        self.update()

    def search(self):
        self.show_page("library")
        self.browser.query.setFocus()
        self.browser.query.selectAll()

    def mixer(self):
        Mixer(self).exec()

    def settings(self):
        menu = QMenu(self)
        menu.addAction("Choisir des fichiers…", self.open_files)
        menu.addAction("Ouvrir un dossier…", self.open_folder)
        menu.addSeparator()
        menu.addAction("Égaliseur", self.mixer)
        menu.addAction("Sortie audio…", self.find_outputs)
        rooms = menu.addMenu("Ambiance")
        for name in AMBIENCES:
            action = rooms.addAction(name)
            action.setCheckable(True)
            action.setChecked(self.ambience == name)
            action.triggered.connect(lambda _=False, value=name: self.set_ambience(value))
        fades = menu.addMenu("Fondu enchaîné")
        for seconds in (0, 3, 6, 10):
            action = fades.addAction(f"{seconds} secondes" if seconds else "Désactivé")
            action.setCheckable(True)
            action.setChecked(self.fade == seconds)
            action.triggered.connect(lambda _=False, value=seconds: self.set_fade(value))
        menu.addAction("Raccourcis clavier", self.help_keys)
        menu.addSeparator()
        menu.addAction("Quitter", self.close)
        s, left, w, _ = self.metrics()
        at = QPoint(int(left+(w-40)*s)-menu.sizeHint().width(), int(73*s))
        menu.exec(self.mapToGlobal(at))
        menu.deleteLater()

    def set_ambience(self, name, save=True):
        self.ambience = name if name in AMBIENCES else "Aucune"
        if isinstance(self.engine, Engine):
            self.engine.set_ambience(self.ambience)
        elif save:
            self.notify("Les ambiances s’appliquent aux sorties du PC, pas à la TV.", 4000)
        if save:
            self.changed()

    def set_fade(self, seconds):
        self.fade = seconds
        self.changed()

    def find_outputs(self, auto=False):
        self.auto_tv = auto
        self.notify("Recherche des sorties audio et des TV…", 5000)

        def work():
            try:
                local = [(d["name"], d["id"]) for d in ma.Devices().get_playbacks()]
            except Exception:
                local = []
            try:
                remote = discover()
            except Exception:
                remote = []
            if not self.closed:
                self.loader.result.emit("outputs", (local, remote))
        threading.Thread(target=work, daemon=True).start()

    def choose_output(self, local, remote):
        auto, self.auto_tv = self.auto_tv, False
        if auto and not remote:
            self.notify("Aucune TV trouvée. Le son reste sur le PC.", 6000)
            print("Sillage — aucune TV trouvée sur le réseau.")
            return
        choices = {"Sortie par défaut du PC": ("local", None)}
        for name, ident in local:
            choices[f"PC : {name}"] = ("local", ident)
        for name, control in remote:
            choices[f"Réseau : {name}  ({urlparse(control).hostname})"] = ("tv", name, control)
        if auto and len(remote) == 1:  # Une seule TV : la choisir sans demander.
            label, ok = list(choices)[-1], True
        else:
            label, ok = QInputDialog.getItem(self, "Sortie audio", "Envoyer le son vers :",
                                             list(choices), 0, False)
        if not ok:
            return
        choice, old = choices[label], self.engine
        position, playing, loaded = old.position, old.playing, old.voice is not None
        try:
            if choice[0] == "tv":
                new = CastEngine(choice[1], choice[2], old)
            else:
                new = Engine()
                new.volume, new.muted, new.eq, new.device_id = old.volume, old.muted, old.eq, choice[1]
        except OSError:
            self.notify("Appareil injoignable.", 5000)
            return
        old.close()
        self.engine = new
        self.set_ambience(self.ambience, save=False)
        if loaded:
            self.load_audio(position, playing)
        if self.engine.voice or not loaded:
            self.notify(f"Sortie : {label}", 3500)

    def help_keys(self):
        QMessageBox.information(self, "Sillage — Raccourcis",
            "Espace     Lecture ou pause\n← / →     Reculer ou avancer de 5 s\n"
            "Ctrl + ← / →     Titre précédent ou suivant\n↑ / ↓     Volume\n"
            "M     Couper ou rétablir le son\nF     Ajouter ou retirer des favoris\n"
            "Ctrl + O     Choisir des fichiers\nCtrl + Maj + O     Dossier\n"
            "Ctrl + F     Rechercher\nCtrl + E     Égaliseur\nÉchap     Lecteur\n\n"
            "Sur Mac, utilise ⌘ à la place de Ctrl.")

    def action(self, key):
        if key in ("home", "library", "favorites", "queue"):
            self.show_page(key)
        elif key in ("logo", "mini"):
            self.show_page("home")
        elif key == "shuffle":
            self.lib.shuffle = not self.lib.shuffle
            self.lib.rearrange()
            self.refresh()
            self.changed()
        elif key == "repeat":
            self.lib.repeat = (self.lib.repeat + 1) % 3
            self.notify(["Répétition désactivée", "Toute la file en boucle",
                         "Ce morceau en boucle"][self.lib.repeat], 1400)
            self.refresh()
            self.changed()
        elif key == "mute":
            self.engine.muted = not self.engine.muted
            self.update()
        elif key.startswith("up"):
            i = int(key[2:])
            if i < len(self.next_paths):
                self.select(self.next_paths[i])
        else:
            functions = {"open": self.open_files, "cover_open": self.open_files,
                         "folder": self.open_folder, "favorite": lambda: self.favorite(self.lib.current),
                         "prev": lambda: self.step(-1), "next": lambda: self.step(1),
                         "play": self.toggle, "settings": self.settings,
                         "search": self.search, "eq": self.mixer}
            if key in functions:
                functions[key]()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        s, left, w, h = self.metrics()
        self.browser.setGeometry(round(left+50*s), round(108*s), round((w-100)*s), round((h-284)*s))

    def closeEvent(self, event):
        self.closed = True
        self.timer.stop()
        self.spin_timer.stop()
        self.writer.stop()
        self.loader.close()
        self.engine.close()
        self.save()
        event.accept()


def application(args):
    app = QApplication(args)
    app.setApplicationName("Sillage")
    app.setApplicationDisplayName("Sillage")
    for path in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(path))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    return app


if __name__ == "__main__":
    app = application(sys.argv)
    win = Sillage()
    win.show()
    files = [a for a in sys.argv[1:] if a != "--tv"]
    if files:
        win.import_files(files)
    if "--tv" in sys.argv:
        win.find_outputs(auto=True)
    sys.exit(app.exec())

