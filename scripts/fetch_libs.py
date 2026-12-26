"""Get the third-party libraries that build_addon.py packs: python3 scripts/fetch_libs.py

Everything is downloaded from where its author publishes it, in one fixed version, and checked against the SHA-256 written here.
The compiled libraries that nobody publishes ready-made are built from their sources: with cc for Linux, with zig for Windows.
Needs Linux on x86-64, Python 3.12 or later, cc (gcc or clang), sh, and zstd if Python is older than 3.14.
The result is in build/. A part that is already there is left alone, so a run that was cut can be started again;
to make a part anew, delete its folder first. Downloads are kept in build/downloads (about 280 MB), which may be deleted."""
import hashlib, io, os, shutil, stat, subprocess, sys, tarfile, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DOWNLOADS = BUILD / "downloads"
PYPI = "https://files.pythonhosted.org/packages/"
ARCH = "https://archive.archlinux.org/packages/"

# name: (address, SHA-256)
FILES = {
	# Python packages for Linux. ONNX Runtime has one compiled part per version of Python: 3.13 (NVDA) and 3.14 (Linda).
	"onnxruntime": (PYPI + "92/74/1f7c51522822e93aa91f633ebcd75688e2deebeca5901b2e6da8a8c5ad7c/onnxruntime-1.32.0-cp313-cp313-manylinux_2_28_x86_64.whl",
		"02ea12a28c069ea8510093d95a7f6ff8126bfd9fc5c0d3381c03b80fb2b424ba"),
	"onnxruntime-cp314": (PYPI + "94/b5/cd55e7f1dfcf2e5fbf3a6915a8c6b4cf81df091e81de2db40e58357ffba4/onnxruntime-1.32.0-cp314-cp314-manylinux_2_28_x86_64.whl",
		"48b878f9551d465aa79ee94ecaf49a1f6b5d27f2975efa775ded374db14d0af1"),
	"protobuf": (PYPI + "ab/dd/0bc7e56284e996545738a7b59fd96c41ace162f6f542aa6a9ddf6e55f670/protobuf-7.37.0-cp310-abi3-manylinux2014_x86_64.whl",
		"b711b8fea9ed92527a2239b1fc22b6f70a05ef1d58ff602d4698e35f10b271c7"),
	"flatbuffers": (PYPI + "e6/7f/bcc7654037a71c703a330be75a85a76b0b548c8d0edbfe092a662d268724/flatbuffers-26.12.11-py3-none-any.whl",
		"d66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3"),
	"packaging": (PYPI + "ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl",
		"81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2"),
	"tiny_voca_ru": (PYPI + "75/61/614fef11ee99d5693d709f5f0044d388a786fea7b255390c6e1e3e5a8a0f/tiny_voca_ru-0.2.3-py3-none-any.whl",
		"d4ccb9bee32ef77a90bcc87ccbb8ea1feb827349b48623545d496216163349c2"),
	"attrs": (PYPI + "64/b4/17d4b0b2a2dc85a6df63d1157e028ed19f90d4cd97c36717afef2bc2f395/attrs-26.1.0-py3-none-any.whl",
		"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309"),
	"cloudpickle": (PYPI + "a4/42/3b121b42b114919ffc6195a81c1c7065a465f62f46477fbdb87a07699e51/cloudpickle-3.1.3-py3-none-any.whl",
		"1654f4f18e416447210a63c5c25a135d65a292156aa5fa519dfa4baf7726dddb"),
	"dlinfo": (PYPI + "da/90/022c79d6e5e6f843268c10b84d4a021ee3afba0621d3c176d3ff2024bfc8/dlinfo-2.0.0-py3-none-any.whl",
		"b32cc18e3ea67c0ca9ca409e5b41eed863bd1363dbc9dd3de90fedf11b61e7bc"),
	"espeakng_loader": (PYPI + "de/1e/25ec5ab07528c0fbb215a61800a38eca05c8a99445515a02d7fa5debcb32/espeakng_loader-0.2.4-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
		"08721baf27d13d461f6be6eed9a65277e70d68234ff484fd8b9897b222cdcb6d"),
	"num2words": (PYPI + "d6/5b/545e9267a1cc080c8a1be2746113a063e34bcdd0f5173fd665a5c13cb234/num2words-0.5.14-py3-none-any.whl",
		"1c8e5b00142fc2966fd8d685001e36c4a9911e070d1b120e1beb721fa1edb33d"),
	"phonemizer": (PYPI + "64/f1/0dcce21b0ae16a82df4b6583f8f3ad8e55b35f7e98b6bf536a4dd225fa08/phonemizer_fork-3.3.2-py3-none-any.whl",
		"97305c76f4183b3825dae8f4c032265fe78c9946ce58c47d4b62161349264b74"),
	"typing_extensions": (PYPI + "49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl",
		"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"),
	"tiny_vanya": ("https://huggingface.co/region23/tiny-vanya/resolve/4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20/code/tiny_vanya-0.4.14-py3-none-any.whl",
		"1e73d4f4dccfb371c6f0569b7c73407d250c1a2034daef4a1b85862a68a19acd"),
	# Python packages for Windows
	"onnxruntime-win": (PYPI + "6f/ee/a776ccc71ba54de3739c20c7c815d9695c55db1d08e2b3c621452676c23f/onnxruntime-1.32.0-cp313-cp313-win_amd64.whl",
		"c7f9aa98036ba2a47aa041a4a8c6d0a1f7bfe1bde44c131dcd15ce334f2f148d"),
	"protobuf-win": (PYPI + "2d/4f/8f5e5c666de369b3eb8d4db6419425c7bbc7dd1ff8cddad21b0030960772/protobuf-7.37.0-cp310-abi3-win_amd64.whl",
		"ede61b5c93df06bbb412067ea5b07cd150e1eddafe368a4434186947a4ae4522"),
	"numpy-win": (PYPI + "45/74/bb9161943fb65caf24e4bb04c788f5c7815e6cb78ac595e7f46781033c82/numpy-2.5.5-cp313-cp313-win_amd64.whl",
		"e0608d1585557b68dcb6a70a41654f7536567960afad79d91752d2863b242b68"),
	"soundfile-win": (PYPI + "ed/97/b39c18ac1df45e755ca22b8b00e872929da5d107998a207a5e4ac831bfda/soundfile-0.14.0-py2.py3-none-win_amd64.whl",
		"299491d3499460fb1b74bb4bd78b57ffc2d243a5fafa7b6ec1b264875c78453e"),
	# Libraries for Linux as Arch Linux built them
	"rubberband": (ARCH + "r/rubberband/rubberband-4.0.0-2-x86_64.pkg.tar.zst",
		"ed5e3a9856db7a99f4aa7bfe4f0cb4903faab720020d0b07aef61376f86ef9e1"),
	"fftw": (ARCH + "f/fftw/fftw-3.3.11-1-x86_64.pkg.tar.zst",
		"4548ce6c2b143c2118adc2a24d37782eadf3215df7f499b57289fae536957a44"),
	"libsamplerate": (ARCH + "l/libsamplerate/libsamplerate-0.2.2-3-x86_64.pkg.tar.zst",
		"6641b016f15c73f90ee0741f0d14db1ea7ec988a2b8c74c5fce0182239bbbf00"),
	# Sources, and the compiler for Windows
	"rubberband-src": ("https://breakfastquay.com/files/releases/rubberband-4.0.0.tar.bz2",
		"af050313ee63bc18b35b2e064e5dce05b276aaf6d1aa2b8a82ced1fe2f8028e9"),
	"espeak-arz-src": ("https://huggingface.co/oddadmix/tiny-voca-neural-egyptian-code-switching/resolve/608ae27657690b44f18559a44f68b743e7c5604e/espeak-ng-arz.tar.gz",
		"d6d1c6444acd0263b2aebcebf87fe516e3a8708fed012af8607ecb8044e9030f"),
	"ziglang": (PYPI + "59/e3/2a34676370a11c36b7cd04ffb2439c1089c0530cf4b01408c77cf7f8d9c3/ziglang-0.17.1-py3-none-manylinux_2_12_x86_64.manylinux2010_x86_64.musllinux_1_1_x86_64.whl",
		"ea6cc5d87b033cf0aedfbc8f9549a908cae6c50ac31f1698188fa48a74524b54"),
}
# GitHub packs these on demand and may pack them differently one day, so the SHA-256 is of the unpacked files (treeHash).
SOURCES = {
	"dizione": ("https://github.com/n4ze3m/dizione/archive/8cd889e4de7be6bd1dd2e6891344a0729fa14dd4.tar.gz",
		"207deb57969e8d4a998fc7714291aac98eed42883420afe4dffd1f84240cfe08"),
	"sonic": ("https://github.com/waywardgeek/sonic/archive/b93885dcb70aae50c6f76b0fe4e0868f029a077e.tar.gz",
		"7482636b7e21eea16557b3c99089b0962a451e70e65542bc5476d2c246c55e76"),
	"quickjs": ("https://github.com/quickjs-ng/quickjs/archive/1be9d97be830a174ac53ff64fa3d819d264c62df.tar.gz",  # v0.19.0
		"416b570fa0f509796f13a8de33155b60e59825431a68b56936de8e96a3c706c2"),
	"espeak-ng-1.52.0": ("https://github.com/espeak-ng/espeak-ng/archive/refs/tags/1.52.0.tar.gz",
		"ae9639bcad48fa126e851b5db28d351f35515bc5ee73acf44f84f1e8bc1c717a"),
}


def download(name):
	"""The path of a downloaded file; one of FILES is checked."""
	url, sha = FILES.get(name) or (SOURCES[name][0], None)
	path = DOWNLOADS / (url.rsplit("/", 1)[1] if sha else f"{name}.tar.gz")
	if not path.exists():
		print("downloading", path.name, flush=True)
		part = path.with_name(path.name + ".part")
		with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:
			shutil.copyfileobj(r, f, 1 << 20)
			if r.length:  # what is still to come: the connection was cut
				sys.exit(f"{path.name}: the download was cut, start the script again")
		part.rename(path)
	if sha:
		with open(path, "rb") as f:
			found = hashlib.file_digest(f, "sha256").hexdigest()
		if found != sha:
			path.rename(path.with_name(path.name + ".wrong"))
			sys.exit(f"{path.name} is not the expected file: SHA-256 {found} instead of {sha}")
	return path


def treeHash(folder):
	"""One SHA-256 for the names and contents of all files in a folder."""
	h = hashlib.sha256()
	for f in sorted((f for f in folder.rglob("*") if f.is_file() and not f.is_symlink()), key=lambda f: f.relative_to(folder).as_posix()):
		h.update(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(folder).as_posix()}\n".encode())
	return h.hexdigest()


def unzip(name, folder):
	with zipfile.ZipFile(download(name)) as z:
		z.extractall(folder)


def source(name, folder):
	"""Unpack one of SOURCES without its top folder, and check it."""
	inside = folder.with_name(folder.name + ".unpacking")
	shutil.rmtree(inside, ignore_errors=True)
	with tarfile.open(download(name)) as t:
		t.extractall(inside, filter="data")
	top, = inside.iterdir()
	found, sha = treeHash(top), SOURCES[name][1]
	if found != sha:
		sys.exit(f"{name}: the source is not the expected one: {found} instead of {sha}")
	top.rename(folder)
	inside.rmdir()


def fromArch(name, member, target):
	"""Copy one library out of an Arch Linux package."""
	path = download(name)
	try:
		from compression import zstd  # Python 3.14
		data = zstd.decompress(path.read_bytes())
	except ImportError:
		data = subprocess.run(["zstd", "-dc", path], check=True, stdout=subprocess.PIPE).stdout
	with tarfile.open(fileobj=io.BytesIO(data)) as t:
		target.write_bytes(t.extractfile("usr/lib/" + member).read())  # follows the links to the real file
	target.chmod(0o755)


def lib(d):
	for name in ("onnxruntime", "protobuf", "flatbuffers", "packaging", "tiny_voca_ru"):
		unzip(name, d)
	# dizione is published as source only
	source("dizione", d / "source")
	shutil.copytree(d / "source/src/dizione", d / "dizione")
	info = d / "dizione-0.1.0.dist-info"
	(info / "licenses").mkdir(parents=True)
	shutil.copy(d / "source/LICENSE", info / "licenses")
	(info / "METADATA").write_text("Metadata-Version: 2.4\nName: dizione\nVersion: 0.1.0\nLicense: Apache-2.0\nLicense-File: LICENSE\n", encoding="utf-8")
	shutil.rmtree(d / "source")


def lib2(d):  # joblib and segments are not here: addon/lib has small stand-ins
	for name in ("attrs", "cloudpickle", "dlinfo", "espeakng_loader", "num2words", "phonemizer", "typing_extensions"):
		unzip(name, d)


def ortCp314(d):
	with zipfile.ZipFile(download("onnxruntime-cp314")) as z:
		name = "onnxruntime_pybind11_state.cpython-314-x86_64-linux-gnu.so"
		(d / name).write_bytes(z.read("onnxruntime/capi/" + name))


def windowsSources(d):
	with tarfile.open(download("rubberband-src")) as t:
		t.extractall(d, filter="data")
	with tarfile.open(download("espeak-arz-src")) as t:
		t.extractall(d / "arz", filter="data")
	for name in ("sonic", "quickjs", "espeak-ng-1.52.0"):
		source(name, d / name)


def cc(output, *arguments):
	subprocess.run([os.environ.get("CC", "cc"), "-O2", "-fPIC", "-shared", "-s", "-DNDEBUG", "-w", *map(str, arguments), "-lm", "-o", str(output)], check=True)


def licenses(d, *names):
	for name in names:
		shutil.copy(ROOT / "native-linux/licenses" / name, d)


def nativeSpeed(d):
	fromArch("rubberband", "librubberband.so.3", d / "librubberband.so.3")
	fromArch("fftw", "libfftw3.so.3", d / "libfftw3.so.3")
	fromArch("libsamplerate", "libsamplerate.so.0", d / "libsamplerate.so.0")
	cc(d / "libsonic.so.0", BUILD / "win/src/sonic/sonic.c")
	licenses(d, "README.txt", "LICENSE-rubberband", "LICENSE-fftw", "LICENSE-libsamplerate", "LICENSE-sonic")


def nativeArz(d):
	src = BUILD / "win/src/arz/src"
	leaveOut = {"mbrowrap.c", "compilembrola.c", "sPlayer.c", "synth_mbrola.c", "event.c", "fifo.c", "espeak_command.c"}  # as in native-windows/build.sh
	include = d / "include"
	include.mkdir()
	shutil.copy(ROOT / "native-windows/espeak/config.h", include)  # not that folder itself: its other headers are for Windows
	cc(d / "libespeak-arz.so", "-std=gnu11", "-fwrapv", "-D_GNU_SOURCE", "-fvisibility=hidden", "-DLIBESPEAK_NG_EXPORT=1", '-DPATH_ESPEAK_DATA="."',
		f"-I{include}", f"-I{src / 'include'}", f"-I{src / 'ucd-tools/src/include'}",
		*sorted(f for f in (src / "libespeak-ng").glob("*.c") if f.name not in leaveOut), *sorted((src / "ucd-tools/src").glob("*.c")))
	shutil.rmtree(include)
	licenses(d, "README-espeak-arz.txt", "LICENSE-espeak-arz")


def zig(d):
	unzip("ziglang", d)
	program = d / "ziglang/zig"
	program.chmod(program.stat().st_mode | stat.S_IXUSR)


def windowsLibraries(d):
	env = dict(os.environ, ZIG=str(BUILD / "win/zig/ziglang/zig"))
	subprocess.run(["sh", ROOT / "native-windows/build.sh", BUILD / "win/src", d], check=True, env=env)
	missing = {"espeak-arz.dll", "espeak-ng.dll", "rubberband.dll", "sonic.dll", "tvfjs.dll"} - {f.name for f in d.iterdir()}
	if missing:
		sys.exit(f"not built: {', '.join(sorted(missing))}")


PARTS = (  # folder in build/, what fills it
	("lib", lib), ("lib2", lib2), ("dl-vanya/src", lambda d: unzip("tiny_vanya", d)), ("ort-cp314", ortCp314),
	("win/ort", lambda d: unzip("onnxruntime-win", d)), ("win/protobuf", lambda d: unzip("protobuf-win", d)),
	("win/numpy", lambda d: unzip("numpy-win", d)), ("win/sndfile", lambda d: unzip("soundfile-win", d)),
	("win/src", windowsSources), ("native-speed", nativeSpeed), ("native-arz", nativeArz), ("win/zig", zig), ("win/out", windowsLibraries),
)

if __name__ == "__main__":
	todo = [(folder, fill) for folder, fill in PARTS if not (BUILD / folder).exists()]
	if todo:
		DOWNLOADS.mkdir(parents=True, exist_ok=True)
		if len(todo) == len(PARTS):
			with ThreadPoolExecutor(4) as pool:
				list(pool.map(download, [*FILES, *SOURCES]))
	for folder, fill in PARTS:
		if (folder, fill) not in todo:
			print(f"build/{folder} is there already")
			continue
		print(f"build/{folder}", flush=True)
		# Filled beside its place and then renamed, so that a folder with the right name is always complete.
		part = BUILD / (folder + ".part")
		shutil.rmtree(part, ignore_errors=True)
		part.mkdir(parents=True)
		fill(part)
		part.rename(BUILD / folder)
	print("Done. Now: python3 scripts/build_addon.py .")
