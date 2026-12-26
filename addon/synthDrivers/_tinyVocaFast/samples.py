# Tiny Voca Fast — the voices' samples: recordings to hear before a voice is downloaded. No NVDA imports.
"""They are on the project's GitHub (data/samples.json has the address, pinned to one commit, and each file's SHA-256, and
under "elsewhere" the address for voices of another repository),
downloaded when first played and kept in <configuration of Linda or NVDA>/tinyVocaFast/samples. Decoded with libsndfile: the system's on Linux, lib/native's on Windows."""

from __future__ import annotations

import ctypes
import ctypes.util
import hashlib
import json
import os
import sys
import urllib.request
from functools import lru_cache
from pathlib import Path

from . import voicestore
from .textprep import DATA_DIR


@lru_cache(maxsize=1)
def _index() -> dict:
	return json.loads((DATA_DIR / "samples.json").read_text(encoding="utf-8"))


def available(voiceId: str) -> bool:
	return voiceId in _index()["sha256"]


def file(voiceId: str) -> Path:
	wanted = _index()["sha256"][voiceId]
	path = voicestore.dataDir().parent / "samples" / f"{wanted}.ogg"
	if path.is_file():
		return path
	base = _index().get("elsewhere", {}).get(voiceId) or _index()["base"]
	request = urllib.request.Request(f"{base}{voiceId}.ogg", headers={"User-Agent": voicestore.USER_AGENT})
	with urllib.request.urlopen(request, timeout=20) as response:
		data = response.read(4 << 20)
	if hashlib.sha256(data).hexdigest() != wanted:
		raise voicestore.DownloadError("the sample does not match the catalog")
	path.parent.mkdir(parents=True, exist_ok=True)
	part = path.with_suffix(".part")
	part.write_bytes(data)
	os.replace(part, path)
	return path


class _Info(ctypes.Structure):
	_fields_ = [("frames", ctypes.c_int64), ("samplerate", ctypes.c_int), ("channels", ctypes.c_int), ("format", ctypes.c_int),
		("sections", ctypes.c_int), ("seekable", ctypes.c_int)]


def decode(path: Path) -> tuple[bytes, int, int]:
	"""(16-bit PCM, samples a second, channels)."""
	windows = sys.platform == "win32"
	library = ctypes.CDLL(str(Path(__file__).resolve().parents[2] / "lib/native/sndfile.dll") if windows
		else ctypes.util.find_library("sndfile") or "libsndfile.so.1")
	opened = library.sf_wchar_open if windows else library.sf_open  # Windows: any letters may be in the path
	opened.restype = ctypes.c_void_p
	opened.argtypes = [ctypes.c_wchar_p if windows else ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(_Info)]
	library.sf_readf_short.restype = ctypes.c_int64
	library.sf_readf_short.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int64]
	library.sf_close.argtypes = [ctypes.c_void_p]
	info = _Info()
	handle = opened(str(path) if windows else os.fsencode(path), 0x10, ctypes.byref(info))
	if not handle:
		raise OSError("the sample cannot be decoded")
	try:
		parts = []
		block = ctypes.create_string_buffer(8192 * 2 * info.channels)
		while (frames := library.sf_readf_short(handle, block, 8192)) > 0:
			parts.append(block.raw[:frames * 2 * info.channels])
		return b"".join(parts), info.samplerate, info.channels
	finally:
		library.sf_close(handle)
