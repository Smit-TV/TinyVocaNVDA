# Tiny Voca Fast — the settings of the "Tiny Voca Fast" category of Linda's settings.
"""Options: what they are and their defaults (those of the Android app), kept in the [tinyVocaFast] section of Linda's
configuration. Only current(), save() and register() touch Linda."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textprep import DEFAULT_SPLIT_SYMBOLS

SECTION = "tinyVocaFast"
SPEC = {
	"voices": "string(default='')",  # "ru-F=120,100,95,0": volume, pitch, rate in percent, and if Vocos is used
	"scriptVoices": "string(default='')",  # "Kazakh=kk-F;Han=zh-F2"
	"onlyAssigned": "boolean(default=False)",
	"readEmoji": "boolean(default=True)",
	"mathReading": "boolean(default=True)",
	"countRepeats": "boolean(default=True)",
	"longNumbers": "boolean(default=True)",
	"expandAbbreviations": "boolean(default=False)",
	"splitSentences": "boolean(default=True)",
	"splitSymbols": f"string(default='{DEFAULT_SPLIT_SYMBOLS}')",
	"equalizer": "string(default='')",  # a preset of equalizer.py; empty: off
	"equalizerGains": "string(default='0 0 0 0 0')",  # dB, for the preset "custom"
	"dictionaryEnglish": "string(default='')",  # an id in data/dictionaries/index.json; empty: off
	"dictionaryEnglishFirst": "boolean(default=False)",
	"dictionaryRussian": "string(default='')",
	"dictionaryRussianFirst": "boolean(default=False)",
}


@dataclass(frozen=True)
class Tuning:
	"""What the user set for one voice: volume, pitch and rate in percent of what they are by themselves, and if Vocos makes its
	sound smoother."""
	volume: int = 100
	pitch: int = 100
	rate: int = 100
	vocos: bool = False

	def text(self) -> str:
		return f"{self.volume},{self.pitch},{self.rate},{int(self.vocos)}"


VOLUME, PITCH, RATE = (10, 200), (20, 150), (20, 200)  # the least and the most
_AS_IT_IS = Tuning()


@dataclass(frozen=True)
class Options:
	scriptVoices: dict = field(default_factory=dict)  # script -> voice id
	readEmoji: bool = True
	mathReading: bool = True
	longNumbers: bool = True
	expandAbbreviations: bool = False
	splitSentences: bool = True
	splitSymbols: str = DEFAULT_SPLIT_SYMBOLS
	equalizer: str = ""
	equalizerGains: tuple = (0, 0, 0, 0, 0)
	dictionaries: tuple = ()  # (language, dictionary id, before the built-in one)
	voices: dict = field(default_factory=dict)  # voice id -> Tuning, where the user changed it
	countRepeats: bool = True
	onlyAssigned: bool = False  # no voice is chosen automatically: only those the user chose read

	def tuning(self, voiceId: str) -> Tuning:
		return self.voices.get(voiceId, _AS_IT_IS)


def register():
	import config
	config.conf.spec[SECTION] = SPEC


def parseVoices(text: str) -> dict:
	return dict(pair.split("=", 1) for pair in text.split(";") if "=" in pair)


def formatVoices(voices: dict) -> str:
	return ";".join(f"{script}={voice}" for script, voice in voices.items() if voice)


def parseTunings(text: str) -> dict:
	tunings = {}
	for voice, values in parseVoices(text).items():
		numbers = [int(n) if n.strip().isdecimal() else 100 for n in values.split(",")] + [100] * 3
		tunings[voice] = Tuning(*(max(least, min(most, n)) for n, (least, most) in zip(numbers, (VOLUME, PITCH, RATE))), values.split(",")[3:4] == ["1"])
	return tunings


def formatTunings(tunings: dict) -> str:
	return ";".join(f"{voice}={tuning.text()}" for voice, tuning in tunings.items() if tuning != _AS_IT_IS)


def parseSymbols(text: str) -> str:
	"""The symbols that end a sentence. Someone who writes "\\n" for a line break, which always ends one, does not mean the letter
	n: with it, every word that ends in n would be a sentence. Letters and digits are never such symbols."""
	return "".join(c for c in re.sub(r"\\[nrt]", "", text) if not c.isalnum() and not c.isspace())


def parseGains(text: str) -> tuple:
	gains = []
	for part in text.split():
		try:
			gains.append(max(-12, min(12, int(part))))
		except ValueError:
			gains.append(0)
	return tuple((gains + [0] * 5)[:5])


def current() -> Options:
	import config
	c = config.conf[SECTION]
	dictionaries = tuple((language, c[key], bool(c[key + "First"])) for language, key in
		(("en", "dictionaryEnglish"), ("ru", "dictionaryRussian")) if c[key])
	return Options(parseVoices(c["scriptVoices"]), c["readEmoji"], c["mathReading"], c["longNumbers"], c["expandAbbreviations"],
		c["splitSentences"], parseSymbols(c["splitSymbols"]), c["equalizer"], parseGains(c["equalizerGains"]), dictionaries,
		parseTunings(c["voices"]), c["countRepeats"], c["onlyAssigned"])


def save(values: dict) -> None:
	import config
	section = config.conf[SECTION]
	for key, value in values.items():
		if section[key] != value:
			section[key] = value
