# Tiny Voca Fast — voice packages: download, check, import from a file, remove. No NVDA imports.
"""Voice packages live outside the add-on, in <configuration of Linda or NVDA>/tinyVocaFast/voices/<package>/, so updating
the add-on keeps them. catalog.json pins every package to one revision of its Hugging Face repository
and lists every file with its size and SHA-256; a file is kept only if its hash matches. Voices the user imported
from a zip file are described in imported.json beside the voices folder, in the same form."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

CATALOG_PATH = Path(__file__).with_name("catalog.json")
MARKER = ".installed.json"
MODEL, CONFIG, DECODER, VOCODER = "model.onnx", "model.json", "decoder.onnx", "vocoder.onnx"
#: The model that makes the sound of other voices smoother.
VOCOS = "vocos"
USER_AGENT = "TinyVocaFast-addon"
_lock = threading.RLock()
_catalog: dict | None = None


class Cancelled(Exception):
	pass


class DownloadError(Exception):
	pass


def dataDir() -> Path:
	override = os.environ.get("TINY_VOCA_FAST_DATA")
	if override:
		return Path(override)
	try:
		import globalVars
		base = Path(globalVars.appArgs.configPath)
	except Exception:
		base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "linda"
	return base / "tinyVocaFast" / "voices"


def _importedPath() -> Path:
	return dataDir().parent / "imported.json"


def _imported() -> dict:
	"""Broken entries are left out: the voices of the catalog must work whatever this file holds."""
	try:
		entries = json.loads(_importedPath().read_text(encoding="utf-8"))
		return {p: dict(e, imported=True) for p, e in entries.items()
			if re.fullmatch(r"[\w-]+", p) and {"rev", "language", "name", "frontend", "voices", "files", "size"} <= e.keys()}
	except (OSError, ValueError, AttributeError):
		return {}


def _saveImported(entries: dict) -> None:
	global _catalog
	path = _importedPath()
	path.parent.mkdir(parents=True, exist_ok=True)
	part = path.with_suffix(".part")
	part.write_text(json.dumps({p: {k: v for k, v in e.items() if k != "imported"} for p, e in entries.items()},
		ensure_ascii=False, indent=1), encoding="utf-8")
	os.replace(part, path)
	_catalog = None


def catalog() -> dict:
	global _catalog
	if _catalog is None:
		packages = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["packages"]
		# An imported voice may have the name of one of the catalog: its own files are used for as long as they are there.
		_catalog = packages | {p: e for p, e in _imported().items() if p not in packages
			or _hashes(e) != _hashes(packages[p]) and _markedHashes(p) == _hashes(e)}
	return _catalog


def _hashes(package: dict) -> list[str]:
	return [f["sha256"] for f in package["files"]]


def _markedHashes(packageId: str) -> list[str] | None:
	try:
		return json.loads((packageDir(packageId) / MARKER).read_text(encoding="utf-8")).get("files")
	except (OSError, ValueError, AttributeError):
		return None


def takesVocos(packageId: str) -> bool:
	"""Can Vocos make its sound smoother? The HD and neural voices have something like it inside."""
	package = catalog().get(packageId, {})
	return bool(package.get("frontend")) and not package.get("hidden") and all(f["dest"] != DECODER for f in package["files"]) \
		and not re.search(r"-(hd\d*|neural)$", packageId)


def packageDir(packageId: str) -> Path:
	return dataDir() / packageId


def isInstalled(packageId: str) -> bool:
	"""Installed means: complete, with the very files that the catalog names now."""
	package = catalog().get(packageId)
	return bool(package) and _markedHashes(packageId) == _hashes(package)


def readyDir(packageId: str = "") -> Path:
	"""Where the engine keeps copies of the models that load faster."""
	return dataDir().parent / "ready" / packageId


def _cacheFiles() -> list[Path]:
	return [f for folder in (readyDir(), dataDir().parent / "samples") if folder.is_dir() for f in folder.rglob("*") if f.is_file()]


def cacheSize() -> int:
	return sum(f.stat().st_size for f in _cacheFiles())


def clearCache() -> None:
	"""Delete what is made or downloaded again when it is needed: the copies of the models and the samples."""
	for f in _cacheFiles():
		f.unlink(missing_ok=True)


def installedSize() -> int:
	return sum(package["size"] for p, package in catalog().items() if packageDir(p).is_dir())


def installed() -> list[str]:
	return [p for p in catalog() if isInstalled(p)]


def scriptLanguages() -> dict[str, str]:
	"""The writing systems that voices of the catalog read, each with the first of its languages that has a voice."""
	from .textprep import SCRIPT_LANGUAGES
	languages = {package["language"] for package in catalog().values()}
	return {script: known[0] for script, inIt in SCRIPT_LANGUAGES.items() if (known := [code for code in inIt if code in languages])}


def usable() -> set[str]:
	"""The installed packages whose other parts (a dictionary, a reading model) are installed too."""
	ready = set(installed())
	return {p for p in ready if all(r in ready for r in required(p))}


def required(packageId: str) -> list[str]:
	"""The package and what it needs, dependencies first."""
	order: list[str] = []

	def visit(p):
		for dependency in catalog()[p].get("requires", []):
			visit(dependency)
		if p not in order:
			order.append(p)

	if packageId not in catalog():
		return []
	visit(packageId)
	return order


def downloadSize(packageId: str) -> int:
	return sum(catalog()[p]["size"] for p in required(packageId) if not isInstalled(p))


def install(packageId: str, progress=lambda done, total: None, cancelled=lambda: False) -> None:
	"""Download the package and its dependencies. progress(bytesDone, bytesTotal) is called often."""
	with _lock:
		todo = [p for p in required(packageId) if not isInstalled(p)]
		total = sum(catalog()[p]["size"] for p in todo)
		done = 0
		progress(done, total)
		for p in todo:
			done = _installOne(p, done, total, progress, cancelled)


def _installOne(packageId, done, total, progress, cancelled) -> int:
	package = catalog()[packageId]
	target = packageDir(packageId)
	staging = target.with_name(target.name + ".partial")
	staging.mkdir(parents=True, exist_ok=True)
	for f in package["files"]:
		dest = staging / f["dest"]
		if dest.is_file() and dest.stat().st_size == f["size"] and _sha256(dest) == f["sha256"]:
			done += f["size"]  # left from an interrupted download
			progress(done, total)
			continue
		# a whole address for the few projects that publish on GitHub, else a path in the Hugging Face repository
		url = f["src"] if f["src"].startswith("https://") else (
			f"https://huggingface.co/{package['repo']}/resolve/{package['rev']}/{f['src']}")
		done = _download(url, dest, f, done, total, progress, cancelled)
	_writeMarker(staging, package)
	if target.exists():
		shutil.rmtree(target)
	staging.rename(target)
	return done


def _writeMarker(folder: Path, package: dict) -> None:
	(folder / MARKER).write_text(json.dumps({"rev": package["rev"], "files": [f["sha256"] for f in package["files"]],
		"time": int(time.time())}), encoding="utf-8")


def _download(url, dest, f, done, total, progress, cancelled, attempts=3) -> int:
	dest.parent.mkdir(parents=True, exist_ok=True)
	part = dest.with_name(dest.name + ".part")
	for attempt in range(attempts):
		start = done
		digest = hashlib.sha256()
		try:
			request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
			with urllib.request.urlopen(request, timeout=60) as response, open(part, "wb") as out:
				while True:
					if cancelled():
						raise Cancelled()
					block = response.read(256 * 1024)
					if not block:
						break
					out.write(block)
					digest.update(block)
					done += len(block)
					progress(done, total)
			if digest.hexdigest() != f["sha256"] or part.stat().st_size != f["size"]:
				raise DownloadError(f"{f['dest']}: the downloaded file does not match the catalog")
			os.replace(part, dest)
			return done
		except Cancelled:
			part.unlink(missing_ok=True)
			raise
		except (urllib.error.URLError, OSError, DownloadError) as error:
			part.unlink(missing_ok=True)
			done = start
			progress(done, total)
			if attempt == attempts - 1:
				raise DownloadError(str(error)) from error
			time.sleep(1 + attempt)
	return done


def remove(packageId: str) -> list[str]:
	"""Delete the package, and the hidden packages nothing installed needs any more. Returns what went."""
	global _catalog
	with _lock:
		removed = []
		if packageDir(packageId).exists():
			shutil.rmtree(packageDir(packageId))
			removed.append(packageId)
		shutil.rmtree(packageDir(packageId).with_name(packageId + ".partial"), ignore_errors=True)
		shutil.rmtree(readyDir(packageId), ignore_errors=True)
		imported = _imported()
		if packageId in imported:
			_saveImported({p: e for p, e in imported.items() if p != packageId})
		_catalog = None
		needed = {d for p in installed() if not catalog()[p].get("hidden") for d in required(p)}
		for p in installed():
			if catalog()[p].get("hidden") and p not in needed and p != VOCOS:  # Vocos is for any voice, and stays
				shutil.rmtree(packageDir(p))
				shutil.rmtree(readyDir(p), ignore_errors=True)
				removed.append(p)
		return removed


def removeAll() -> list[str]:
	"""Delete every voice, the imported ones and the shared packages too. Only folders of packages are touched."""
	global _catalog
	with _lock:
		removed = []
		for p in catalog() | _imported():
			if packageDir(p).exists():
				shutil.rmtree(packageDir(p))
				removed.append(p)
			shutil.rmtree(packageDir(p).with_name(p + ".partial"), ignore_errors=True)
			shutil.rmtree(readyDir(p), ignore_errors=True)
		if _importedPath().exists():
			_saveImported({})
		_catalog = None
		return removed


#: The packages that voices read their text with, by front end or by language.
_HELPERS = {
	"en": ("en-phonemizer",), "ar": ("ar-diacritizer",), "ar_sa": ("ar-diacritizer", "en-phonemizer"),
	"ar_lv": ("ar-diacritizer", "en-phonemizer"), "ar_cs": ("ar-diacritizer", "en-phonemizer"), "arz": ("arz-g2p", "en-phonemizer"),
	"ar_hb": ("ar-diacritizer",), "ar_hd": ("ar-diacritizer",), "zh_mx": ("en-phonemizer",),
	"he": ("he-g2p",), "fa": ("fa-g2p",), "da": ("da-g2p",),
	"de_ap": ("de-g2p",), "de_at": ("de-g2p",), "de_fr": ("de-words", "de-g2p"),
	"ja_ch": ("ja-yomi",), "ja_ga": ("ja-yomi",), "ja_ms": ("ja-yomi",),
}
_LOCALES = {
	"en": "en-US", "ru": "ru-RU", "fr": "fr-FR", "es": "es-ES", "nl": "nl-NL", "da": "da-DK", "fi": "fi-FI", "bg": "bg-BG", "sr": "sr-RS", "tr": "tr-TR", "si": "si-LK",
	"lg": "lg-UG", "kk": "kk-KZ", "ar": "ar-001", "ar_sa": "ar-SA", "ar_lv": "ar-LB", "pt": "pt-BR", "pt_br": "pt-BR", "pt_pt": "pt-PT", "de": "de-DE", "it": "it-IT",
	"gu": "gu-IN", "mg": "mg-MG", "he": "he-IL", "zh": "zh-CN", "sw": "sw-KE", "fa": "fa-IR", "vi": "vi-VN", "uz": "uz-UZ", "ur": "ur-PK", "el": "el-GR",
	"hi": "hi-IN", "te": "te-IN", "pl": "pl-PL", "ko": "ko-KR", "ja": "ja-JP", "ja_ch": "ja-JP", "ja_ga": "ja-JP", "ja_ms": "ja-JP", "bn": "bn-BD", "sa": "sa-IN", "ml": "ml-IN",
	"be": "be-BY", "es_mv": "es-ES", "tr_cl": "tr-TR", "pt_bc": "pt-BR", "pt_sf": "pt-BR", "fr_ym": "fr-FR", "es_al": "es-AR", "zh_so": "zh-CN", "zh_wa": "zh-CN", "zh_al": "zh-CN",
	"ar_cs": "ar-001", "arz": "ar-EG", "de_kf": "de-DE", "fa_od": "fa-IR", "uz_na": "uz-UZ", "ta": "ta-IN", "kn": "kn-IN", "mr": "mr-IN", "pa": "pa-IN", "or": "or-IN",
	"sd": "sd-IN", "mni": "mni-IN", "ckb": "ckb-IQ", "ku": "ku-IQ",
	"es_la": "es-US", "es_lt": "es-US", "zh_mx": "zh-CN", "bn_sh": "bn-BD", "ar_hb": "ar-001",
	"ar_hd": "ar-001", "es_mx": "es-MX", "zh_yq": "zh-CN", "en_au": "en-GB", "en_em": "en-GB", "es_au": "es-US", "pt_au": "pt-BR",
	"es_sm": "es-ES", "fr_sm": "fr-FR", "de_sm": "de-DE", "ar_sm": "ar-001", "zh_sm": "zh-CN", "uz_ga": "uz-UZ",
}


def _makesFrames(model: Path) -> bool:
	"""Does the model give rows of numbers that need a decoder.onnx to become sound?"""
	from .engine import ort
	try:
		return any(o.name == "frames" for o in ort.InferenceSession(str(model), providers=["CPUExecutionProvider"]).get_outputs())
	except Exception:
		return False


class ImportFailed(Exception):
	"""`reason`: "noModel" or "unknownLanguage"."""

	def __init__(self, reason):
		super().__init__(reason)
		self.reason = reason


def importVoice(path: str | Path, detect) -> str:
	"""Install a voice from a zip holding model.onnx and model.json (and decoder.onnx, where the voice has one). `detect(path of model.json)` names the front end the
	model was made for, or None. Returns the package's id; what it still needs (required) is not downloaded here."""
	path = Path(path)
	base = path.stem.strip() or "voice"
	dataDir().mkdir(parents=True, exist_ok=True)
	with _lock, tempfile.TemporaryDirectory(prefix="import-", suffix=".partial", dir=dataDir()) as temporary:
		staging = Path(temporary) / "voice"
		staging.mkdir()
		try:
			with zipfile.ZipFile(path) as archive:
				for name in (MODEL, CONFIG, DECODER):
					# only these files, under names of our own, whatever paths the archive has
					member = next((i for i in archive.infolist() if not i.is_dir() and i.filename.rsplit("/", 1)[-1] == name), None)
					if member is None:
						if name == DECODER:
							continue
						raise ImportFailed("noModel")
					with archive.open(member) as source, open(staging / name, "wb") as out:
						shutil.copyfileobj(source, out, 1 << 20)
		except zipfile.BadZipFile as error:
			raise ImportFailed("noModel") from error
		try:
			frontend = detect(str(staging / "model.json"))
			config = json.loads((staging / "model.json").read_text(encoding="utf-8"))
		except (ValueError, AttributeError) as error:
			raise ImportFailed("noModel") from error
		# half of a voice that is made in parts: its numbers would be played as sound, a loud noise
		if not (staging / DECODER).exists() and _makesFrames(staging / MODEL):
			raise ImportFailed("noModel")
		if not frontend:
			raise ImportFailed("unknownLanguage")
		folder = frontend.removeprefix("fork:")
		language = {"arz": "ar"}.get(folder, folder.split("_")[0])  # Egyptian is a kind of Arabic, as in the catalog
		packageId = importedId(base)
		names = config.get("voices") or config.get("speakers") or [base]
		names = [str(name) for name in names]
		files = [{"src": f.name, "dest": f.name, "size": f.stat().st_size, "sha256": _sha256(f)}
			for f in (staging / MODEL, staging / CONFIG, staging / DECODER) if f.exists()]
		entry = {"repo": "local", "rev": "import-" + files[0]["sha256"][:12], "language": language, "name": base,
			"license": "", "frontend": frontend, "files": files, "size": sum(f["size"] for f in files),
			"voices": [[f"{packageId}-{i}", base if len(names) == 1 else f"{base} {name}", _guessGender(name), i]
				for i, name in enumerate(names)]}
		entry["locale"] = _LOCALES.get(folder) or _LOCALES.get(language, language)
		if folder in _HELPERS or language in _HELPERS:
			entry["requires"] = list(_HELPERS.get(folder) or _HELPERS[language])
		_writeMarker(staging, entry)
		target = packageDir(packageId)
		if target.exists():
			shutil.rmtree(target)
		staging.rename(target)
		_saveImported(_imported() | {packageId: entry})
		return packageId


def importedId(name: str) -> str:
	"""The package id of an imported file. Names in other alphabets are told apart by a hash."""
	latin = re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")
	if latin and all(c.isascii() or not c.isalnum() for c in name):
		return "imported-" + latin
	return "-".join(filter(None, ("imported", latin, hashlib.sha256(name.encode()).hexdigest()[:8])))


def _guessGender(name: str) -> str:
	"""From "FR_F1", "female", "Женский", "M2"... by whole parts of the name."""
	for part in reversed(re.findall(r"[^\W_]+", name.lower())):
		if part in ("female", "woman") or part.startswith("жен") or re.fullmatch(r"f\d*", part):
			return "female"
		if part in ("male", "man") or part.startswith("муж") or re.fullmatch(r"m\d*", part):
			return "male"
	return "unknown"


def _sha256(path: Path) -> str:
	digest = hashlib.sha256()
	with open(path, "rb") as f:
		for block in iter(lambda: f.read(1 << 20), b""):
			digest.update(block)
	return digest.hexdigest()
