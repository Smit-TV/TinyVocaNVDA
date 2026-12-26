# Tiny Voca Fast — the text front ends that are published in JavaScript: Korean, Japanese, Belarusian and one Chinese. No NVDA imports.
"""On Windows they run in a small library of the add-on, QuickJS with nothing but the language itself: no files, no network,
no programs (native-windows/tvfjs.c). On Linux they run in a helper process of their own: Node.js, started with its permission model on, so that it can read only the
scripts (data/js) and has no network and no programs; or gjs, where there is no Node.js. It takes a text and gives numbers."""

from __future__ import annotations

import atexit
import ctypes
import json
import select
import shutil
import subprocess
import sys
import threading

from .textprep import DATA_DIR

WINDOWS = sys.platform == "win32"

FRONTENDS = frozenset(("fork:ko", "fork:ja", "fork:be", "fork:zh_po"))
TIMEOUT = 20
_SCRIPTS = DATA_DIR / "js"
_lock = threading.Lock()
_process: subprocess.Popen | None = None


class Unavailable(Exception):
	pass


def _commands():
	node = shutil.which("node") or shutil.which("nodejs")
	if node:
		host = str(_SCRIPTS / "host-node.js")
		for permission in ("--permission", "--experimental-permission"):  # the second: Node.js 20 to 23
			yield [node, permission, f"--allow-fs-read={_SCRIPTS.resolve()}/*", host]
	gjs = shutil.which("gjs")
	if gjs:
		yield [gjs, str(_SCRIPTS / "host-gjs.js"), str(_SCRIPTS)]


def supported() -> bool:
	return WINDOWS and _library() is not None or next(_commands(), None) is not None


_loaded = None
_hosts: dict[str, int] = {}  # one for each language


def _library():
	global _loaded
	if _loaded is None:
		try:
			library = ctypes.CDLL(str(DATA_DIR.parent / "lib" / "native" / "tvfjs.dll"))
		except OSError:
			return None
		vp, text, size, ok = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_int)
		library.tvfjs_open.restype, library.tvfjs_open.argtypes = vp, []
		library.tvfjs_close.restype, library.tvfjs_close.argtypes = None, [vp]
		library.tvfjs_load.restype, library.tvfjs_load.argtypes = text, [vp, text, size, text, ok]
		library.tvfjs_read.restype, library.tvfjs_read.argtypes = text, [vp, text, text, size, ok]
		_loaded = library
	return _loaded


def _host(library, language: str) -> int:
	if language not in _hosts:
		host, ok = library.tvfjs_open(), ctypes.c_int(0)
		if not host:
			raise MemoryError("tvfjs")
		for name in (f"{language}/normalize.js", f"{language}/g2p.js", "tvf.js"):
			source = (_SCRIPTS / name).read_bytes()
			error = library.tvfjs_load(host, source, len(source), name.encode(), ctypes.byref(ok))
			if not ok.value:
				library.tvfjs_close(host)
				raise Unavailable(error.decode("utf-8", "replace"))
		_hosts[language] = host
	return _hosts[language]


def _runInLibrary(language: str, text: str) -> str:
	if f"fork:{language}" not in FRONTENDS:
		raise ValueError("language")
	with _lock:
		library, ok = _library(), ctypes.c_int(0)
		if library is None:
			raise Unavailable("lib/native/tvfjs.dll does not load")
		data = text.encode("utf-8", "replace")
		answer = library.tvfjs_read(_host(library, language), language.encode(), data, len(data), ctypes.byref(ok))
	if not ok.value:
		raise ValueError(answer.decode("utf-8", "replace"))
	return answer.decode("utf-8", "surrogatepass")


def _start() -> subprocess.Popen:
	for command in _commands():
		process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
			cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
		try:
			if _line(process) == b"ready\n":
				return process
		except Unavailable:
			pass
		_end(process)
	raise Unavailable("this voice needs Node.js (version 20 or later) or gjs")


def _line(process) -> bytes:
	data = b""
	while not data.endswith(b"\n"):
		if not select.select([process.stdout], [], [], TIMEOUT)[0]:
			raise Unavailable("the JavaScript helper does not answer")
		part = process.stdout.read1(65536)
		if not part:
			raise Unavailable("the JavaScript helper has ended")
		data += part
	return data


def _end(process) -> None:
	process.kill()
	process.wait()
	process.stdin.close()
	process.stdout.close()


def run(language: str, text: str) -> str:
	"""`text` as the model's inputs, in JSON (data/js/tvf.js)."""
	if WINDOWS:
		return _runInLibrary(language, text)
	global _process
	request = json.dumps([language, text]).encode() + b"\n"
	with _lock:
		for attempt in range(2):
			try:
				if _process is None:
					_process = _start()
				_process.stdin.write(request)
				_process.stdin.flush()
				answer = json.loads(_line(_process))
				break
			except (OSError, Unavailable):  # it may have been ended to free memory: started again once
				_close()
				if attempt:
					raise
	if "error" in answer:
		raise ValueError(answer["error"])
	return answer["result"]


def _close() -> None:
	global _process
	while _hosts:
		_loaded.tvfjs_close(_hosts.popitem()[1])
	if _process is not None:
		process, _process = _process, None
		try:
			_end(process)
		except OSError:
			pass


def close() -> None:
	with _lock:
		_close()


atexit.register(close)
