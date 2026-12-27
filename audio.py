"""Lecture locale en flux, égaliseur stéréo et enveloppe de la forme d’onde."""
from __future__ import annotations

import math

import miniaudio as ma
import numpy as np


RATE = 44100
FORMAT = ma.SampleFormat.FLOAT32
BANDS = (80, 250, 1000, 4000, 12000)
PRESETS = {
    "Neutre": (0, 0, 0, 0, 0),
    "Basses": (5, 3, 0, 0, 0),
    "Voix": (-3, -1, 3, 2, -1),
    "Clarté": (0, -2, 0, 3, 4),
    "Concert": (3, 1, -2, 2, 3),
}


def waveform(path, cancelled=lambda: False, bars=288):
    """Lit en mono par blocs, sans garder le PCM d'un morceau en mémoire."""
    energy = []
    with_stream = ma.stream_file(path, FORMAT, 1, 8000, frames_to_read=800)
    try:
        for chunk in with_stream:
            if cancelled():
                return []
            samples = np.frombuffer(chunk, dtype=np.float32)
            energy.append(float(np.sqrt(np.mean(samples ** 2))))
    finally:
        with_stream.close()
    if not energy:
        return []
    data = np.asarray(energy)
    if len(data) < bars:
        return np.interp(np.linspace(0, len(data) - 1, bars), np.arange(len(data)), data).tolist()
    edges = np.linspace(0, len(data), bars + 1, dtype=int)
    return [float(np.mean(data[a:b])) for a, b in zip(edges, edges[1:])]


def amplitudes(values, count):
    if not values:
        return [0.12 + 0.6 * abs(math.sin(i * 0.34)) *
                (0.25 + 0.75 * abs(math.cos(0.13 * i))) for i in range(count)]
    data = np.asarray(values)
    size = len(data) // count
    if size:
        data = np.mean(data[:size * count].reshape(count, size), axis=1)
    else:
        data = np.interp(np.linspace(0, len(data) - 1, count), np.arange(len(data)), data)
    floor, peak = np.percentile(data, (3, 98))
    if peak < 0.00001:
        return [0.06] * count
    floor *= 0.83
    return (0.11 + 0.89 * np.clip((data - floor) / (peak - floor), 0, 1)).tolist()


class Equalizer:
    """Filtre FIR à phase linéaire. Convolution par recouvrement, canaux séparés."""
    TAPS = 1025

    def __init__(self, gains):
        self.gains = tuple(gains)
        self.responses = {}
        if any(self.gains):
            frequencies = np.fft.rfftfreq(8192, 1 / RATE)
            db = np.interp(np.log2(np.maximum(1, frequencies)), np.log2(BANDS), self.gains)
            impulse = np.fft.fftshift(np.fft.irfft(10 ** (db / 20)))
            self.kernel = impulse[3584:4609] * np.hanning(self.TAPS)

    def apply(self, frames, history):
        if not any(self.gains):
            return frames
        block = np.concatenate((history, frames))
        length = len(block)
        size = 1 << (length - 1).bit_length()
        if size not in self.responses:
            self.responses[size] = np.fft.rfft(self.kernel, size)[:, None]
        history[:] = block[-len(history):]
        spec = np.fft.rfft(block, size, axis=0) * self.responses[size]
        return np.fft.irfft(spec, size, axis=0)[len(history):length]


# Durée de résonance, délai initial (s), niveau de l'effet, douceur (lissage des aigus).
AMBIENCES = {
    "Aucune": None,
    "Studio": (0.3, 0.008, 0.20, 3),
    "Salle de spectacle": (1.1, 0.025, 0.40, 8),
    "Concert": (1.5, 0.040, 0.50, 5),
    "Cathédrale": (1.6, 0.060, 0.75, 14),
    "Plein air": "echo",
}


class Ambience:
    """Réverbération stéréo par convolution avec une réponse de lieu synthétique."""
    def __init__(self, name):
        setting = AMBIENCES[name]
        if setting == "echo":  # Dehors : peu de résonance, quelques échos lointains.
            ir = np.zeros((round(.5 * RATE), 2))
            for delay, left, right in ((.11, .16, .05), (.23, .04, .13), (.41, .07, .06)):
                ir[round(delay * RATE)] = left, right
        else:
            duration, delay, wet, smooth = setting
            count = round(duration * RATE)
            noise = np.random.default_rng(7).standard_normal((count, 2))
            noise = np.stack([np.convolve(noise[:, c], np.ones(smooth) / smooth, "same")
                              for c in (0, 1)], axis=1)
            noise *= np.exp(-6.9 * np.arange(count) / count)[:, None]
            noise *= wet / np.sqrt(np.sum(noise ** 2, axis=0))
            ir = np.concatenate((np.zeros((round(delay * RATE), 2)), noise))
        ir[0] += 1.0  # Son direct.
        ir /= np.sqrt(np.sum(ir ** 2, axis=0))
        self.ir = ir
        self.responses = {}
        self.history = np.zeros((len(ir) - 1, 2), dtype=np.float32)

    def apply(self, frames):
        block = np.concatenate((self.history, frames))
        size = 1 << (len(block) - 1).bit_length()
        if size not in self.responses:
            self.responses[size] = np.fft.rfft(self.ir, size, axis=0)
        self.history = block[-len(self.history):]
        out = np.fft.irfft(np.fft.rfft(block, size, axis=0) * self.responses[size], size, axis=0)
        return np.clip(out[len(self.history):len(block)], -1, 1).astype(np.float32)

    def reset(self):
        self.history[:] = 0


class Voice:
    """Un décodeur par titre. Le fil de sortie est seul à lire ses échantillons."""
    def __init__(self, path, position):
        self.path = path
        self.frame = max(0, round(position * RATE))
        self.decoder = ma.stream_file(path, FORMAT, 2, RATE, frames_to_read=16384,
                                      seek_frame=self.frame)
        self.history = np.zeros((Equalizer.TAPS - 1, 2), dtype=np.float32)
        self.ended = False
        self.error = ""

    def pull(self, count, gain, equalizer):
        if self.ended:
            return bytes(count * 8)
        try:
            chunk = self.decoder.send(count)
            pcm = np.frombuffer(chunk, dtype=np.float32).reshape(-1, 2)
            self.frame += len(pcm)
            out = equalizer.apply(pcm, self.history)
            return np.clip(out * gain, -1, 1).astype(np.float32, copy=False).tobytes()
        except StopIteration:
            self.ended = True
        except Exception as exc:
            self.error = str(exc)
            self.ended = True
        return bytes(count * 8)


class Engine:
    """Aucune dépendance au lecteur du système. La sortie est ouverte à la demande."""
    def __init__(self, backends=None):
        self.backends = backends
        self.device = None
        self.device_id = None
        self.voice = None
        self.tail = None  # Morceau sortant : (voix, durée du fondu, avancement).
        self.playing = False
        self.volume = 0.65
        self.muted = False
        self.eq = Equalizer(PRESETS["Neutre"])
        self.ambience = None

    @property
    def position(self):
        return self.voice.frame / RATE if self.voice else 0.0

    def _output(self):
        requested = yield b""
        while True:
            voice = self.voice
            if voice is not None and self.playing:
                gain = 0.0 if self.muted else self.volume
                buf = voice.pull(requested, gain, self.eq)
                if self.tail:
                    buf = self._mix(buf, requested, gain)
                room = self.ambience
                if room:
                    pcm = np.frombuffer(buf.ljust(requested * 8, b"\x00"), dtype=np.float32)
                    buf = room.apply(pcm.reshape(-1, 2)).tobytes()
            else:
                buf = b""
            requested = yield buf.ljust(requested * 8, b"\x00")

    def _mix(self, incoming, count, gain):
        """Fondu à puissance constante entre le morceau sortant et le nouveau."""
        tail = self.tail
        if not tail:
            return incoming
        old, total, done = tail
        new = np.frombuffer(incoming.ljust(count * 8, b"\x00"), dtype=np.float32).reshape(-1, 2)
        out = np.frombuffer(old.pull(count, gain, self.eq).ljust(count * 8, b"\x00"),
                            dtype=np.float32).reshape(-1, 2)
        ramp = np.clip((done[0] + np.arange(count)) / total, 0, 1)[:, None] * (math.pi / 2)
        done[0] += count
        if done[0] >= total or old.ended:
            self.tail = None
        return np.clip(new * np.sin(ramp) + out * np.cos(ramp), -1, 1).astype(np.float32).tobytes()

    def set_ambience(self, name):
        self.ambience = Ambience(name) if AMBIENCES.get(name) else None

    def load(self, path, position=0.0, play=True, fade=0.0):
        # Ouvrir avant de remplacer la source pour préserver la piste si un accès échoue.
        voice = Voice(path, position)
        if not play:
            self.pause()
        old = self.voice
        self.tail = (old, round(fade * RATE), [0]) if fade and old and play else None
        self.voice = voice
        if play:
            self.play()

    def play(self):
        if self.voice is None:
            return
        if self.device is None:
            dev = ma.PlaybackDevice(FORMAT, 2, RATE, buffersize_msec=35,
                                    backends=self.backends, device_id=self.device_id, app_name="Sillage")
            if dev.backend.lower() == "null" and self.backends is None:
                dev.close()
                raise RuntimeError("Aucune sortie audio disponible.")
            self.device = dev
        self.playing = True
        if not self.device.running:
            stream = self._output()
            next(stream)
            try:
                self.device.start(stream)
            except Exception:
                self.close()
                raise

    def pause(self):
        self.playing = False
        if self.device is not None and self.device.running:
            self.device.stop()

    def clear(self):
        self.pause()
        self.voice = self.tail = None
        if self.ambience:
            self.ambience.reset()

    def close(self):
        self.playing = False
        if self.device is not None:
            self.device.close()
            self.device = None
        self.voice = self.tail = None
