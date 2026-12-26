# Tiny Voca Fast — a five-band equalizer for the finished audio (the Android app's Equalizer.kt). No NVDA imports.
"""Bands: a low shelf, three peaking filters and a high shelf (RBJ Audio EQ Cookbook biquads). The filters are applied
through the spectrum, which gives the same sound as running them sample by sample and is much faster in numpy."""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

BANDS = (120, 400, 1200, 3500, 8000)
MAX_DB = 12
PRESETS = {
	"clarity": (-3, -1, 1, 4, 3), "warm": (4, 2, 0, -1, -3), "bass": (6, 3, 0, 0, 0), "treble": (0, 0, 0, 3, 6),
	"speaker": (-6, -2, 2, 3, 1), "headphones": (2, 0, -1, 1, 2), "custom": None,
}


def gains(preset: str, custom: tuple) -> tuple | None:
	"""The bands' gains in dB, or None when there is nothing to do."""
	if preset not in PRESETS:
		return None
	chosen = PRESETS[preset] or custom
	return tuple(chosen) if any(chosen) else None


def _biquad(band: int, gain: float, rate: int):
	a = 10 ** (gain / 40)
	w = 2 * math.pi * BANDS[band] / rate
	cw = math.cos(w)
	peak = 0 < band < len(BANDS) - 1
	alpha = math.sin(w) / (2 * (1.0 if peak else 0.707))
	if peak:
		return (1 + alpha * a, -2 * cw, 1 - alpha * a), (1 + alpha / a, -2 * cw, 1 - alpha / a)
	s = 2 * math.sqrt(a) * alpha
	k = 1 if band == 0 else -1  # the high shelf is the low one mirrored
	return ((a * ((a + 1) - k * (a - 1) * cw + s), k * 2 * a * ((a - 1) - k * (a + 1) * cw), a * ((a + 1) - k * (a - 1) * cw - s)),
		((a + 1) + k * (a - 1) * cw + s, -k * 2 * ((a - 1) + k * (a + 1) * cw), (a + 1) + k * (a - 1) * cw - s))


@lru_cache(maxsize=16)
def _response(gainsDb: tuple, size: int, rate: int):
	z = np.exp(-2j * np.pi * np.fft.rfftfreq(size))
	total = np.ones(z.size, np.complex128)
	for band, gain in enumerate(gainsDb):
		if gain:
			b, a = _biquad(band, gain, rate)
			total *= (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
	return total.astype(np.complex64)


_RING = 4096  # samples in which the filters ring out


def _filtered(wave, gainsDb: tuple, rate: int):
	size = 1 << (wave.size + _RING - 1).bit_length()
	return np.fft.irfft(np.fft.rfft(wave, size) * _response(gainsDb, size, rate), size)[:wave.size + _RING].astype(np.float32)


def apply(wave, gainsDb: tuple, rate: int):
	return _filtered(wave, gainsDb, rate)[:wave.size] if wave.size else wave


class Chain:
	"""The filters for one sound that comes in parts: what rings on after a part is added to the next."""

	def __init__(self, gainsDb: tuple, rate: int):
		self._gains, self._rate = gainsDb, rate
		self._rest = np.zeros(_RING, np.float32)

	def process(self, part):
		if not part.size:
			return part
		out = _filtered(part, self._gains, self._rate)
		out[:_RING] += self._rest
		self._rest = out[part.size:].copy()
		return out[:part.size]
