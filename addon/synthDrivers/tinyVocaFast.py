# Tiny Voca Fast — synthesizer driver for Linda on Linux and NVDA on Windows.
# Copyright 2026. Licensed under the Apache License 2.0.
"""tiny-voca voices in 45 languages, synthesized in-process with ONNX Runtime."""

from __future__ import annotations

import queue
import threading
from collections import OrderedDict
from contextlib import suppress
from dataclasses import replace

import addonHandler
import config
import languageHandler
import nvwave
from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting
from autoSettingsUtils.utils import StringParameterInfo
from logHandler import log
from speech.commands import (BreakCommand, CharacterModeCommand, IndexCommand, LangChangeCommand, PitchCommand,
	RateCommand, VolumeCommand)
from synthDriverHandler import SynthDriver as BaseSynthDriver
from synthDriverHandler import VoiceInfo, synthDoneSpeaking, synthIndexReached

from ._tinyVocaFast import options as optionsModule

addonHandler.initTranslation()
optionsModule.register()

MAX_SPEED = 3.0  # at rate 100
MAX_BOOSTED_SPEED = 6.0
PITCH_SPAN = 0.35
AUTO = "auto"  # log-F0 at pitch 0/100, about ±6 semitones


def _languageVoice(code):
	name = languageHandler.getLanguageDescription(code) or {"en": "English", "ru": "Russian"}[code]
	return _("{language} voice").format(language=name)


def _scriptId(script):
	"""The name of the setting for the voice of a writing system."""
	return "voice" + script.replace(" ", "")


def _engine():
	from ._tinyVocaFast import engine
	return engine


class _Job:
	__slots__ = ("generation", "items", "options")

	def __init__(self, generation, items, options):
		self.generation = generation
		self.items = items
		self.options = options


class SynthDriver(BaseSynthDriver):
	name = "tinyVocaFast"
	description = "Tiny Voca Fast"

	supportedSettings = (
		BaseSynthDriver.VoiceSetting(),
		BaseSynthDriver.RateSetting(),
		BaseSynthDriver.RateBoostSetting(),
		BaseSynthDriver.PitchSetting(),
		BaseSynthDriver.InflectionSetting(),
		BaseSynthDriver.VolumeSetting(),
		DriverSetting(
			"englishVoice",
			"&" + _languageVoice("en"),
			availableInSettingsRing=False,
			displayName=_languageVoice("en"),
			defaultVal=AUTO,
		),
		DriverSetting(
			"russianVoice",
			_languageVoice("ru"),
			availableInSettingsRing=False,
			displayName=_languageVoice("ru"),
			defaultVal=AUTO,
		),
		DriverSetting(
			"speedMethod",
			_("&Speed-up method"),
			availableInSettingsRing=True,
			displayName=_("Speed-up method"),
			defaultVal="sonic",
		),
		BooleanDriverSetting(
			"autoScript",
			_("Read each &alphabet with its own voice"),
			availableInSettingsRing=True,
			displayName=_("Read each alphabet with its own voice"),
			defaultVal=True,
		),
	)
	supportedCommands = {
		IndexCommand, CharacterModeCommand, LangChangeCommand, BreakCommand,
		PitchCommand, RateCommand, VolumeCommand,
	}
	supportedNotifications = {synthIndexReached, synthDoneSpeaking}

	@classmethod
	def check(cls):
		try:
			return bool(_engine().availableVoices())
		except Exception:
			log.error("Tiny Voca Fast: engine unavailable", exc_info=True)
			return False

	def __init__(self):
		super().__init__()
		E = _engine()
		E.refresh()
		self._E = E
		self._voices = E.availableVoices()
		if not self._voices:
			# Linda only asks check() when listing synthesizers; a saved choice loads the driver directly.
			raise RuntimeError("Tiny Voca Fast has no voices installed: Tools menu, Tiny Voca voice manager")
		self._voiceId = self._voices[0].id
		self._pendingScripts: dict[str, str] = {}  # writing system -> voice, changed in the settings window but not saved yet
		self.supportedSettings = self._settingsWithScripts()
		self._preferred: dict[str, str] = {}
		# Voice per language picked in the settings; AUTO means "same gender as the selected voice".
		self._chosen: dict[str, str] = {"en": AUTO, "ru": AUTO}
		self._rate = 50
		self._rateBoost = False
		self._pitch = 50
		self._inflection = 50
		self._volume = 100
		self._autoScript = True
		from ._tinyVocaFast import speedup
		self._speedup = speedup
		self._methods = speedup.available()
		self._speedMethod = speedup.DEFAULT if speedup.DEFAULT in self._methods else "model"
		self._engineObj = E.Engine()
		from ._tinyVocaFast import reader
		self._reader = reader.Reader(self._engineObj, self._problem)
		self._Manner, self._usableOf, self._voiceOf = reader.Manner, reader.usable, reader.voiceFor
		self._player = nvwave.WavePlayer(
			channels=1, samplesPerSec=E.SAMPLE_RATE, bitsPerSample=16,
			outputDevice=config.conf["audio"]["outputDevice"],
		)
		self._generation = 0
		self._genLock = threading.Lock()
		self._queue: queue.Queue = queue.Queue()
		self._worker = threading.Thread(target=self._work, name="TinyVocaFast", daemon=True)
		self._worker.start()
		self._warmed: set[str] = set()
		self._warmUp(self._E.VOICES_BY_ID[self._voiceId])
		self._hookFormulas()

	@staticmethod
	def _problem(message):
		log.warning(f"Tiny Voca Fast: {message}", exc_info=True)

	def terminate(self):
		self._unhookFormulas()
		self.cancel()
		self._queue.put(None)
		self._worker.join(timeout=2)
		self._player.close()
		self._player = None
		self._engineObj.forget()
		from ._tinyVocaFast import jsfront
		jsfront.close()
		super().terminate()

	# ---- formulas ----
	# Linda puts words for signs ("x^2" becomes "x caret 2") before the text reaches a synthesizer, so formulas are
	# read a step earlier. Not with filter_speechSequence: speech history and braille must keep the text as written.

	def _hookFormulas(self):
		self._processText = None
		try:
			from speech import speech
			original = speech.processText
		except (ImportError, AttributeError):
			return

		def processText(locale, text, *args, **kwargs):
			repeats = None
			with suppress(Exception):
				text, repeats = self._countRepeats(text, locale, *args, **kwargs)
			with suppress(Exception):
				text = self._formulas(text, locale)
			text = original(locale, text, *args, **kwargs)
			return repeats.words(text) if repeats else text

		speech.processText = processText
		self._processText = (speech, processText, original)

	def _unhookFormulas(self):
		if self._processText:
			speech, ours, original = self._processText
			if speech.processText is ours:
				speech.processText = original
			self._processText = None

	def _countRepeats(self, text, locale, symbolLevel, *args, **kwargs):
		"""(`text` with marks for its rows of signs and emoji, the rows or None). Linda herself counts from four signs on and no
		emoji; here three signs or two emoji are enough. The signs have her names, and only those are said that she says."""
		from ._tinyVocaFast import repeats as module, textprep
		if len(text) < 2 or self._processText is None or not (module.hasRow(text) or textprep.mayHaveEmoji(text)) \
				or not optionsModule.current().countRepeats:
			return text, None
		import characterProcessing
		import speechDictHandler

		def spoken(what):
			return " ".join(characterProcessing.processSpeechSymbols(locale, what, symbolLevel).split())

		def signName(sign, row):
			if speechDictHandler.processText(row) != row:  # the user has words for it
				return None
			said = spoken(sign * 4)
			return said[2:] if said.startswith("4 ") else None

		def emojiName(emoji):
			said = spoken(emoji).replace("\ufe0f", "").strip()
			return said if any(c.isalnum() for c in said) and speechDictHandler.processText(emoji) == emoji else None

		repeats = module.Repeats()
		main = self._E.VOICES_BY_ID[self._voiceId]
		# where Linda has no name for an emoji, the voice's own preparation counts it
		return textprep.emoji(repeats.signs(text, signName), main.language, True, repeats, emojiName), repeats

	def _formulas(self, text, locale):
		if len(text) < 2 or text.isalpha() or self._processText is None:
			return text
		main = self._E.VOICES_BY_ID[self._voiceId]
		if (locale or "").split("_")[0] not in ("", "en", main.language):
			return text
		options = self._options()
		voices = self._usable(options)
		return self._reader.formulas(text, main, options, voices, self._pairing(main, voices), self._autoScript)

	def _usable(self, options):
		"""The voices that may read: all, or only those the user chose."""
		return self._usableOf(self._voices, options, self._voiceId, self._chosen["en"], self._chosen["ru"])

	def _pairing(self, selected, voices):
		return lambda language: self._E.pairedVoice(selected, language, self._preferred, self._chosen, voices)

	# ---- the voice of each writing system ----
	# Kept with the add-on's own settings, where the voice manager and the "Tiny Voca Fast" category change them too.

	def _settingsWithScripts(self):
		"""The settings, with a list for each writing system that an installed voice reads."""
		from ._tinyVocaFast import textprep, voicestore
		installed = {v.language for v in self._voices}
		named = {"Latin": _("Latin"), "Cyrillic": _("Cyrillic")}
		lists = []
		for script, language in voicestore.scriptLanguages().items():
			if installed.intersection(textprep.SCRIPT_LANGUAGES[script]):
				name = named.get(script) or languageHandler.getLanguageDescription(language) or script
				# not in the settings ring: there may be over twenty of them
				lists.append(DriverSetting(_scriptId(script), _("{script} voice").format(script=name), defaultVal=AUTO, useConfig=False))
		settings = list(type(self).supportedSettings)
		at = next(n for n, s in enumerate(settings) if getattr(s, "id", None) == "russianVoice") + 1
		return (*settings[:at], *lists, *settings[at:])

	def _options(self):
		"""The add-on's settings as they are now, with what is changed in the settings window but not saved yet."""
		options = optionsModule.current()
		if self._pendingScripts:
			options = replace(options, scriptVoices=self._scriptVoices(options))
		return options

	def _scriptVoices(self, options):
		return {script: voice for script, voice in {**options.scriptVoices, **self._pendingScripts}.items() if voice}

	def _voicesOf(self, script):
		from ._tinyVocaFast import textprep
		return [v for v in self._voices if v.language in textprep.SCRIPT_LANGUAGES[script]]

	def _getScriptVoice(self, script):
		chosen = self._options().scriptVoices.get(script)
		return chosen if any(v.id == chosen for v in self._voicesOf(script)) else AUTO

	def _setScriptVoice(self, script, value):
		if value == AUTO:
			self._pendingScripts[script] = ""
		elif any(v.id == value for v in self._voicesOf(script)):
			self._pendingScripts[script] = value
			from ._tinyVocaFast import textprep
			if textprep.LANGUAGE_SCRIPTS.get(self._E.VOICES_BY_ID[self._voiceId].language) == script:
				self.voice = value  # the selected voice reads its own writing system

	def _availableScriptVoices(self, script):
		return self._voiceList(self._voicesOf(script))

	def saveSettings(self):
		super().saveSettings()
		if self._pendingScripts:
			optionsModule.save({"scriptVoices": optionsModule.formatVoices(self._scriptVoices(optionsModule.current()))})
			self._pendingScripts = {}

	def loadSettings(self, onlyChanged=False):
		self._pendingScripts = {}
		super().loadSettings(onlyChanged)

	# ---- settings ----

	def _get_availableVoices(self):
		return OrderedDict((v.id, VoiceInfo(v.id, v.name, self._locale(v))) for v in self._voices)

	@staticmethod
	def _locale(voice):
		"""Linda has symbol names for pt_BR, pt_PT and zh_CN, not for "pt" and "zh"."""
		return voice.locale if voice.language in ("pt", "zh") and voice.locale else voice.language

	def _get_voice(self):
		return self._voiceId

	def _set_voice(self, value):
		voice = self._E.VOICES_BY_ID.get(value)
		if voice and voice in self._voices:
			self._voiceId = value
			self._preferred[voice.language] = value
			# The voice for its own language is the selected voice itself; keep the per-language list in step.
			self._chosen[voice.language] = value
			self._warmUp(voice)

	def _voiceList(self, voices):
		auto = _("Not assigned") if optionsModule.current().onlyAssigned else _("Automatic")
		return OrderedDict([(AUTO, StringParameterInfo(AUTO, auto))] + [(v.id, StringParameterInfo(v.id, v.name)) for v in voices])

	def _languageVoices(self, language):
		return self._voiceList([v for v in self._voices if v.language == language])

	def _setLanguageVoice(self, language, value):
		voice = self._E.VOICES_BY_ID.get(value)
		if value == AUTO:
			if self._E.VOICES_BY_ID[self._voiceId].language != language:
				self._chosen[language] = AUTO
			return
		if not voice or voice not in self._voices or voice.language != language:
			return
		self._chosen[language] = value
		self._preferred[language] = value
		if self._E.VOICES_BY_ID[self._voiceId].language == language:
			self._voiceId = value
		self._warmUp(self._E.VOICES_BY_ID[self._voiceId])

	def _get_availableEnglishvoices(self):
		return self._languageVoices("en")

	def _get_englishVoice(self):
		return self._chosen["en"]

	def _set_englishVoice(self, value):
		self._setLanguageVoice("en", value)

	def _get_availableRussianvoices(self):
		return self._languageVoices("ru")

	def _get_russianVoice(self):
		return self._chosen["ru"]

	def _set_russianVoice(self, value):
		self._setLanguageVoice("ru", value)

	def _warmUp(self, voice):
		"""Load the selected voice's model, and the one that reads the other alphabet, in the background."""
		E = self._E
		usable = self._usable(self._options())
		voices = [voice] + [E.pairedVoice(voice, language, self._preferred, self._chosen, usable) for language in ("en", "ru")]
		voices = [v for v in dict.fromkeys(voices) if v.model not in self._warmed]
		self._warmed.update(v.model for v in voices)
		if voices:
			threading.Thread(target=self._engineObj.warmUp, args=(voices, self._options()), name="TinyVocaFastWarmUp",
				daemon=True).start()

	def _get_rate(self):
		return self._rate

	def _set_rate(self, value):
		self._rate = value

	def _get_rateBoost(self):
		return self._rateBoost

	def _set_rateBoost(self, value):
		self._rateBoost = bool(value)

	def _get_pitch(self):
		return self._pitch

	def _set_pitch(self, value):
		self._pitch = value

	def _get_inflection(self):
		return self._inflection

	def _set_inflection(self, value):
		self._inflection = value

	def _get_volume(self):
		return self._volume

	def _set_volume(self, value):
		self._volume = value

	def _get_availableSpeedmethods(self):
		return OrderedDict(
			(m, StringParameterInfo(m, _(self._speedup.METHODS[m][0]))) for m in self._methods
		)

	def _get_speedMethod(self):
		return self._speedMethod

	def _set_speedMethod(self, value):
		if value in self._methods:
			self._speedMethod = value

	def _get_autoScript(self):
		return self._autoScript

	def _set_autoScript(self, value):
		self._autoScript = bool(value)

	@property
	def engine(self):
		return self._engineObj

	def manner(self):
		"""How Linda speaks now, for the voice manager's trials."""
		return self._mannerOf(self._rate, self._pitch, self._volume)

	def _mannerOf(self, rate, pitch, volume):
		return self._Manner(self._speedFor(rate), self._speedMethod, (pitch - 50) / 50 * PITCH_SPAN, self._inflection / 50, volume / 100)

	def _speedFor(self, rate):
		rate = max(0, min(100, rate))
		# 0 -> 0.5x, 50 -> 1x, 100 -> 3x. Rate boost doubles every step, as eSpeak's does (it triples):
		# 1x -> 2x, 3x -> 6x.
		speed = 0.5 * 2 ** (rate / 50) if rate < 50 else MAX_SPEED ** ((rate - 50) / 50)
		return speed * (MAX_BOOSTED_SPEED / MAX_SPEED if self._rateBoost else 1.0)

	# ---- speech ----

	def speak(self, speechSequence):
		with self._genLock:
			generation = self._generation
		self._queue.put(_Job(generation, list(speechSequence), self._options()))

	def cancel(self):
		with self._genLock:
			self._generation += 1
		try:
			while True:
				self._queue.get_nowait()
		except queue.Empty:
			pass
		self._engineObj.interrupt()
		if self._player:
			self._player.stop()

	def pause(self, switch):
		if self._player:
			self._player.pause(switch)

	def _current(self, generation):
		return generation == self._generation

	def _work(self):
		while True:
			job = self._queue.get()
			if job is None:
				return
			if not self._current(job.generation):
				continue
			try:
				self._speakJob(job)
			except Exception:
				log.error("Tiny Voca Fast: speech failed", exc_info=True)

	def _speakJob(self, job):
		E = self._E
		generation = job.generation
		cancelled = lambda: not self._current(generation)  # noqa: E731
		selected = E.VOICES_BY_ID[self._voiceId]
		voice = selected
		rate, pitch, volume = self._rate, self._pitch, self._volume
		autoScript = self._autoScript
		voices = self._usable(job.options)
		player = self._player
		characterMode = False
		for item in job.items:
			if cancelled():
				return
			if isinstance(item, str):
				if not item.strip():
					continue
				manner = self._mannerOf(rate, pitch, volume)
				for pcm in self._reader.read(item, voice, job.options, voices, self._pairing(voice, voices), manner,
						byScript=autoScript, characterMode=characterMode, isCancelled=cancelled):
					if cancelled():
						return
					player.feed(pcm)
			elif isinstance(item, IndexCommand):
				index = item.index
				player.feed(E.silence(1), onDone=lambda index=index: self._onIndex(generation, index))
			elif isinstance(item, BreakCommand):
				player.feed(E.silence(item.time))
			elif isinstance(item, LangChangeCommand):
				voice = self._voiceOf(selected, item.lang or "", job.options, voices, self._pairing(selected, voices))
			elif isinstance(item, PitchCommand):
				pitch = item.newValue
			elif isinstance(item, RateCommand):
				rate = item.newValue
			elif isinstance(item, VolumeCommand):
				volume = item.newValue
			elif isinstance(item, CharacterModeCommand):
				characterMode = bool(item.state)
		if cancelled():
			return
		player.idle()
		if not cancelled():
			synthDoneSpeaking.notify(synth=self)

	def _onIndex(self, generation, index):
		if self._current(generation):
			synthIndexReached.notify(synth=self, index=index)


def _addScriptVoices():
	"""Attributes "voiceLatin" and "availableVoicelatins", as the settings window asks for them, and so on for each writing system."""
	from ._tinyVocaFast.textprep import SCRIPT_LANGUAGES
	for script in SCRIPT_LANGUAGES:
		name = _scriptId(script)
		setattr(SynthDriver, name, property(lambda self, script=script: self._getScriptVoice(script),
			lambda self, value, script=script: self._setScriptVoice(script, value)))
		setattr(SynthDriver, f"available{name.capitalize()}s", property(lambda self, script=script: self._availableScriptVoices(script)))


_addScriptVoices()
