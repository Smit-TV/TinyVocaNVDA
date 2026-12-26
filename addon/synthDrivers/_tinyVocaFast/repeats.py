# Tiny Voca Fast — signs and emoji in a row (the Android app's Repeats.kt). No NVDA imports.
# Copyright 2026. Licensed under the Apache License 2.0.
"""Signs and emoji that stand several times in a row, said once with their number: "5 backslash". While the rest of the text is
prepared, a mark (a character without a meaning of its own) stands in the place of each such row."""

from __future__ import annotations

import re
import unicodedata

#: two of a sign are often one ("//", "=="); of an emoji they are not
_ROW = re.compile(r"([^\w\s]|_)\1{2,}")
EMOJI = 2
_FIRST, _LAST = 0xE800, 0xEFFF
_MARKS = re.compile("[\ue800-\uefff]")
PAUSES = ".,!?;:…،؛؟۔།。！？、，；："


def hasRow(text: str) -> bool:
	return _ROW.search(text) is not None


class Repeats:
	def __init__(self):
		self._rows: list[tuple[str, str]] = []

	@property
	def full(self) -> bool:
		return len(self._rows) > _LAST - _FIRST

	def mark(self, count: int, name: str, pause: str = "") -> str:
		"""The mark for `count` times `name`; `pause`: the punctuation that is heard after it."""
		self._rows.append((f"{count} {name}", pause))
		return chr(_FIRST + len(self._rows) - 1)

	def signs(self, text: str, name) -> str:
		"""`text` with each row of a sign in it as a mark. `name(sign, row)`: what is said for the sign, or None where it is not said."""
		def row(m):
			sign = m[1]
			said = name(sign, m[0]) if unicodedata.category(sign)[0] in "SP" and not self.full else None
			return self.mark(len(m[0]), said, sign if sign in PAUSES else "") if said else m[0]

		return _ROW.sub(row, _MARKS.sub(" ", text))

	def words(self, text: str) -> str:
		"""`text` with the words in place of the marks. Commas keep the number apart from others: "12, 5 backslash, 34"."""
		if not self._rows:
			return text
		out = ""
		counted = False  # nothing but spaces came after a row
		for i, c in enumerate(text):
			at = ord(c) - _FIRST
			if 0 <= at < len(self._rows):
				said, pause = self._rows[at]
				last = out.rstrip()[-1:]
				if counted and last.isalnum() or last.isdigit():
					out = out.rstrip() + ", "
				elif last and not out[-1].isspace():
					out += " "
				out += said
				if pause and not text[i + 1:i + 2].isalnum():
					out += pause
				counted = True
				continue
			if counted and not c.isspace():
				if c.isdigit() and out.rstrip()[-1:].isalnum():
					out = out.rstrip() + ", "
				elif c.isalnum() and not out[-1].isspace():
					out += " "
				counted = False
			out += c
		return out
