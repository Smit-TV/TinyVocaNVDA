"""Take the shared parts from the Android app's project into android/: python3 sync_android.py <project dir> <Android project dir>

android/python: the text front ends (tvf) and the packages only they need; android/data: emoji and symbol names,
pronunciation dictionaries, the Korean and Japanese front ends (JavaScript), the samples' addresses; the voice catalog;
android/translations: the app's translated texts, from which build_addon.py makes the add-on's."""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT, APP = Path(sys.argv[1]), Path(sys.argv[2]) / "app/src/main"
OUT = ROOT / "android"
PYTHON = ("tvf", "catt_tashkeel", "pypinyin", "pypinyin-0.56.0.dist-info")
DATA = ("emoji", "symbols", "dictionaries", "js", "samples.json")
ignore = shutil.ignore_patterns("__pycache__", "guard.py")  # the guard is for the app's own process: it would shut Linda in

if OUT.exists():
	shutil.rmtree(OUT)
for name in PYTHON:
	shutil.copytree(APP / "python" / name, OUT / "python" / name, ignore=ignore)
for name in DATA:
	source, target = APP / "assets" / name, OUT / "data" / name
	target.parent.mkdir(parents=True, exist_ok=True)
	shutil.copytree(source, target) if source.is_dir() else shutil.copy(source, target)
for folder in sorted((APP / "res").glob("values*")):
	if (folder / "strings.xml").is_file():
		(OUT / "translations").mkdir(exist_ok=True)
		shutil.copy(folder / "strings.xml", OUT / "translations" / f"{folder.name}.xml")
# A few sentences of each language, to try a voice with.
kotlin = (APP / "java/org/tinyvoca/fast/SystemActivities.kt").read_text(encoding="utf-8")
sentences = dict(re.findall(r'^\s+"(\w+)" to "([^"]+)",$', kotlin[kotlin.index("val SAMPLES"):], re.M))
(OUT / "data/sentences.json").write_text(json.dumps(sentences, ensure_ascii=False, indent=1), encoding="utf-8")
shutil.copy(APP / "assets/catalog.json", ROOT / "addon/synthDrivers/_tinyVocaFast/catalog.json")
print("copied", sum(1 for f in OUT.rglob("*") if f.is_file()), "files to", OUT)
