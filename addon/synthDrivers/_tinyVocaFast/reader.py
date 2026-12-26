# Tiny Voca Fast — what to say with which voice: the settings applied to a text (the Android app's Speech.kt). No NVDA imports.
# Copyright 2026. Licensed under the Apache License 2.0.
from __future__ import annotations

import math
from dataclasses import dataclass

from . import equalizer, textprep, translit
from .repeats import Repeats
from .engine import Engine, Voice, silence
from .textprep import LANGUAGE_SCRIPTS, SCRIPT_LANGUAGES


@dataclass(frozen=True)
class Manner:
	"""How to say it."""
	speed: float = 1.0
	method: str = "model"
	pitchShift: float = 0.0
	pitchRange: float = 1.0
	volume: float = 1.0


def usable(voices: list[Voice], options, *chosen: str) -> list[Voice]:
	"""Those that may read by themselves: all, or where the user wants only the voices they assigned, those of the writing
	systems and `chosen` (ids: the selected voice and the voices of the languages)."""
	if not options.onlyAssigned:
		return voices
	assigned = {*options.scriptVoices.values(), *chosen}
	return [v for v in voices if v.id in assigned]


def voiceFor(selected: Voice, locale: str, options, voices: list[Voice], paired) -> Voice:
	"""The voice for text marked as `locale` ("pt_BR"; Portuguese has voices of two countries) while `selected` is selected.
	`voices`: the usable ones. A voice chosen for the writing system wins where it speaks the language."""
	locale = locale.replace("-", "_").lower()
	language = locale.split("_")[0]
	if not language:
		return selected
	speaking = [v for v in voices if v.language == language]
	speaking = [v for v in speaking if "_" in locale and v.locale.lower() == locale] or speaking
	if selected in speaking:
		return selected
	script = LANGUAGE_SCRIPTS.get(language)
	wanted = options.scriptVoices.get(script)
	if speaking:
		voice = next((v for v in speaking if v.id == wanted), None) or paired(language)
		return voice if voice in speaking else next((v for v in speaking if v.gender == selected.gender), speaking[0])
	if options.onlyAssigned and LANGUAGE_SCRIPTS.get(selected.language) != script:
		# another assigned voice that reads this writing system, as the Japanese voice does for Chinese
		for other in SCRIPT_LANGUAGES.get(script, ()):
			if any(v.language == other for v in voices):
				return next((v for v in voices if v.id == wanted), None) or paired(other)
	return selected


class Reader:
	def __init__(self, engine: Engine, problem=lambda message: None):
		self._engine = engine
		self._problem = problem  # called while an exception is handled, or with a message alone

	def runs(self, text: str, main: Voice, options, voices: list[Voice], paired, byScript: bool = True) -> list[tuple[Voice, str]]:
		"""Which voice reads which part. `voices`: the installed ones; `paired(language)`: the one for a language while `main`
		is selected."""
		if not byScript:
			return [(main, text)]
		languages = {v.language for v in voices}
		own = LANGUAGE_SCRIPTS.get(main.language)
		# Japanese is written in kana and Chinese characters together: where there is kana, its voice reads both.
		# Without a Japanese voice the characters go to the Chinese one, and only the kana are left out.
		japanese = main.language == "ja" or "ja" in languages and not text.isascii() and any(textprep.scriptOf(c) == "Kana" for c in text)
		letter = text.strip().rstrip(".")
		if len(letter) == 1 and letter.isascii() and letter.isalpha() and "en" in languages and "Latin" not in options.scriptVoices \
				and own != "Latin" and main.language != "sr":  # Serbian is written in both alphabets
			return [(paired("en"), text)]  # an English voice names a Latin letter, also when a bilingual voice is selected
		found: dict = {}

		def pick(script):
			if script == "Han" and japanese:
				script = "Kana"
			if script is None or script == own:
				return main
			if script not in found:
				found[script] = choose(script)
			return found[script]

		def choose(script):
			wanted = options.scriptVoices.get(script)
			for v in voices:
				if v.id == wanted:
					return v
			if main.bilingual and script == "Latin":
				return main
			for language in SCRIPT_LANGUAGES.get(script, ()):
				if language in languages:
					return paired(language)
			return main

		# Kazakh shares its alphabet with Russian: told apart only when there is a Kazakh voice to read it.
		kazakh = main.language == "kk" if "kk" in languages else None
		# "і" is a letter of Belarusian and Ukrainian too: it means Kazakh only where neither reads the other Cyrillic text.
		sharesI = kazakh is False and pick("Cyrillic").language in ("be", "uk")
		return textprep.splitByScript(text, pick, kazakh, sharesI)

	def formulas(self, text: str, main: Voice, options, voices, paired, byScript: bool = True) -> str:
		"""`text` with its formulas in words where English voices read all of it. For the text as it is written, before the
		screen reader puts words for the signs: "x caret 2" is no formula any more."""
		if not options.mathReading or len(text) < 2 or all(c.isalpha() or c in " .,'’?" for c in text):
			return text
		if not all(self._engine.readsFormulas(v) for v, _ in self.runs(text, main, options, voices, paired, byScript)):
			return text
		return self._engine.formulas(text, main)

	def pieces(self, chunk: str, voice: Voice, options, first: bool, characterMode: bool) -> list[str]:
		"""What of `chunk` is said, in pieces that are spoken as soon as each is ready."""
		if len(chunk.strip()) == 1:
			name = textprep.symbolName(chunk.strip(), voice.language) if characterMode else None
			text = name or textprep.emoji(chunk, voice.language, options.readEmoji)
			return [text] if text.strip() else []
		text = textprep.expandAbbreviations(chunk) if options.expandAbbreviations else chunk
		text = self._engine.formulas(textprep.breakList(text), voice)
		reads = lambda more, less: self._engine.reads(more, less, voice)  # noqa: E731
		text = textprep.addresses(textprep.signedNames(text, voice.language), voice.language, reads)
		repeats = Repeats()
		text = textprep.emoji(text, voice.language, options.readEmoji, repeats if options.countRepeats else None)
		text = repeats.words(textprep.smallNumbers(text, reads).strip())
		if not options.longNumbers:
			text = textprep.digitByDigit(text)
		if not options.splitSentences:
			pieces = textprep.splitLines(text)
		else:
			pieces = textprep.splitSentences(text, options.splitSymbols)
			if first:
				pieces = textprep.splitFirstClause(pieces)
			if voice.language == "ar":
				pieces = textprep.splitArabic(pieces, first)
			elif first:
				pieces = textprep.splitLongStart(pieces)
		return [piece for piece in pieces if piece.strip()]

	def read(self, text: str, main: Voice, options, voices: list[Voice], paired, manner: Manner, *, byScript: bool = True,
			characterMode: bool = False, isCancelled=lambda: False):
		"""Yield `text` as PCM chunks."""
		text = textprep.plainLetters(text)
		self._engine.apply(options)
		eq = equalizer.gains(options.equalizer, options.equalizerGains)
		first = True
		for voice, written in self.runs(text, main, options, voices, paired, byScript):
			chunk = textprep.ownText(written, LANGUAGE_SCRIPTS.get(voice.language))
			for piece in self.pieces(chunk, voice, options, first, characterMode) if chunk.strip() else ():
				heard = False
				for reader in self._readers(piece, voice, main, voices):
					if heard or isCancelled():
						break
					# every voice speaks with the volume, pitch and rate the user gave it, on top of those asked for
					own = options.tuning(reader.id)
					speed = max(0.1, min(6.0, manner.speed * own.rate / 100))
					pause = silence(int(120 / max(1.0, speed)))  # as between sentences
					try:
						for pcm in self._engine.synthesize(self._readable(piece, reader), reader, speed=speed, method=manner.method,
								pitchShift=manner.pitchShift + math.log(own.pitch / 100), pitchRange=manner.pitchRange,
								volume=manner.volume * own.volume / 100, first=first, characterMode=characterMode,
								whole=not options.splitSentences, equalizer=eq, vocos=own.vocos, isCancelled=isCancelled):
							if not first and not heard:
								yield pause
							heard, first = True, False
							yield pcm
					except Exception:
						# One piece the front end cannot read must not silence the rest of the text.
						self._problem(f"{reader.model} could not read a piece of {len(piece)} characters")
				if isCancelled():
					return

	@staticmethod
	def _readers(piece: str, voice: Voice, main: Voice, voices: list[Voice]):
		"""The voice; and where words were asked for and none came, another one."""
		yield voice
		if any(c.isalnum() for c in piece):
			others = [v for v in voices if v.model != voice.model]
			other = next((v for v in others if v.language == voice.language), None) or (
				main if main.model != voice.model else next(iter(others), None))
			if other:
				yield other

	def _readable(self, text: str, voice: Voice) -> str:
		"""`text` as `voice` can read it. Words in Latin letters go to a voice of another alphabet when there is none for them,
		and some front ends leave such words out; those are written in the voice's own alphabet, by sound."""
		script = LANGUAGE_SCRIPTS.get(voice.language)
		if script == "Latin":
			return text
		foreign = textprep.foreignWords(text, script)
		if not foreign:
			return text
		return textprep.replaceWords(text, self._engine.unread(foreign, voice), lambda word: translit.into(word, script))


