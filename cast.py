"""Envoi de la musique vers une TV ou enceinte DLNA/UPnP du réseau local."""
from __future__ import annotations

import mimetypes
import secrets
import socket
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin, urlparse
from xml.sax.saxutils import escape

SERVICE = "urn:schemas-upnp-org:service:AVTransport:1"
RENDER = "urn:schemas-upnp-org:service:RenderingControl:1"
renderers = {}  # adresse de lecture -> adresse de réglage du volume
FEATURES = "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000"
TYPES = {".mp3": "audio/mpeg", ".flac": "audio/flac", ".wav": "audio/wav", ".ogg": "audio/ogg"}


def describe(location):
    """Lit la fiche d'un appareil ; renvoie (nom, adresse de contrôle) ou None."""
    with urllib.request.urlopen(location, timeout=3) as reply:
        root = ET.fromstring(reply.read())
    ns = {"d": "urn:schemas-upnp-org:device-1-0"}
    base = root.findtext("d:URLBase", location, ns)
    for device in root.iterfind(".//d:device", ns):
        for service in device.iterfind("d:serviceList/d:service", ns):
            if "AVTransport" in service.findtext("d:serviceType", "", ns):
                for other in root.iterfind(".//d:service", ns):
                    if "RenderingControl" in other.findtext("d:serviceType", "", ns):
                        renderers[urljoin(base, service.findtext("d:controlURL", "", ns))] = \
                            urljoin(base, other.findtext("d:controlURL", "", ns))
                return (device.findtext("d:friendlyName", "Appareil réseau", ns),
                        urljoin(base, service.findtext("d:controlURL", "", ns)))
    return None


def discover(wait=3.0):
    """Recherche SSDP sur chaque carte réseau IPv4."""
    query = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
             'MAN: "ssdp:discover"\r\nMX: 2\r\n'
             f"ST: {SERVICE}\r\n\r\n").encode()
    try:
        addresses = set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        addresses = set()
    found, sockets = set(), []
    for address in addresses | {"0.0.0.0"}:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind((address, 0))
            if address != "0.0.0.0":
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
            sock.sendto(query, ("239.255.255.250", 1900))
            sock.settimeout(0.1)
            sockets.append(sock)
        except OSError:
            sock.close()
    end = time.monotonic() + wait
    while sockets and time.monotonic() < end:
        for sock in sockets:
            try:
                text = sock.recv(4096).decode(errors="ignore")
            except OSError:
                continue
            for line in text.splitlines():
                key, _, value = line.partition(":")
                if key.lower() == "location":
                    found.add(value.strip())
    for sock in sockets:
        sock.close()
    devices = {}
    for location in found:
        try:
            item = describe(location)
            if item:
                devices[item[1]] = item
        except Exception:
            pass
    return sorted(devices.values())


class Handler(BaseHTTPRequestHandler):
    """Ne sert que le morceau en cours, sous une adresse aléatoire."""
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send(False)

    def do_GET(self):
        self.send(True)

    def send(self, body):
        path = self.server.files.get(self.path)
        if not path:
            self.send_error(404)
            return
        size = path.stat().st_size
        start, end = 0, size - 1
        wanted = self.headers.get("Range", "")
        if wanted.startswith("bytes="):
            first, _, last = wanted[6:].split(",")[0].partition("-")
            try:
                if first:
                    start = int(first)
                    end = min(end, int(last)) if last else end
                else:
                    start = max(0, size - int(last))
            except ValueError:
                wanted = ""
        if start > end:
            self.send_error(416)
            return
        self.send_response(206 if wanted.startswith("bytes=") else 200)
        self.send_header("Content-Type", self.server.mime(path))
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if wanted.startswith("bytes="):
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("transferMode.dlna.org", "Streaming")
        self.send_header("contentFeatures.dlna.org", FEATURES)
        self.end_headers()
        if not body:
            return
        try:
            with path.open("rb") as source:
                source.seek(start)
                left = end - start + 1
                while left and (chunk := source.read(min(65536, left))):
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except OSError:
            pass


class Track:
    def __init__(self, path):
        self.path = path
        self.ended = False
        self.error = ""


class CastEngine:
    """Même interface que audio.Engine. La TV lit le fichier d'origine (sans égaliseur)."""
    def __init__(self, name, control, local):
        self.name, self.control = name, control
        self.eq = local.eq
        self.rendering = renderers.get(control)
        self._volume, self._muted = local.volume, False
        self.wanted = {}
        self.wake = threading.Event()
        self.stopped = False
        self.voice = None
        self.playing = False
        self.started = self.offset = 0.0
        self.generation = 0
        self.resume_at = 0.0
        target = urlparse(control)
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect((target.hostname, target.port or 80))
        self.host = probe.getsockname()[0]
        probe.close()
        self.server = ThreadingHTTPServer((self.host, 0), Handler)
        self.server.files = {}
        self.server.mime = lambda p: TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        if self.rendering:
            try:  # Partir du volume actuel de la TV pour éviter un saut brutal.
                reply = self.call("GetVolume", "<Channel>Master</Channel>", RENDER)
                self._volume = min(1.0, int(ET.fromstring(reply).findtext(".//CurrentVolume")) / 100)
            except (OSError, ValueError, TypeError, ET.ParseError):
                pass
            threading.Thread(target=self.send_volume, daemon=True).start()

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, value):
        self._volume = value
        self.wanted["SetVolume"] = f"<DesiredVolume>{round(value * 100)}</DesiredVolume>"
        self.wake.set()

    @property
    def muted(self):
        return self._muted

    @muted.setter
    def muted(self, value):
        if value != self._muted:
            self._muted = value
            self.wanted["SetMute"] = f"<DesiredMute>{int(value)}</DesiredMute>"
            self.wake.set()

    def send_volume(self):
        """Envoie seulement le dernier réglage, sans bloquer l'interface."""
        while not self.stopped:
            self.wake.wait()
            self.wake.clear()
            while self.wanted:
                action, value = self.wanted.popitem()
                try:
                    self.call(action, "<Channel>Master</Channel>" + value, RENDER)
                except OSError as exc:
                    print(f"Sillage — volume TV : {exc}")

    def call(self, action, extra="", service=SERVICE):
        body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:{action} xmlns:u="{service}"><InstanceID>0</InstanceID>{extra}</u:{action}>'
                '</s:Body></s:Envelope>').encode()
        url = self.control if service == SERVICE else self.rendering
        request = urllib.request.Request(url, body, {
            "Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{service}#{action}"'})
        with urllib.request.urlopen(request, timeout=4) as reply:
            return reply.read()

    def state(self):
        return ET.fromstring(self.call("GetTransportInfo")).findtext(".//CurrentTransportState")

    def seek_tv(self, position):
        """La plupart des TV n'acceptent l'avance qu'une fois la lecture commencée."""
        seconds = int(position)
        stamp = f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"
        try:
            for _ in range(20):
                if self.state() in ("PLAYING", "PAUSED_PLAYBACK"):
                    break
                time.sleep(0.25)
            self.call("Seek", f"<Unit>REL_TIME</Unit><Target>{stamp}</Target>")
        except (OSError, ET.ParseError) as exc:
            print(f"Sillage — avance refusée par la TV : {exc}")
            return
        self.offset, self.started = position, time.monotonic()

    @property
    def position(self):
        return self.offset + (time.monotonic() - self.started if self.playing else 0)

    def load(self, path, position=0.0, play=True):
        file = Path(path)
        if not file.is_file():
            raise FileNotFoundError(path)
        if self.voice and self.voice.path == path and not self.voice.ended:
            # Même morceau : se déplacer sans renvoyer le fichier.
            if play:
                self.play()
            if position or self.position:
                self.seek_tv(position)
                if not self.playing:
                    self.offset = position
            return
        self.clear()
        try:
            self.call("Stop")
        except OSError:
            pass
        url = f"/{secrets.token_hex(12)}{file.suffix.lower()}"
        self.server.files = {url: file}
        full = f"http://{self.host}:{self.server.server_port}{url}"
        meta = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
                f'<item id="0" parentID="-1" restricted="1"><dc:title>{escape(file.stem)}</dc:title>'
                '<upnp:class>object.item.audioItem.musicTrack</upnp:class>'
                f'<res protocolInfo="http-get:*:{self.server.mime(file)}:{FEATURES}">{full}</res></item></DIDL-Lite>')
        self.call("SetAVTransportURI",
                  f"<CurrentURI>{full}</CurrentURI><CurrentURIMetaData>{escape(meta)}</CurrentURIMetaData>")
        self.voice = Track(path)
        self.offset = 0.0
        if play or position:
            self.play()
        if position:
            self.seek_tv(position)
        if not play:
            self.pause()

    def play(self):
        if self.voice is None or self.playing:
            return
        self.call("Play", "<Speed>1</Speed>")
        self.playing = True
        self.started = time.monotonic()
        self.generation += 1
        if self.resume_at:
            position, self.resume_at = self.resume_at, 0.0
            self.seek_tv(position)
        threading.Thread(target=self.watch, args=(self.voice, self.generation), daemon=True).start()

    def watch(self, voice, generation):
        """Repère la fin du morceau pour passer au suivant."""
        seen = False
        failures = 0
        while self.playing and generation == self.generation:
            time.sleep(1)
            try:
                reply = self.call("GetTransportInfo")
                failures = 0
            except OSError:
                failures += 1
                if failures < 5:
                    continue
                voice.error, voice.ended = "TV injoignable", True
                return
            if generation != self.generation or not self.playing:
                return
            if b">PLAYING<" in reply:
                seen = True
            elif b">STOPPED<" in reply or b">NO_MEDIA_PRESENT<" in reply:
                if seen or time.monotonic() - self.started > 10:
                    if not seen:
                        voice.error = "La TV n'a pas lu ce fichier"
                    voice.ended = True
                    return

    def pause(self):
        if not self.playing:
            return
        self.offset = self.position
        self.playing = False
        self.generation += 1
        if not (self.voice and self.voice.ended):
            try:
                self.call("Pause")
            except OSError as exc:
                # Sans pause : arrêter, puis reprendre au même endroit.
                print(f"Sillage — pause refusée : {exc}")
                self.resume_at = self.offset
                try:
                    self.call("Stop")
                except OSError:
                    pass

    def clear(self):
        self.pause()
        self.voice = None
        self.resume_at = 0.0

    def close(self):
        if self.voice:
            try:
                self.call("Stop")
            except OSError:
                pass
        self.playing = False
        self.voice = None
        self.stopped = True
        self.wake.set()
        self.server.shutdown()
        self.server.server_close()
