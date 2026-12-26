# Tiny Voca Fast — speech engine (no NVDA imports, testable on its own).
# Copyright 2026. Licensed under the Apache License 2.0.
"""Text -> 16-bit PCM with the tiny-voca ONNX models.

Models are loaded once, in the screen reader's process, so a short phrase costs a few milliseconds.
The text front ends are the Android app's (lib/tvf): dizione for English, tiny-voca-ru for Russian, and
the model projects' own for the other languages. What is said with which voice is decided in reader.py.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import math
import shutil
import sys
import threading
import zlib
from collections import OrderedDict
from contextlib import contextmanager, suppress
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path

ADDON_ROOT = Path(__file__).resolve().parents[2]
LIB_DIR = ADDON_ROOT / "lib"
WINDOWS = sys.platform == "win32"
SAMPLE_RATE = 24000


def _preload(soname: str, short: str) -> None:
	"""Load a system C/C++ runtime library globally. onnxruntime needs libstdc++, eSpeak NG also
	libgcc_s. Linda's own Python (e.g. from nix) may not search /usr/lib, so they are loaded by full
	path before the libraries that need them. Copies already in the process (wxPython has some) are reused."""
	names = [soname]
	found = ctypes.util.find_library(short)
	if found:
		names.insert(0, found)
	for name in names:
		try:
			ctypes.CDLL(name, mode=ctypes.RTLD_GLOBAL)
			return
		except OSError:
			pass
	for directory in ("/usr/lib", "/usr/lib64", "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu",
			"/lib/x86_64-linux-gnu", "/run/current-system/sw/lib"):
		candidate = os.path.join(directory, soname)
		if os.path.exists(candidate):
			try:
				ctypes.CDLL(candidate, mode=ctypes.RTLD_GLOBAL)
				return
			except OSError:
				pass


def _preloadLibstdcxx() -> None:
	_preload("libstdc++.so.6", "stdc++")
	_preload("libgcc_s.so.1", "gcc_s")


def _setupImports() -> None:
	# Appended, not prepended: packages Linda already has (numpy) win, so one copy is loaded.
	if LIB_DIR.is_dir() and str(LIB_DIR) not in sys.path:
		sys.path.append(str(LIB_DIR))
	if WINDOWS:  # NVDA has no numpy; the copy for Windows is in a folder of its own, where Linda never finds it
		if str(LIB_DIR / "windows") not in sys.path:
			sys.path.append(str(LIB_DIR / "windows"))
		return
	try:
		import numpy  # noqa: F401  (loads its own libstdc++ in many builds)
	except ImportError:
		pass
	_preloadLibstdcxx()


_setupImports()
# where the Egyptian front end looks for it
os.environ["TVF_ESPEAK_ARZ_LIB"] = str(LIB_DIR / "native" / ("espeak-arz.dll" if WINDOWS else "libespeak-arz.so"))
import numpy as np  # noqa: E402
# ONNX Runtime reports its use to Microsoft unless this is set before it loads; disable_telemetry_events() alone does not stop it.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
import onnxruntime as ort  # noqa: E402
if WINDOWS:
	ort.disable_telemetry_events()
	from . import tempcopies  # noqa: E402
	tempcopies.setup()
from tvf import api, js  # noqa: E402

from . import jsfront, streaming  # noqa: E402
from .textprep import DATA_DIR  # noqa: E402

js.run = jsfront.run


def stretch(wave, speed: float, windowMs: float = 40.0, toleranceMs: float = 10.0):
	"""WSOLA: play `wave` `speed` times faster at the same pitch. Like Sonic it keeps whole stretches of
	the voice and drops others, but every joint is a Hann-window crossfade between two pieces whose
	waveforms were lined up first, so no joint can click. (The Sonic library clicked on these neural voices.)"""
	if speed <= 1.0 or wave.size < 16:
		return wave
	N = int(SAMPLE_RATE * windowMs / 1000)
	H = N // 2
	T = int(SAMPLE_RATE * toleranceMs / 1000)
	step = int(round(H * speed))
	window = np.hanning(N).astype(np.float32)
	x = np.concatenate([np.zeros(N, np.float32), np.asarray(wave, np.float32), np.zeros(N + T + step, np.float32)])
	out = np.zeros(int(x.size / speed) + 2 * N, np.float32)
	pos = written = 0
	natural = None
	while pos + N + T <= x.size and written + N <= out.size:
		if natural is None:
			best = pos
		else:
			low = max(0, pos - T)
			best = low + int(np.argmax(np.correlate(x[low:pos + T + N], natural, "valid")))
		out[written:written + N] += x[best:best + N] * window
		# What would have followed this piece in the original: the next piece should look like it.
		natural = x[best + H:best + H + N]
		pos += step
		written += H
	start = int(N / speed)
	return out[start:start + int(wave.size / speed)]


@dataclass(frozen=True)
class Voice:
	id: str
	name: str
	language: str  # ISO 639-1 code: "en", "ru", ...
	gender: str  # "female" or "male"
	model: str  # voice package id (key in MODELS)
	index: int  # voice input of the model
	gain: float = 1.0  # makes up for speech that is quieter than that of the other voices
	bilingual: bool = False  # reads Latin words itself, so mixed text is not split by alphabet
	locale: str = ""  # where the language of the code differs by country: "pt_BR", "zh_CN"


@dataclass(frozen=True)
class Package:
	id: str
	frontend: str
	model: str  # the package with the model: this one, but for the languages that share one
	pitch: float = 0.0  # added to the logarithm of the pitch, where the model's author says that its voice sounds right only so
	rate: int = SAMPLE_RATE  # samples a second of the model's sound
	streams: bool = False  # its sound is made in parts (streaming.py)
	vocodes: bool = False  # its sound is made by a second model, out of all that the first one gave
	takesVocos: bool = False


# Voices come from the catalog of downloadable packages (voicestore.py); a voice can be used once its
# package is installed.
MODELS: dict[str, Package] = {}
VOICES: tuple[Voice, ...] = ()
VOICES_BY_ID: dict[str, Voice] = {}


def refresh() -> None:
	"""Rebuild the voice tables from the catalog (after packages were installed or removed)."""
	global VOICES, VOICES_BY_ID
	from . import voicestore
	MODELS.clear()
	voices = []
	for packageId, package in voicestore.catalog().items():
		if "frontend" not in package:
			continue
		files = {f["dest"] for f in package["files"]}
		MODELS[packageId] = Package(packageId, package["frontend"], package.get("model") or packageId, float(package.get("pitch", 0.0)),
			int(package.get("rate", SAMPLE_RATE)), voicestore.DECODER in files, voicestore.VOCODER in files, voicestore.takesVocos(packageId))
		for voiceId, name, gender, index, *gain in package.get("voices", []):
			voices.append(Voice(voiceId, name, package["language"], gender, packageId, index, float(gain[0] if gain else package.get("gain", 1.0)),
				bilingual=bool(package.get("bilingual")), locale=package.get("locale", "").replace("-", "_")))
	VOICES = tuple(voices)
	VOICES_BY_ID = {v.id: v for v in VOICES}
	api.set_dictionary(str(voicestore.packageDir("en-phonemizer") / "phonemizer"))


def modelPath(key: str, file: str = "model.onnx") -> Path:
	from . import voicestore
	return voicestore.packageDir(key) / file


def vocosReady() -> bool:
	from . import voicestore
	return voicestore.isInstalled(voicestore.VOCOS)


def availableVoices() -> list[Voice]:
	from . import voicestore
	ready = voicestore.usable()
	return [v for v in VOICES if v.model in ready]


refresh()


def pairedVoice(voice: Voice, language: str, preferred: dict[str, str] | None = None,
		chosen: dict[str, str] | None = None, voices: list[Voice] | None = None) -> Voice:
	"""The voice to read `language` with while `voice` is selected: the one the user chose for that
	language; else the voice last chosen for it if it has the same gender; else the first voice of that
	language and gender."""
	if voice.language == language:
		return voice
	voices = availableVoices() if voices is None else voices
	if chosen and chosen.get(language) in VOICES_BY_ID and VOICES_BY_ID[chosen[language]] in voices:
		return VOICES_BY_ID[chosen[language]]
	if preferred and preferred.get(language) in VOICES_BY_ID:
		candidate = VOICES_BY_ID[preferred[language]]
		if candidate.gender == voice.gender and candidate in voices:
			return candidate
	for v in voices:
		if v.language == language and v.gender == voice.gender:
			return v
	for v in voices:
		if v.language == language:
			return v
	return voice


# ---- engine -------------------------------------------------------------------------------------

#: A word or two in each language, to warm a voice up with.
_FIRST_WORDS = {
	"en": "Hello", "ru": "Здравствуйте", "fr": "Bonjour", "es": "Hola", "nl": "Hallo", "tr": "Merhaba", "si": "ආයුබෝවන්", "ar": "مرحبا",
	"kk": "Сәлеметсіз бе", "pt": "Olá", "de": "Hallo", "it": "Ciao", "gu": "નમસ્તે", "mg": "Manao ahoana", "he": "שלום", "zh": "你好",
	"sw": "Habari", "fa": "سلام", "vi": "Xin chào", "uz": "Salom", "ur": "السلام", "el": "Γεια σας", "hi": "नमस्ते", "te": "నమస్కారం",
	"pl": "Cześć", "ko": "안녕하세요", "ja": "こんにちは", "lg": "Gyebale ko", "bn": "নমস্কার", "sa": "नमस्ते", "ml": "നമസ്കാരം", "be": "Вітаю",
	"da": "Hej", "ta": "வணக்கம்", "kn": "ನಮಸ್ಕಾರ", "mr": "नमस्कार", "pa": "ਸਤਿ", "or": "ନମସ୍କାର", "sd": "नमस्ते", "mni": "ꯈꯨꯔꯨꯝꯖꯔꯤ",
	"ckb": "سڵاو", "ku": "سلاڤ", "fi": "Hei", "bg": "Здравейте", "sr": "Здраво",
}
_HOP = 256  # samples in a frame of every model
_MAX_FRAMES = 3000  # the longest speech a model makes at once: 32 s
_BIG = 120  # tokens: about 130 characters
_KEPT_MODELS = 6  # 12 to 90 MB each: three voices when all of them have two
_SPARE = 1_000_000_000  # bytes the disk keeps free: no copy of a model is made with less
_ROW = 194  # numbers for a frame, from a voice that is made in parts
#: The stress marks of datmt24's models: length of the first consonant, the vowel and the last consonant, then pitch and loudness.
_STRESS = {1: (1.15, 1.0, 1.0, 1.5, 0.3), 2: (0.75, 0.45, 0.5, -0.8, -0.3), 3: (0.65, 0.35, 0.35, -0.8, -0.6), 5: (0.8, 1.0, 1.0, -0.8, -0.3)}

#: Tiny Vanya's own defaults (tiny_vanya.config): a little faster and three semitones lower than trained.
_VANYA_SPEED = 1.2
_VANYA_PITCH = -3 * 0.05776
#: It is about 4 times slower than the tiny-voca models, so a long first sentence is read clause by clause to start sooner.
_VANYA_FIRST = 30


@lru_cache(maxsize=1)
def _madeBy() -> str:
	if WINDOWS:
		return f"{ort.__version__}-win-{zlib.crc32(os.environ.get('PROCESSOR_IDENTIFIER', '').encode()):08x}"
	try:
		processor = next(line for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith(("flags", "Features")))
	except (OSError, StopIteration):
		processor = ""
	return f"{ort.__version__}-{zlib.crc32(processor.encode()):08x}"


class Stopped(BaseException):
	"""The phrase was cancelled while a model worked on it. Not an Exception: it is no failure to recover from."""


class _Model:
	def __init__(self, session: ort.InferenceSession):
		self.session = session
		self.inputs = frozenset(i.name for i in session.get_inputs())
		self.outputs = [o.name for o in session.get_outputs()]


class _Runs:
	"""The model runs of the phrase being spoken: a stop ends them at once."""

	def __init__(self):
		self._running: set[ort.RunOptions] = set()
		self._lock = threading.Lock()
		self._thread = threading.local()  # .isCancelled: for the models inside a front end

	def interrupt(self) -> None:
		with self._lock:
			for options in self._running:
				options.terminate = True

	def run(self, session, names, feed, isCancelled=None, big: bool = False) -> list:
		while True:
			options = ort.RunOptions()
			options.log_severity_level = 4  # an ended run is no error to report
			if big:  # the memory a long text took is given back
				options.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")
			if isCancelled is None:
				return session.run(names, feed, options)
			with self._lock:
				self._running.add(options)
			try:
				if isCancelled():
					raise Stopped()
				return session.run(names, feed, options)
			except Exception:
				if not options.terminate:
					raise
				if isCancelled():
					raise Stopped() from None
				# the stop was meant for the phrase before this one: once more
			finally:
				with self._lock:
					self._running.discard(options)

	@contextmanager
	def within(self, isCancelled):
		"""Models that a front end runs in this thread meanwhile can be stopped too."""
		self._thread.isCancelled = isCancelled
		try:
			yield
		finally:
			self._thread.isCancelled = None

	def inside(self, session, names, feed) -> list:
		return self.run(session, names, feed, getattr(self._thread, "isCancelled", None))


_runs = _Runs()


class _FrontEndRuntime:
	"""ONNX Runtime for the program that adds the Arabic vowels: it can be stopped, and its threads wait without spinning."""

	class InferenceSession:
		def __init__(self, path, options=None, **kwargs):
			options = options or ort.SessionOptions()
			try:
				options.get_session_config_entry("session.intra_op.allow_spinning")  # set already: the two models are given the same
			except Exception:
				options.add_session_config_entry("session.intra_op.allow_spinning", "0")
			self._session = ort.InferenceSession(path, options, **{"providers": ["CPUExecutionProvider"]} | kwargs)

		def __getattr__(self, name):
			return getattr(self._session, name)

		def run(self, names, feed, _options=None):
			return _runs.inside(self._session, names, feed)

	def __getattr__(self, name):
		return getattr(ort, name)


def _prepare(kind: str) -> None:
	"""What a front end needs before it is first used."""
	if kind.startswith("fork:ar"):
		from catt_tashkeel import models
		if models.ort is ort:  # only this module's name for it: Linda may use ONNX Runtime herself
			models.ort = _FrontEndRuntime()


class Engine:
	"""Thread-safe synthesis: `synthesize()` yields int16 PCM chunks (bytes) at SAMPLE_RATE, mono."""

	def __init__(self, threads: int | None = None):
		self._threads = threads or max(1, min(4, os.cpu_count() or 1))
		self._sessions: OrderedDict[tuple[str, str], _Model] = OrderedDict()
		self._lock = threading.RLock()
		self._loading = threading.Lock()
		self._reads: dict[tuple, bool] = {}
		self._encoded: OrderedDict[tuple, list] = OrderedDict()  # short texts read lately
		self._encodedLock = threading.Lock()
		self._said = streaming.Said()
		self._applied = None

	def _session(self, packageId: str, file: str = "model.onnx") -> _Model:
		key = packageId, file

		def ready():
			with self._lock:
				if key in self._sessions:
					self._sessions.move_to_end(key)
				return self._sessions.get(key)

		model = ready()
		if model is None:
			with self._loading:  # a voice that is loaded speaks meanwhile
				model = ready()
				if model is None:
					model = _Model(self._open(packageId, file))
					with self._lock:
						self._sessions[key] = model
						while len(self._sessions) > _KEPT_MODELS:  # one that is running stays until it is done
							self._sessions.popitem(last=False)
		return model

	def _options(self, **entries) -> ort.SessionOptions:
		options = ort.SessionOptions()
		options.intra_op_num_threads = self._threads
		options.inter_op_num_threads = 1
		options.log_severity_level = 3
		# Threads that wait without spinning: a phrase comes 5 to 10 ms later and costs a fifth of the processor
		# time, which is battery (4 threads, en-tinyvoca: 35 ms instead of 490 for a short phrase).
		options.add_session_config_entry("session.intra_op.allow_spinning", "0")
		for name, value in entries.items():
			options.add_session_config_entry("session." + name, value)
		return options

	def _open(self, packageId: str, file: str) -> ort.InferenceSession:
		"""ONNX Runtime works out each time how to run a model fast, which is most of the time it takes to load (600 of 750 ms);
		the first time, what it worked out is kept, and the next load starts from that. Such a copy is only for the ONNX Runtime
		and the processor that made it."""
		from . import voicestore
		def load(path, options):
			return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

		model = modelPath(packageId, file)
		about = model.stat()
		folder = voicestore.readyDir(packageId)
		copy = folder / f"{file}-{about.st_size}-{about.st_mtime_ns}-{_madeBy()}.ort"
		if copy.is_file():
			try:
				return load(copy, self._options(load_model_format="ORT"))
			except Exception:
				copy.unlink(missing_ok=True)  # of no use: made again
		part = copy.with_name(f"{file}.{os.getpid()}.part")
		try:
			folder.mkdir(parents=True, exist_ok=True)
			for old in folder.glob(file + "*"):
				old.unlink(missing_ok=True)
			if shutil.disk_usage(folder).free > _SPARE + 2 * about.st_size:
				options = self._options(save_model_format="ORT")
				options.optimized_model_filepath = str(part)
				session = load(model, options)
				with open(part, "rb+") as f:  # whole, or not there at all
					os.fsync(f.fileno())
				os.replace(part, copy)
				return session
		except Exception:
			with suppress(OSError):
				part.unlink(missing_ok=True)
		return load(model, self._options())

	def _drop(self, *packageIds: str) -> None:
		with self._lock:
			for key in [key for key in self._sessions if key[0] in packageIds]:
				del self._sessions[key]

	def forget(self) -> None:
		"""Give up the loaded models and the kept phrases, after voices were installed or removed, or to free memory."""
		with self._lock:
			self._sessions.clear()
		self._said.clear()
		self._forgetTexts()

	def _forgetTexts(self) -> None:
		with self._encodedLock:
			self._encoded.clear()
			self._reads.clear()

	# ---- text ----

	@staticmethod
	def _frontend(voice: Voice) -> tuple[str, str | None]:
		config = modelPath(voice.model, "model.json")
		kind = MODELS[voice.model].frontend
		_prepare(kind)
		return kind, str(config) if config.exists() else None

	def apply(self, options) -> None:
		"""The settings that the front ends themselves follow (options.Options)."""
		wanted = (options.mathReading, options.expandAbbreviations, options.dictionaries)
		if wanted == self._applied:
			return
		api.set_formulas(options.mathReading)
		api.set_abbreviations(options.expandAbbreviations)
		choices = {}
		for language, dictionary, first in options.dictionaries:
			path = DATA_DIR / "dictionaries" / f"{dictionary}.tvd"
			if path.is_file():
				choices[language] = {"path": str(path), "prefer": first}
		api.set_dictionaries(json.dumps(choices))
		self._forgetTexts()
		self._applied = wanted

	def readsFormulas(self, voice: Voice) -> bool:
		return voice.language == "en"

	def formulas(self, text: str, voice: Voice) -> str:
		"""`text` with its formulas in words, for the English voices."""
		return api.say_formulas(text) if api.formulas.on and self.readsFormulas(voice) else text

	def unread(self, words: list[str], voice: Voice) -> set[str]:
		"""Those of `words` that the voice's front end has no sounds for."""
		return set(api.unread(*self._frontend(voice), words, voice.language))

	def reads(self, more: str, less: str, voice: Voice) -> bool:
		"""Does the voice's front end say more for `more` ("5²") than for `less` ("5")?"""
		key = (voice.model, more)
		if key not in self._reads:
			def sounds(text):
				return sum(len(ids) - 2 for ids, _ in self._encode(text, voice, True, False)) if text else 0
			try:
				self._reads[key] = sounds(more) >= sounds(less) + 3  # a pause alone is one or two tokens
			except Exception:
				self._reads[key] = False
		return self._reads[key]

	def _encode(self, text: str, voice: Voice, whole: bool, characterMode: bool, isCancelled=None) -> list:
		kind, config = self._frontend(voice)
		# A phrase said before does not wait for the front ends' lock, which is held for seconds while that of another voice loads.
		key = kind, config, text, voice.language, whole, characterMode
		with self._encodedLock:
			units = self._encoded.get(key)
			if units is not None:
				self._encoded.move_to_end(key)
				return units
		applied = self._applied
		with _runs.within(isCancelled):
			units = api.encode(kind, config, text, voice.language, whole, characterMode)
		if len(text) <= 120:
			with self._encodedLock:
				if applied == self._applied:  # else read by settings that have changed meanwhile
					self._encoded[key] = units
					while len(self._encoded) > 300:
						self._encoded.popitem(last=False)
		return units

	def _units(self, text: str, voice: Voice, whole: bool, characterMode: bool, first: bool, isCancelled):
		if first and not whole and len(text) > _VANYA_FIRST and MODELS[voice.model].frontend == "vanya":
			frontend = api._frontend(*self._frontend(voice))
			parts = api.sentences(*self._frontend(voice), text)
			for part in frontend.shorter(parts[0]) + parts[1:] if parts else ():
				yield from self._encode(part, voice, whole, characterMode)
			return
		yield from self._encode(text, voice, whole, characterMode, isCancelled)

	# ---- models ----

	def interrupt(self) -> None:
		"""End the run of the phrase being spoken: a long sentence takes a model a second, and the next phrase would wait."""
		_runs.interrupt()

	@staticmethod
	def _runModel(model: _Model, feed: dict, isCancelled) -> list:
		feed = {name: value for name, value in feed.items() if name in model.inputs}
		size = next((feed[name].shape[1] for name in ("tokens", "phoneme_ids", "input", "input_ids") if name in feed), 0)
		return _runs.run(model.session, None, feed, isCancelled, big=size > _BIG)

	def _run(self, ids, stress, voice: Voice, speed: float, pitchShift: float, pitchRange: float, isCancelled=None):
		"""(the sound, or for a voice made in parts its frames, one after the other; the frames before its first word)"""
		package = MODELS[voice.model]
		model = self._session(package.model)
		if "phoneme_ids" in model.inputs:
			return self._runTonal(model, ids, stress, voice, speed, pitchShift, isCancelled), 0
		if "input_lengths" in model.inputs:
			return self._runVits(package, model, ids, voice, speed, pitchShift, isCancelled), 0
		if "voice_boost" in model.inputs:
			# European Portuguese takes its noise from outside: enough for the longest speech expected, else for the longest possible.
			usual = min(_MAX_FRAMES, int(16 * len(ids) / speed) + 64)
			for frames in dict.fromkeys((usual, _MAX_FRAMES)):
				noise = np.random.default_rng().standard_normal((1, frames * _HOP), np.float32)
				try:
					return self._runStandard(package, model, ids, stress, voice, speed, pitchShift, pitchRange, isCancelled, noise)
				except Exception:
					if frames == _MAX_FRAMES:
						raise
		return self._runStandard(package, model, ids, stress, voice, speed, pitchShift, pitchRange, isCancelled)

	def _runTonal(self, model, ids, stress, voice, speed, pitchShift, isCancelled):
		"""datmt24's models (Vietnamese, Korean, Japanese, Chinese): `stress` holds tone + 16 * place in the syllable + 256 *
		stress mark."""
		n = len(ids)
		marks = np.array([stress], dtype=np.int64)
		features = np.ones((1, n, 3), np.float32)
		features[..., 1:] = 0.0
		for i, packed in enumerate(stress):
			place, level = (packed >> 4) & 15, packed >> 8
			row = _STRESS.get(level)
			if row:
				features[0, i] = max(0.3, row[place] if place < 3 else 1.0), row[3], row[4]
			elif level == 4:
				features[0, i, 0] = 0.0
		return self._runModel(model, dict(phoneme_ids=np.array([ids], dtype=np.int64), tone_ids=marks & 15, syl_pos=(marks >> 4) & 15,
			voice_id=_whole(voice.index), stress=features, speed=_real(speed), pause=_real(1.0),
			pitch_shift=_real(pitchShift * 12 / math.log(2))),  # these take semitones
			isCancelled)[0].reshape(-1)

	def _runVits(self, package, model, ids, voice, speed, pitchShift, isCancelled):
		"""Piper and Coqui VITS models (Kurdish). They have no input for the pitch: made slower or faster, and played that much
		faster or slower."""
		from . import speedup
		factor = math.exp(pitchShift) if abs(pitchShift) > 0.005 else 1.0
		wished, slower = (speed, 1.0) if factor == 1.0 else speedup.split("model", speed / factor, len(ids))
		own = min(wished, 1.0)  # it rounds the length of each sound up: faster, it would not keep the speed; Sonic does
		# how much of the sound and of its length is left to chance: with the usual 0.6 a phrase differs by 10% from time to time
		scales = np.array([0.52, 1 / own, 0.3], np.float32)
		made = self._runModel(model, dict(input=np.array([ids], dtype=np.int64), input_lengths=_whole(len(ids)), scales=scales,
			sid=_whole(voice.index)), isCancelled)[0].reshape(-1)
		return speedup.apply("sonic", streaming.faster(made, factor * package.rate / SAMPLE_RATE), slower * wished / own)

	def _runStandard(self, package, model, ids, stress, voice, speed, pitchShift, pitchRange, isCancelled, noise=None):
		if (not model.inputs & {"pitch_shift", "pitch_offset"} or package.frontend == "fork:fi") and abs(pitchShift) > 0.005:
			# The neural Arabic and German voices always speak at their own pitch: made slower or faster, and played that much
			# faster or slower. The Finnish model takes a pitch, and hardly follows it.
			from . import speedup
			factor = math.exp(pitchShift)
			own, stretchSpeed = speedup.split("model", speed / factor, len(ids))
			made, mark = self._runStandard(package, model, ids, stress, voice, own, 0.0, pitchRange, isCancelled, noise)
			return speedup.apply("sonic", streaming.faster(made, factor), stretchSpeed), mark
		n = len(ids)
		marks = np.array([stress], dtype=np.int64)
		index = _whole(voice.index)
		neutral = _whole(0)
		feed = dict(tokens=np.array([ids], dtype=np.int64), stress=marks, voice=index, speed=_real(speed), pitch_shift=_real(pitchShift),
			pitch_range=_real(pitchRange),
			input_ids=np.array([ids], dtype=np.int64),  # aula-voice: the same as tokens; its stress marks are among them
			weight=marks,  # Sanskrit: the weight of the syllable in its place
			style=neutral,  # German
			speaker=index, emotion=neutral,  # Kartoffel (German) calls the voice so
			strength=_real(1.0), noise_scale=_real(1.0), accent=_real(1.0),  # Austrian German, as strong as its author means it to be
			intensity=_real(0.0))  # Italian (Lorenzo, Chiara): of the emotion
		if noise is not None:
			feed.update(noise=noise, pitch_offset=np.zeros((1, 1), np.float32), voice_boost=np.zeros((1, 1), np.float32))
		elif "pitch_offset" in model.inputs:
			# Tiny Vanya draws the spectrogram before pitch_shift reaches its vocoder; a per-token offset
			# moves the whole voice instead.
			feed.update(pitch_offset=np.full((1, n), pitchShift, dtype=np.float32), pitch_shift=_real(0.0))
		result = self._runModel(model, feed, isCancelled)
		if package.vocodes:
			return self._runModel(self._session(package.id, "vocoder.onnx"), dict(zip(model.outputs, result)), isCancelled)[0].reshape(-1), 0
		wave = result[0].reshape(-1)
		if package.rate != SAMPLE_RATE:
			return streaming.faster(wave, package.rate / SAMPLE_RATE), 0
		if package.streams:
			# Frames, not sound yet. The mark at the end is up to a second of silence, which would be made only to be trimmed.
			lengths = result[1].reshape(-1)
			return wave[:max(0, wave.size - max(0, int(lengths[-1]) - streaming.AFTER) * _ROW)], int(lengths[0])
		if package.frontend == "fork:sw":
			# The Swahili model makes a click of noise in its first and last token, which are silent marks.
			frames = result[1].reshape(-1)
			wave = wave[int(frames[0]) * _HOP:max(0, wave.size - int(frames[-1]) * _HOP)]
		return wave, 0

	def _decode(self, package: Package, frames, start: int, end: int, isCancelled=None):
		"""The sound of the frames from `start` to `end`."""
		return self._runModel(self._session(package.id, "decoder.onnx"), dict(frames=frames[start * _ROW:end * _ROW].reshape(1, -1, _ROW),
			start=_whole(start)), isCancelled)[0].reshape(-1)

	def _improve(self, sound, start: int, end: int, gain: float, isCancelled=None):
		"""The frames of `sound` from `start` to `end`, made anew by Vocos, which is used to sound of the usual loudness."""
		part = np.asarray(sound[start * _HOP:end * _HOP], np.float32) * np.float32(gain)
		return self._runModel(self._session("vocos"), dict(sound=part.reshape(1, -1)), isCancelled)[0].reshape(-1) / np.float32(gain)

	def warmUp(self, voices, options=None) -> None:
		"""Load models and frontends ahead of the first real phrase."""
		for voice in voices:
			try:
				if options is not None:
					self.apply(options)
				package = MODELS[voice.model]
				for ids, stress in self._encode(_FIRST_WORDS.get(voice.language, "a") + ".", voice, False, False)[:1]:
					made, _mark = self._run(ids, stress, voice, 1.0, 0.0, 1.0)
					if package.streams:
						self._decode(package, made, 0, made.size // _ROW)
				if options is not None and package.takesVocos and options.tuning(voice.id).vocos and vocosReady():
					self._improve(np.zeros(40 * _HOP, np.float32), 0, 40, 1.0)
			except Exception:
				pass  # the first phrase meets the same error, and reports it

	def synthesize(self, text: str, voice: Voice, *, speed: float = 1.0, pitchShift: float = 0.0,
			pitchRange: float = 1.0, volume: float = 1.0, first: bool = True, isCancelled=lambda: False,
			method: str = "sonic", characterMode: bool = False, whole: bool = False, equalizer: tuple | None = None,
			vocos: bool = False):
		"""Yield PCM chunks, one or more for each sentence, so playback can start at once; with `whole`, for as few pieces as
		the model allows. `speed` and `pitchShift` are relative to the voice's own defaults; how much of the speed is the
		model's and how much is done on the finished audio depends on `method` (see speedup.py). With `vocos` the sound is
		made smoother, where that is installed and of use.
		A single Latin letter is read by its name; "a" and "I" only in `characterMode`, since alone they
		are also words."""
		from . import equalizer as eq
		from . import speedup
		package = MODELS[voice.model]
		vanya = package.frontend == "vanya"
		pitchShift = max(-1.6, min(0.6, pitchShift + (_VANYA_PITCH if vanya else package.pitch)))
		vocos = vocos and package.takesVocos and vocosReady()
		gain = voice.gain
		try:
			for ids, stress in self._units(text, voice, whole, characterMode, first, isCancelled):
				if isCancelled():
					return
				modelSpeed, stretchSpeed = speedup.split(method, speed, len(ids))
				if vanya:
					modelSpeed *= _VANYA_SPEED
				# Everything the sound depends on, but for the breath noise that most models draw anew each time: any of it will do.
				key = (voice.model, voice.index, vocos, modelSpeed, stretchSpeed, method, pitchShift, pitchRange, volume, first, equalizer,
					tuple(ids), tuple(stress))
				said = self._said.get(key)
				if said is not None:
					first = False
					yield said
					continue
				try:
					made, mark = self._run(ids, stress, voice, modelSpeed, pitchShift, pitchRange, isCancelled)
				except Exception:  # once more with the model loaded afresh, before this part of the text is given up
					self._drop(voice.model, package.model)
					made, mark = self._run(ids, stress, voice, modelSpeed, pitchShift, pitchRange, isCancelled)
				if package.streams or vocos:
					if vocos:
						made = streaming.wholeFrames(made)
						mark = int(np.argmax(np.abs(made * np.float32(gain)) > 0.004)) // _HOP
						total = made.size // _HOP
						make = lambda start, end, made=made: self._improve(made, start, end, gain, isCancelled)  # noqa: E731
					else:
						total = made.size // _ROW
						make = lambda start, end, made=made: self._decode(package, made, start, end, isCancelled)  # noqa: E731
					ends = streaming.plan(total, streaming.first(stretchSpeed, mark)) if speedup.streams(method, stretchSpeed) else [total]
					if len(ends) > 1:
						parts = []
						for pcm in self._parts(make, ends, mark, gain, volume, vocos, stretchSpeed, 0.0 if first else 0.03, equalizer, isCancelled):
							parts.append(pcm)
							yield pcm
						if isCancelled():
							return
						if parts:
							first = False
							self._said.put(key, b"".join(parts))
						continue
					made = make(0, total)[streaming.quiet(mark) * _HOP:]
				wave = _level(made, gain)  # before the trimming, which goes by loudness
				wave = _trim(wave, keepLead=0.0 if first else 0.03)
				wave = speedup.apply(method, wave, stretchSpeed)
				if equalizer:
					wave = eq.apply(wave, equalizer, SAMPLE_RATE)
				wave = _fade(wave)
				if wave.size:
					first = False
					if vocos or volume * gain > 1.0:
						# What was made louder has only its loudest moments held back, not all of it.
						pcm = _toPcm(streaming.Amplifier(volume).process(wave), 1.0)
					else:
						pcm = _toPcm(wave, volume)
					self._said.put(key, pcm)
					yield pcm
		except Stopped:
			return

	@staticmethod
	def _parts(make, ends, mark, gain, volume, evenly, stretchSpeed, keepLead, equalizer, isCancelled):
		"""Make a sound part by part; the same steps as for a whole one, each going on over the joins."""
		from . import equalizer as eq
		from . import speedup
		total = ends[-1]
		joiner, trimmer, fader = streaming.Joiner(), streaming.Trimmer(keepLead), streaming.Fader()
		filters = eq.Chain(equalizer, SAMPLE_RATE) if equalizer else None
		loud = evenly or volume * gain > 1.0
		loudness = streaming.Amplifier(volume) if loud else streaming.Limiter()
		start = 0
		with speedup.Stream(stretchSpeed) as stretcher:
			for end in ends:
				if isCancelled():
					return
				left = max(0, start - streaming.CONTEXT)
				wave = joiner.add(make(left, min(total, end + streaming.CONTEXT)), left, start, end)
				if start == 0:
					wave = wave[streaming.quiet(mark) * _HOP:]
				wave = stretcher.push(trimmer.add(wave * np.float32(gain)), end == total)
				if filters:
					wave = filters.process(wave)
				wave = loudness.process(fader.add(wave, end == total))
				if wave.size:
					yield _toPcm(wave, 1.0 if loud else volume)
				start = end


def _whole(value: int):
	return np.array([value], dtype=np.int64)


def _real(value: float):
	return np.array([value], dtype=np.float32)


_QUIET = 0.13  # speech whose loudest syllable is below this is hard to hear beside other phrases
_MAX_BOOST = 5.0


def _level(wave, gain: float):
	"""`wave` times the package's gain; what is still too quiet to hear is raised further. Some models say a short
	phrase many times quieter than a sentence, so that among other phrases it seems to be skipped. It goes by the
	loudest 50 ms: a word such as "six" is mostly pauses and soft consonants, and is not quiet for that."""
	frame = SAMPLE_RATE // 100
	count = wave.size // frame
	if count >= 5:
		power = np.square(wave[:count * frame], dtype=np.float32).reshape(count, frame).mean(axis=1)
		loud = gain * math.sqrt(float(np.convolve(power, np.full(5, 0.2, np.float32), "valid").max()))
		if 0.0005 < loud < _QUIET:
			gain *= min(_MAX_BOOST, _QUIET / loud)
	return wave if gain == 1.0 else wave * np.float32(gain)


def _trim(wave, keepLead: float, keepTail: float = 0.08, threshold: float = 0.004):
	loud = np.flatnonzero(np.abs(wave) > threshold)
	if not loud.size:
		return wave[:0]
	start = max(0, loud[0] - int(keepLead * SAMPLE_RATE))
	end = min(wave.size, loud[-1] + int(keepTail * SAMPLE_RATE))
	return wave[start:end]


def _fade(wave, inMs: float = 4.0, outMs: float = 8.0):
	"""Ramp the ends of a chunk: a cut that lands on a non-zero sample is heard as a click."""
	wave = np.array(wave, dtype=np.float32, copy=True)
	n = wave.size
	fadeIn = min(n // 2, int(SAMPLE_RATE * inMs / 1000))
	fadeOut = min(n // 2, int(SAMPLE_RATE * outMs / 1000))
	if fadeIn:
		wave[:fadeIn] *= np.linspace(0.0, 1.0, fadeIn, endpoint=False, dtype=np.float32)
	if fadeOut:
		wave[n - fadeOut:] *= np.linspace(1.0, 0.0, fadeOut, dtype=np.float32)
	return wave


def _toPcm(wave, volume: float) -> bytes:
	peak = float(np.max(np.abs(wave))) if wave.size else 0.0
	gain = volume * (0.99 / peak if peak > 0.99 else 1.0)
	return (np.clip(wave * gain, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def silence(milliseconds: int) -> bytes:
	return bytes(2 * int(SAMPLE_RATE * milliseconds / 1000))
