# Tiny Voca Fast — sound that is made and played in parts (the Android app's Streaming.kt and Resampler.kt). No NVDA imports.
# Copyright 2026. Licensed under the Apache License 2.0.
"""Voices whose sound is made in parts: their model.onnx plans the whole piece (a row of numbers for each frame) and
decoder.onnx turns any stretch of frames into sound, so a long sentence is heard as soon as its beginning is ready."""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from functools import lru_cache

import numpy as np

SAMPLE_RATE = 24000
HOP = 256  # samples in a frame
CONTEXT = 24  # frames the decoder is given on both sides of those that are kept
AFTER = 12  # frames made after the last sound: more than the trimming keeps
_FIRST, _SECOND, _LARGEST = 40, 80, 160  # frames in a part: the next ones are longer and longer
_EARLY = 3  # frames kept before the first word
_SHORT = 140  # a second and a half
_SONIC = 740  # samples Sonic keeps back until it is given more
_WANTED = SAMPLE_RATE // 10  # samples to begin with, so that the player does not run dry before the second part
_FADE = SAMPLE_RATE * 8 // 1000  # samples Fader keeps back
_MOST = 0.99


def first(stretch: float, mark: int) -> int:
	"""Frames of the first part: enough for _WANTED samples after the sound was sped up `stretch` times. `mark` is as in quiet()."""
	fast = stretch > 1.01
	samples = (_WANTED + _FADE) * (stretch if fast else 1.0) + (_SONIC if fast else 0)
	return max(_FIRST, mark + _EARLY + math.ceil(samples / HOP))


def quiet(mark: int) -> int:
	"""Frames to leave out at the start: nothing is said in the model's mark of the beginning, but some voices make noise there."""
	return max(0, mark - _EARLY)


def plan(frames: int, firstPart: int = _FIRST) -> list[int]:
	"""Where the parts of `frames` end. A word or two are one part."""
	if frames < _SHORT:
		return [frames]
	ends = []
	size = end = firstPart
	while end + CONTEXT + _FIRST // 2 < frames:
		ends.append(end)
		size = max(_SECOND, firstPart) if len(ends) == 1 else min(2 * size, max(_LARGEST, firstPart))
		end += size
	return [*ends, frames]


def wholeFrames(sound):
	"""`sound` with silence after it, up to the end of a frame, and at least as long as Vocos takes."""
	return np.pad(sound, (0, max(4, -(-sound.size // HOP)) * HOP - sound.size))


class Joiner:
	"""Joins the parts: the first samples of each are blended with what the part before made of the same moment."""
	_RISE = np.square(np.sin(np.pi / 2 * (np.arange(HOP) + 0.5) / HOP)).astype(np.float32)

	def __init__(self):
		self._tail = None

	def add(self, sound, left: int, start: int, end: int):
		"""`sound` is made from the frames from `left`; those from `start` to `end` are kept."""
		stop = min(sound.size, (end - left) * HOP)
		out = np.array(sound[(start - left) * HOP:stop], np.float32)
		if self._tail is not None:
			n = min(self._tail.size, out.size)
			out[:n] = out[:n] * self._RISE[:n] + self._tail[:n] * (1 - self._RISE[:n])
		self._tail = np.array(sound[stop:stop + HOP], np.float32)
		return out


class Trimmer:
	"""The trimming for a sound that comes in parts: silence is held back until it is known whether more follows."""

	def __init__(self, keepLead: float, keepTail: float = 0.08, threshold: float = 0.004):
		self._lead, self._tail, self._threshold = int(keepLead * SAMPLE_RATE), int(keepTail * SAMPLE_RATE), threshold
		self._held = np.zeros(0, np.float32)
		self._started = False
		self._loud = 0  # the last loud sample, counted from the first of what is held

	def add(self, part):
		both = np.concatenate([self._held, part])
		loud = np.flatnonzero(np.abs(both) > self._threshold)
		if not self._started:
			if not loud.size:
				self._held = both[max(0, both.size - self._lead):]
				return both[:0]
			self._started = True
			cut = max(0, int(loud[0]) - self._lead)
			both, loud = both[cut:], loud - cut
		if loud.size:
			self._loud = int(loud[-1])
		end = max(0, min(both.size, self._loud + self._tail))
		self._held = both[end:]
		self._loud -= end
		return both[:end]


class Fader:
	"""The fades at the ends for a sound that comes in parts: the last milliseconds are held back."""

	def __init__(self):
		self._rise, self._fall = SAMPLE_RATE * 4 // 1000, _FADE
		self._held = np.zeros(0, np.float32)
		self._done = 0

	def add(self, part, last: bool):
		part = np.array(part, np.float32)
		n = min(part.size, max(0, self._rise - self._done))
		part[:n] *= np.arange(self._done, self._done + n, dtype=np.float32) / self._rise
		self._done += part.size
		both = np.concatenate([self._held, part])
		if last:
			n = min(both.size, self._fall)
			if n:
				both[both.size - n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32) if n > 1 else 1.0
			return both
		end = max(0, both.size - self._fall)
		self._held = both[end:]
		return both[:end]


class Limiter:
	"""Keeps a sound that comes in parts below full scale, without a jump in loudness where they meet."""

	def __init__(self):
		self._ramp, self._gain = SAMPLE_RATE * 5 // 1000, 1.0

	def process(self, part):
		if not part.size:
			return part
		peak = float(np.max(np.abs(part)))
		following = _MOST / peak if peak * self._gain > _MOST else self._gain  # never louder again within the piece
		gains = np.full(part.size, following, np.float32)
		n = min(self._ramp, part.size)
		gains[:n] = self._gain + (following - self._gain) * np.arange(1, n + 1, dtype=np.float32) / self._ramp
		self._gain = float(gains[-1])
		return np.clip(part * gains, -_MOST, _MOST)


class Amplifier:
	"""Speech made louder than the model made it: `volume` times, with the moments that would pass full scale turned down over
	5 ms before them and let back over some 100 ms after them, so that nothing crackles."""
	_BLOCK = SAMPLE_RATE * 5 // 1000

	def __init__(self, volume: float):
		self._volume = volume
		self._held = None

	def process(self, part):
		if not part.size:
			return part
		blocks = -(-part.size // self._BLOCK)
		loud = np.pad(np.abs(part), (0, blocks * self._BLOCK - part.size)).reshape(blocks, self._BLOCK).max(axis=1) * self._volume
		need = np.minimum(1.0, _MOST / np.maximum(loud, 1e-9)).tolist()
		held = need[0] if self._held is None else self._held
		ends = [held]
		for b, now in enumerate(need):
			held = min(now, need[b + 1] if b + 1 < blocks else now, held + (1 - held) * 0.05)
			ends.append(held)
		self._held = held
		ends = np.array(ends, np.float32)
		ramp = np.arange(1, self._BLOCK + 1, dtype=np.float32) / self._BLOCK
		gains = (ends[:-1, None] + (ends[1:] - ends[:-1])[:, None] * ramp).reshape(-1)[:part.size]
		return np.clip(part * self._volume * gains, -_MOST, _MOST)


class Said:
	"""The sound of short phrases said lately: a screen reader says "button" all day long. Only in memory, the oldest given
	up first; `most` is its size in bytes."""

	def __init__(self, most: int = 12_000_000, longest: int = 240_000):
		self._most, self._longest, self._size = most, longest, 0
		self._sounds: OrderedDict[tuple, bytes] = OrderedDict()
		self._lock = threading.Lock()

	def get(self, key: tuple) -> bytes | None:
		with self._lock:
			sound = self._sounds.get(key)
			if sound is not None:
				self._sounds.move_to_end(key)
			return sound

	def put(self, key: tuple, sound: bytes) -> None:
		if not sound or len(sound) > self._longest:
			return
		with self._lock:
			self._size += len(sound) - len(self._sounds.pop(key, b""))
			self._sounds[key] = sound
			while self._size > self._most:
				self._size -= len(self._sounds.popitem(last=False)[1])

	def clear(self) -> None:
		with self._lock:
			self._sounds.clear()
			self._size = 0


# ---- sound played faster or slower, as a tape: its pitch changes with it ----

_PHASES = 1024


@lru_cache(maxsize=4)
def _filter(factor: float):
	cutoff = min(1.0, 1.0 / factor) * 0.95  # what is too high for the new rate is left out
	half = math.ceil(10 / cutoff)
	x = np.arange(2 * half) - half + 1 - np.arange(_PHASES + 1)[:, None] / _PHASES
	rows = np.where(np.abs(x) >= half, 0.0, 0.5 + 0.5 * np.cos(np.pi * x / half)) * np.sinc(cutoff * x)
	return half, (rows / rows.sum(axis=1, keepdims=True)).astype(np.float32)


def faster(wave, factor: float):
	"""`wave` as it sounds `factor` times as fast."""
	if factor == 1.0 or not wave.size:
		return wave
	half, rows = _filter(round(factor, 6))
	count = int(wave.size / factor)
	padded = np.pad(np.asarray(wave, np.float32), (half, half + 1))
	if factor == int(factor):  # every sample falls on one of the old ones
		return np.convolve(padded, rows[0][::-1], "valid")[1:][::int(factor)][:count]
	out = np.empty(count, np.float32)
	windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * half)
	for start in range(0, count, 1 << 16):
		at = np.arange(start, min(count, start + (1 << 16))) * factor
		begin = np.floor(at).astype(np.int64)
		out[start:start + at.size] = np.einsum("ij,ij->i", windows[begin + 1], rows[((at - begin) * _PHASES + 0.5).astype(np.int64)])
	return out
