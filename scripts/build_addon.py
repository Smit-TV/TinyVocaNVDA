"""Assemble and zip the Tiny Voca Fast add-on: python3 build_addon.py <project dir> [--stage]

With --stage only dist/stage is made, for the tests: packing takes a minute."""
import json, shutil, sys, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from make_translations import write_translations

ROOT = Path(sys.argv[1])
SRC, BUILD, DIST = ROOT / "addon", ROOT / "build", ROOT / "dist"
VERSION = "3.3.2"
STAGE = DIST / "stage"

PRUNE = [  # not needed for inference
	"onnxruntime/tools", "onnxruntime/transformers", "onnxruntime/quantization", "onnxruntime/backend",
	"google/protobuf/internal/json_format_benchmark.py",
	# Linda always has numpy (its wxPython 4.3.2 requires it), so the copy for Linux is left out; NVDA has none (lib/windows).
	"numpy", "numpy.libs", "numpy-2.5.5.dist-info",
	# The Python module links ONNX Runtime statically; the shared library is for the C API only.
	"onnxruntime/capi/libonnxruntime.so.1.32.0",
	"tiny_voca_ru/train", "tiny_voca_ru/frontend/data/omograph_vocab.txt.gz",
]

if STAGE.exists():
	shutil.rmtree(STAGE)
STAGE.mkdir(parents=True)
shutil.copy(SRC / "manifest.ini", STAGE)
shutil.copytree(SRC / "doc", STAGE / "doc")
# Voices are not packed: the voice manager downloads them (catalog.json).
shutil.copytree(SRC / "synthDrivers", STAGE / "synthDrivers", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(SRC / "globalPlugins", STAGE / "globalPlugins", ignore=shutil.ignore_patterns("__pycache__"))
libIgnore = shutil.ignore_patterns("__pycache__", "tests", "*.pyi", "bin")
shutil.copytree(BUILD / "lib", STAGE / "lib", ignore=libIgnore)
# Tiny Vanya's runtime: phonemizer + eSpeak NG (espeakng-loader), num2words, and the tiny_vanya package.
shutil.copytree(BUILD / "lib2", STAGE / "lib", ignore=libIgnore, dirs_exist_ok=True)
for old in (STAGE / "lib").glob("joblib*"):
	shutil.rmtree(old)
shutil.copytree(SRC / "lib", STAGE / "lib", ignore=libIgnore, dirs_exist_ok=True)  # stand-ins
shutil.copytree(BUILD / "dl-vanya/src", STAGE / "lib", ignore=libIgnore, dirs_exist_ok=True)
# ONNX Runtime's compiled part is made for one version of Python each: 3.13 is in build/lib, 3.14 is what Linda runs on now.
shutil.copy(next((BUILD / "ort-cp314").glob("*.so")), STAGE / "lib/onnxruntime/capi")
# From the Android app (sync_android.py): the text front ends with their packages, and the data.
shutil.copytree(ROOT / "android/python", STAGE / "lib", ignore=libIgnore, dirs_exist_ok=True)
shutil.copytree(ROOT / "android/data", STAGE / "data")
shutil.copytree(SRC / "data", STAGE / "data", dirs_exist_ok=True)
write_translations(ROOT, STAGE / "locale")
# Speed-up libraries: Rubber Band (+ FFTW, libsamplerate) and Sonic, with their licenses.
shutil.copytree(BUILD / "native-speed", STAGE / "lib" / "native", dirs_exist_ok=True)
# eSpeak NG with Egyptian Arabic, for the Egyptian voice (GPL-3.0; build/native-arz/README.txt says how it was built).
shutil.copytree(BUILD / "native-arz", STAGE / "lib" / "native", dirs_exist_ok=True)
# For NVDA on Windows (x64, Python 3.13): the same packages' compiled parts beside those for Linux, numpy in lib/windows.
WINDOWS = BUILD / "win"
for name in ("onnxruntime.dll", "onnxruntime_providers_shared.dll", "onnxruntime_pybind11_state.pyd", "version_info.py"):
	shutil.copy(WINDOWS / "ort/onnxruntime/capi" / name, STAGE / "lib/onnxruntime/capi")
shutil.copy(WINDOWS / "protobuf/google/_upb/_message.pyd", STAGE / "lib/google/_upb")
shutil.copytree(WINDOWS / "numpy", STAGE / "lib/windows", ignore=shutil.ignore_patterns("__pycache__", "tests", "*.pyi", "*.lib", "*.a",
	"include", "f2py", "_pyinstaller", "bin", "Scripts"))
shutil.copy(WINDOWS / "out/espeak-ng.dll", STAGE / "lib/espeakng_loader")
for name in ("sonic.dll", "rubberband.dll", "tvfjs.dll", "espeak-arz.dll"):  # native-windows/build.sh makes them
	shutil.copy(WINDOWS / "out" / name, STAGE / "lib/native")
shutil.copy(WINDOWS / "sndfile/_soundfile_data/libsndfile_x64.dll", STAGE / "lib/native/sndfile.dll")
for file in (ROOT / "native-windows/licenses").iterdir():
	shutil.copy(file, STAGE / "lib/native")
for rel in PRUNE:
	p = STAGE / "lib" / rel
	if p.is_dir():
		shutil.rmtree(p)
	elif p.exists():
		p.unlink()

# Nothing private goes out: only packages that the Android app's published catalog has.
catalog = json.loads((STAGE / "synthDrivers/_tinyVocaFast/catalog.json").read_text(encoding="utf-8"))["packages"]
private = [p for p, e in catalog.items() if e.get("local") or e.get("repo") == "local"]
if private or list(STAGE.rglob("*.onnx.data")) or (STAGE / "imported.json").exists():
	sys.exit(f"private voices in the catalog: {private}")

if "--stage" in sys.argv:
	sys.exit()
DIST.mkdir(exist_ok=True)
out = DIST / f"tinyVocaFast-{VERSION}.nvda-addon"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
	for f in sorted(STAGE.rglob("*")):
		if f.is_file():
			z.write(f, f.relative_to(STAGE))
size = sum(f.stat().st_size for f in STAGE.rglob("*") if f.is_file())
print(f"{out}  zipped {out.stat().st_size / 1e6:.1f} MB, unpacked {size / 1e6:.1f} MB")
