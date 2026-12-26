# Tiny Voca Fast — finding voices (the Android app's VoiceSearch.kt). No NVDA imports.
# Copyright 2026. Licensed under the Apache License 2.0.
"""Finds voice packages by the names of the voices and languages. Each word of the query has to begin a word of the same speaker
("male" does not find "female"), without regard to capitals and accents."""

from __future__ import annotations

import re
import unicodedata

GENDERS = ("male", "female", "neutral", "unknown")
_ACCENTS = re.compile("[\u0300-\u036f\u064b-\u0652\u0670]")
_ALIKE = str.maketrans("łıøđ", "liod")


def _gender(value: str) -> str:
	return value if value in GENDERS else "unknown"


def _plain(text: str) -> str:
	return " ".join(_ACCENTS.sub("", unicodedata.normalize("NFKD", text).lower()).translate(_ALIKE).split())


def _begins(text: str, word: str) -> bool:
	"""Chinese and Japanese have no spaces: there a word may be found anywhere."""
	anywhere = "\u3040" <= word[0] <= "\u30ff" or unicodedata.name(word[0], "").startswith("CJK ")
	at = text.find(word)
	while at >= 0:
		if anywhere or at == 0 or not text[at - 1].isalnum():
			return True
		at = text.find(word, at + 1)
	return False


class VoiceSearch:
	def __init__(self, packages: dict, namesOf):
		"""`namesOf(locale)`: the names of a language that may be typed for it."""
		self._entries = []  # (package id, language, locale, [(gender, text to search) of each voice])
		for packageId, package in packages.items():
			if package.get("hidden") or not package.get("voices"):
				continue
			locale = package.get("locale") or package["language"]
			shared = " ".join([package["name"], locale, *namesOf(locale)])
			self._entries.append((packageId, package["language"], locale,
				[(_gender(v[2]), _plain(f"{shared} {v[1]}")) for v in package["voices"]]))
		found = {gender for entry in self._entries for gender, _text in entry[3]}
		self.genders = [gender for gender in GENDERS if gender in found]
		self.locales = {}  # language -> its locales
		for _id, language, locale, _speakers in self._entries:
			self.locales.setdefault(language, set()).update([locale] if "-" in locale else [])  # an imported voice may have no region

	def find(self, query: str = "", language: str = "", gender: str = "", installed=None) -> dict[str, list[int]]:
		"""The packages with a voice that fits, each with the places of such voices in it. `language`: "es" or, of one region,
		"es-MX"; `installed`: the ids to look among, None: all."""
		words = _plain(query).split()
		found = {}
		for packageId, its, locale, speakers in self._entries:
			if language not in ("", its, locale) or installed is not None and packageId not in installed:
				continue
			fits = [i for i, (sex, text) in enumerate(speakers) if gender in ("", sex) and all(_begins(text, word) for word in words)]
			if fits:
				found[packageId] = fits
		return found
