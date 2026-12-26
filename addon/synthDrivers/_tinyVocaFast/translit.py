# Tiny Voca Fast — words written in another alphabet by their sound, with the system's ICU library. No NVDA imports.
"""For a voice whose front end has no sounds for Latin words, when no voice for them is installed. Without ICU
the word stays as it is."""

from __future__ import annotations

import ctypes
import ctypes.util
import re
import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def _library():
	if sys.platform == "win32":  # part of Windows 10 and later
		found = [("icu.dll", ""), ("icuin.dll", "")]
	else:
		name = ctypes.util.find_library("icui18n")
		version = re.search(r"\.so\.(\d+)", name or "")
		found = [(name, f"_{version.group(1)}")] if version else []
	for name, suffix in found:
		try:
			library = ctypes.CDLL(name)
			opened, run = getattr(library, f"utrans_openU{suffix}"), getattr(library, f"utrans_transUChars{suffix}")
			break
		except (OSError, AttributeError):
			continue
	else:
		return None
	vp, i32 = ctypes.c_void_p, ctypes.c_int32
	opened.restype, opened.argtypes = vp, [vp, i32, ctypes.c_int, vp, i32, vp, ctypes.POINTER(ctypes.c_int)]
	run.restype, run.argtypes = None, [vp, vp, ctypes.POINTER(i32), i32, i32, ctypes.POINTER(i32), ctypes.POINTER(ctypes.c_int)]
	return opened, run


@lru_cache(maxsize=32)
def _transliterator(identifier: str):
	library = _library()
	if library is None:
		return None
	data = identifier.encode("utf-16-le")
	error = ctypes.c_int(0)
	handle = library[0](data, len(data) // 2, 0, None, 0, None, ctypes.byref(error))
	return handle if error.value <= 0 else None  # kept for good: there are at most a few


def into(word: str, script: str | None) -> str:
	target = {"Kazakh": "Cyrillic", "Kana": "Katakana"}.get(script, script)
	base = "Any-Latin; Latin-ASCII; Lower"
	handle = (target and target != "Latin" and _transliterator(f"{base}; Latin-{target}")) or _transliterator(base)
	if not handle:
		return word
	data = word.encode("utf-16-le")
	size = len(data) // 2
	capacity = size * 8 + 32
	buffer = ctypes.create_string_buffer(data, capacity * 2)
	length, limit, error = ctypes.c_int32(size), ctypes.c_int32(size), ctypes.c_int(0)
	_library()[1](handle, buffer, ctypes.byref(length), capacity, 0, ctypes.byref(limit), ctypes.byref(error))
	if error.value > 0:
		return word
	return buffer.raw[:length.value * 2].decode("utf-16-le", "replace")
