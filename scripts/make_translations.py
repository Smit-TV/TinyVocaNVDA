"""The add-on's translations (locale/<language>/LC_MESSAGES/nvda.mo), made from the Android app's: a text of the add-on
that the app has too is taken from there; the rest comes from scripts/translations/<language>.json."""
import ast
import json
import re
import struct
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

LOCALES = {"iw": "he", "pt": "pt_BR", "pt-rPT": "pt_PT", "zh": "zh_CN"}


def messages(root: Path) -> list[str]:
	found = {}
	for file in sorted((root / "addon").rglob("*.py")):
		for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
			if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" and node.args \
					and isinstance(node.args[0], ast.Constant):
				found[node.args[0].value] = True
	speedup = (root / "addon/synthDrivers/_tinyVocaFast/speedup.py").read_text(encoding="utf-8")
	found.update(dict.fromkeys(re.findall(r'^\t"\w+": \("([^"]+)", ', speedup, re.M), True))
	return list(found)


def _key(text: str) -> str:
	"""The same text in both: without the accelerator, the names of placeholders and the marks at the end."""
	text = re.sub(r"\{\w+\}|%\d\$[sd]", "{}", text.replace("&", ""))
	return re.sub(r"[.:…]+$", "", text).strip().casefold()


def _strings(path: Path) -> dict[str, str]:
	out = {}
	for element in ElementTree.parse(path).getroot().iter("string"):
		text = "".join(element.itertext()).strip()
		out[element.get("name")] = re.sub(r"\\(['\"])", r"\1", text)
	return out


def _mo(catalog: dict[str, str]) -> bytes:
	catalog = {"": "Content-Type: text/plain; charset=UTF-8\n"} | catalog
	pairs = sorted((k.encode(), v.encode()) for k, v in catalog.items())
	start = 28 + 16 * len(pairs)
	keys = b"".join(k + b"\0" for k, _ in pairs)
	tables, offset = [b"", b""], [start, start + len(keys)]
	for pair in pairs:
		for i, text in enumerate(pair):
			tables[i] += struct.pack("<II", len(text), offset[i])
			offset[i] += len(text) + 1
	head = struct.pack("<7I", 0x950412DE, 0, len(pairs), 28, 28 + 8 * len(pairs), 0, start)
	return head + tables[0] + tables[1] + keys + b"".join(v + b"\0" for _, v in pairs)


def write_translations(root: Path, out: Path) -> dict[str, list[str]]:
	source = _strings(root / "android/translations/values.xml")
	names = {}
	for name, text in source.items():
		names.setdefault(_key(text), name)
	missing = {}
	for file in sorted((root / "android/translations").glob("values-*.xml")):
		code = file.stem.removeprefix("values-")
		language = LOCALES.get(code, code)
		texts = _strings(file)
		if language == "pt_PT":  # the app keeps only what differs from Brazil's there
			texts = _strings(file.with_name("values-pt.xml")) | texts
		extra = root / "scripts/translations" / f"{language}.json"
		own = json.loads(extra.read_text(encoding="utf-8")) if extra.is_file() else {}
		catalog = {}
		for message in messages(root):
			translated = own.get(message) or texts.get(names.get(_key(message), ""))
			if not translated:
				missing.setdefault(language, []).append(message)
				continue
			for number, placeholder in enumerate(re.findall(r"\{\w+\}", message) if message not in own else (), 1):
				translated = re.sub(rf"%{number}\$[sd]", placeholder, translated)
			if message.endswith(":") and not translated.endswith((":", "：")):
				translated += ":"
			if sorted(re.findall(r"\{\w+\}", message)) != sorted(re.findall(r"\{\w+\}", translated)) or "%1" in translated:
				raise SystemExit(f"{language}: placeholders of {message!r} differ: {translated!r}")
			catalog[message] = translated
		folder = out / language / "LC_MESSAGES"
		folder.mkdir(parents=True)
		(folder / "nvda.mo").write_bytes(_mo(catalog))
	return missing


if __name__ == "__main__":
	import tempfile
	with tempfile.TemporaryDirectory() as t:
		missing = write_translations(Path(sys.argv[1]), Path(t))
	print("all:", len(messages(Path(sys.argv[1]))))
	print("without the app's translation:", json.dumps(max(missing.values(), key=len, default=[]), indent=1))
