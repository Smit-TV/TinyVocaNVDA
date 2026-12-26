"""Ways to speed finished speech up without changing its pitch. The libraries live in lib/native;
a library that does not load leaves its method out, and speech falls back to the model."""

from __future__ import annotations

import ctypes
import re
import threading

import numpy as np

from .engine import LIB_DIR, SAMPLE_RATE, WINDOWS, stretch

NATIVE = LIB_DIR / "native"
_lock = threading.Lock()


def _load(name: str, globalSymbols: bool = False):
	if WINDOWS:  # only the add-on's own: "sonic" of another program may be anything
		try:
			return ctypes.CDLL(str(NATIVE / f"{re.match('lib([a-z]+)', name)[1]}.dll"))
		except OSError:
			return None
	mode = ctypes.RTLD_GLOBAL if globalSymbols else ctypes.DEFAULT_MODE
	for path in (str(NATIVE / name), name):
		try:
			return ctypes.CDLL(path, mode=mode)
		except OSError:
			continue
	return None


class _Sonic:
	def __init__(self):
		lib = _load("libsonic.so.0")
		if lib is None:
			raise OSError("libsonic")
		vp = ctypes.c_void_p
		lib.sonicCreateStream.restype = vp
		lib.sonicCreateStream.argtypes = [ctypes.c_int, ctypes.c_int]
		lib.sonicDestroyStream.restype = None
		lib.sonicDestroyStream.argtypes = [vp]
		lib.sonicSetSpeed.restype = None
		lib.sonicSetSpeed.argtypes = [vp, ctypes.c_float]
		lib.sonicWriteFloatToStream.restype = ctypes.c_int
		lib.sonicWriteFloatToStream.argtypes = [vp, vp, ctypes.c_int]
		lib.sonicFlushStream.restype = ctypes.c_int
		lib.sonicFlushStream.argtypes = [vp]
		lib.sonicSamplesAvailable.restype = ctypes.c_int
		lib.sonicSamplesAvailable.argtypes = [vp]
		lib.sonicReadFloatFromStream.restype = ctypes.c_int
		lib.sonicReadFloatFromStream.argtypes = [vp, vp, ctypes.c_int]
		self._lib = lib

	def open(self, speed: float):
		stream = self._lib.sonicCreateStream(SAMPLE_RATE, 1)
		if not stream:
			raise MemoryError("libsonic")
		self._lib.sonicSetSpeed(stream, speed)
		return stream

	def push(self, stream, wave, last: bool):
		lib = self._lib
		if wave.size:
			# Sonic stores 16-bit integers and does not clip: a peak over full scale would wrap around.
			data = np.ascontiguousarray(np.clip(wave, -0.98, 0.98), dtype=np.float32)
			if not lib.sonicWriteFloatToStream(stream, data.ctypes.data, data.size):
				raise MemoryError("libsonic")
		if last:
			lib.sonicFlushStream(stream)
		count = lib.sonicSamplesAvailable(stream)
		out = np.empty(count, dtype=np.float32)
		read = lib.sonicReadFloatFromStream(stream, out.ctypes.data, count) if count else 0
		return out[:read]

	def close(self, stream) -> None:
		self._lib.sonicDestroyStream(stream)

	def __call__(self, wave, speed: float):
		stream = self.open(speed)
		try:
			return self.push(stream, wave, True)
		finally:
			self.close(stream)


class _RubberBand:
	FINER = 0x20000000
	THREADING_NEVER = 0x00010000
	#: Rubber Band refuses more than 524288 samples at once, about 22 seconds.
	BLOCK = 262144

	def __init__(self, finer: bool):
		# Its own dependencies first, so the loader finds them without a search path.
		if not WINDOWS:  # there it needs none
			for dependency in ("libfftw3.so.3", "libsamplerate.so.0"):
				_load(dependency, globalSymbols=True)
		lib = _load("librubberband.so.3")
		if lib is None:
			raise OSError("librubberband")
		vp = ctypes.c_void_p
		floats = ctypes.POINTER(ctypes.c_float)
		channels = ctypes.POINTER(floats)
		lib.rubberband_new.restype = vp
		lib.rubberband_new.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_int, ctypes.c_double, ctypes.c_double]
		lib.rubberband_delete.restype = None
		lib.rubberband_delete.argtypes = [vp]
		lib.rubberband_set_expected_input_duration.argtypes = [vp, ctypes.c_uint]
		lib.rubberband_set_max_process_size.argtypes = [vp, ctypes.c_uint]
		lib.rubberband_study.argtypes = [vp, channels, ctypes.c_uint, ctypes.c_int]
		lib.rubberband_process.argtypes = [vp, channels, ctypes.c_uint, ctypes.c_int]
		lib.rubberband_available.restype = ctypes.c_int
		lib.rubberband_available.argtypes = [vp]
		lib.rubberband_retrieve.restype = ctypes.c_uint
		lib.rubberband_retrieve.argtypes = [vp, channels, ctypes.c_uint]
		self._lib = lib
		self._floats = floats
		self._options = self.THREADING_NEVER | (self.FINER if finer else 0)

	def __call__(self, wave, speed: float):
		lib = self._lib
		data = np.ascontiguousarray(wave, dtype=np.float32)
		state = lib.rubberband_new(SAMPLE_RATE, 1, self._options, 1.0 / speed, 1.0)
		if not state:
			return wave
		try:
			# Offline mode: the whole chunk is known, which gives the best quality and an exact length.
			lib.rubberband_set_expected_input_duration(state, data.size)
			lib.rubberband_set_max_process_size(state, min(data.size, self.BLOCK))
			blocks = [data[i:i + self.BLOCK] for i in range(0, data.size, self.BLOCK)]
			pointers = [(self._floats * 1)(b.ctypes.data_as(self._floats)) for b in blocks]
			for block, pointer in zip(blocks, pointers):
				lib.rubberband_study(state, pointer, block.size, block is blocks[-1])
			parts = []
			for block, pointer in zip(blocks, pointers):
				lib.rubberband_process(state, pointer, block.size, block is blocks[-1])
				while (count := lib.rubberband_available(state)) > 0:
					out = np.empty(count, dtype=np.float32)
					got = lib.rubberband_retrieve(state, (self._floats * 1)(out.ctypes.data_as(self._floats)), count)
					parts.append(out[:got])
			return np.concatenate(parts) if parts else data[:0]
		finally:
			lib.rubberband_delete(state)


#: id -> (name shown in Linda, share of the speed-up the model does itself before the audio is sped up)
METHODS = {
	"rubberband": ("Rubber Band, faster engine", 1.0),
	"rubberbandFiner": ("Rubber Band, finer engine", 1.0),
	"wsola": ("Smooth stretch (model up to 1.6x)", 1.6),
	"sonic": ("Sonic", 1.0),
	"model": ("Model only", None),
}
DEFAULT = "sonic"

_processors: dict[str, object] = {}
_failed: set[str] = set()


def _processor(method: str):
	with _lock:
		if method in _processors:
			return _processors[method]
		if method in _failed:
			return None
		try:
			if method == "sonic":
				processor = _Sonic()
			elif method in ("rubberband", "rubberbandFiner"):
				processor = _RubberBand(finer=method == "rubberbandFiner")
			elif method == "wsola":
				processor = stretch
			else:
				return None
		except OSError:
			_failed.add(method)
			return None
		_processors[method] = processor
		return processor


def available() -> list[str]:
	return [m for m in METHODS if m == "model" or _processor(m) is not None]


_LONGEST = 20.0  # seconds; some models stop at 31, and the memory a model needs grows with it
_TOKEN = 0.1  # seconds of speech at speed 1, at most


def split(method: str, speed: float, tokens: int = 1 << 20) -> tuple[float, float]:
	"""(model speed, audio speed-up) for `speed` overall and a phrase of `tokens`. Slower than normal is the model's too, as
	far as the phrase stays short enough for it; Sonic slows the sound down further."""
	least = min(1.0, tokens * _TOKEN / _LONGEST)
	if speed < least and _processor("sonic") is not None:
		return least, speed / least
	share = METHODS.get(method, (None, None))[1]
	if share is None or speed <= share or _processor(method) is None:
		return speed, 1.0
	return share, speed / share


def streams(method: str, speed: float) -> bool:
	"""Can sound be sped up while it is still being made? Rubber Band and the smooth stretch are given the whole of it."""
	if abs(speed - 1.0) <= 0.01:
		return True
	return (speed < 1.0 or method == "sonic") and _processor("sonic") is not None  # slowing down is always Sonic's


class Stream:
	"""Sonic for one sound that comes in parts."""

	def __init__(self, speed: float):
		self._sonic = _processor("sonic") if abs(speed - 1.0) > 0.01 else None
		self._stream = self._sonic.open(speed) if self._sonic else None

	def __enter__(self):
		return self

	def __exit__(self, *_error):
		if self._stream:
			self._sonic.close(self._stream)
			self._stream = None

	def push(self, wave, last: bool):
		return self._sonic.push(self._stream, wave, last) if self._stream else wave


def apply(method: str, wave, speed: float):
	if abs(speed - 1.0) <= 0.01 or wave.size < 64:
		return wave
	processor = _processor("sonic" if speed < 1.0 else method)
	return processor(wave, speed) if processor else wave
