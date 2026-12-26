# Tiny Voca Fast — on Windows: where phonemizer puts its copies of eSpeak NG. No NVDA imports.
"""eSpeak NG keeps its state in global variables, so phonemizer loads a copy of the library for each voice, from a temporary
folder. Windows does not let a loaded library be deleted, so copies of a session that ended suddenly would stay for ever:
all are kept in one folder, and at the next start those no longer in use are removed."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

FOLDER = Path(tempfile.gettempdir()) / "tinyVocaFast-espeak"


def setup() -> None:
	import phonemizer.backend.espeak.api as api
	if api.tempfile is not tempfile:
		return
	shutil.rmtree(FOLDER, ignore_errors=True)  # a library that a running program has loaded stays

	def mkdtemp():
		FOLDER.mkdir(parents=True, exist_ok=True)
		return tempfile.mkdtemp(dir=FOLDER)

	api.tempfile = SimpleNamespace(mkdtemp=mkdtemp)
