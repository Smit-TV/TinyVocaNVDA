"""Build addon/synthDrivers/_tinyVocaFast/catalog.json: every voice package with its Hugging Face
revision and, for every file, its size and SHA-256 (from the LFS pointer, or by downloading it)."""
import hashlib, json, sys, urllib.request
from pathlib import Path

OUT = Path(sys.argv[1])

# id: repo, revision, files {path in repo: file name in the package}, and the package's metadata.
PACKAGES = {
	"en-phonemizer": dict(repo="n4ze3m/tiny-voca", rev="5fe06641d0afecb3c04bc9faca2cf64d9b2b1600", hidden=True,
		language="en", name="English pronunciation dictionary (dizione)", license="Apache-2.0; CMUdict and homograph data, see sources.json",
		files={"phonemizer/" + f: "phonemizer/" + f for f in
			["align.json", "g2p.json", "g2p.npz", "homographs.json", "lexicon.json", "lexicon.tsv", "sources.json", "LICENSE.cmudict", "LICENSE.homograph-data"]}),
	"en-tinyvoca": dict(repo="n4ze3m/tiny-voca", rev="5fe06641d0afecb3c04bc9faca2cf64d9b2b1600", requires=["en-phonemizer"],
		language="en", name="English: tiny-voca (F2, M2)", license="Apache-2.0", frontend="en",
		files={"onnx/model.onnx": "model.onnx", "config.json": "config.json", "LICENSE": "LICENSE"},
		voices=[["en-F2", "English F2 (female)", "female", 0], ["en-M2", "English M2 (male)", "male", 1]]),
	"en-styles": dict(repo="oddadmix/tiny-voca-english", rev="fdc1245c29917d7fc71192ebf7103370ca2a3195", requires=["en-phonemizer"],
		language="en", name="English: tiny-voca-english, 8 styles", license="Apache-2.0", frontend="en",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json", "LICENSE": "LICENSE"},
		voices=[["en-a000", "English Assistant (female)", "female", 0], ["en-am6", "English Assistant (male)", "male", 1],
			["en-nf2", "English News (female)", "female", 2], ["en-nm2", "English News (male)", "male", 3],
			["en-sf1", "English Story (female)", "female", 4], ["en-sm3", "English Story (male)", "male", 5],
			["en-pf4", "English Promo (female)", "female", 6], ["en-pm2", "English Promo (male)", "male", 7]]),
	"en-micro": dict(repo="oddadmix/micro-voca-english", rev="6656fde34e341069bf168724e19e4044bd733fb3", requires=["en-phonemizer"],
		language="en", name="English: micro-voca-english, 8 styles (smaller model)", license="Apache-2.0", frontend="en",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json", "LICENSE": "LICENSE"},
		voices=[["en-micro-a000", "English Micro Assistant (female)", "female", 0], ["en-micro-am6", "English Micro Assistant (male)", "male", 1],
			["en-micro-nf2", "English Micro News (female)", "female", 2], ["en-micro-nm2", "English Micro News (male)", "male", 3],
			["en-micro-sf1", "English Micro Story (female)", "female", 4], ["en-micro-sm3", "English Micro Story (male)", "male", 5],
			["en-micro-pf4", "English Micro Promo (female)", "female", 6], ["en-micro-pm2", "English Micro Promo (male)", "male", 7]]),
	"en-sobbie": dict(repo="PatnaikAshish/SobbieTTS", rev="6b6132c6d34b5fc163d8f5553580678a60532ac3", requires=["en-phonemizer"],
		language="en", name="English: SobbieTTS (F, M)", license="Apache-2.0", frontend="en",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json"},
		voices=[["en-sobbieF", "English Sobbie (female)", "female", 0], ["en-sobbieM", "English Sobbie (male)", "male", 1]]),
	"ru-tinyvoca": dict(repo="egnch/tiny-voca-ru", rev="406538817cc365e55b6571c12b81ca74e4cb878c",
		language="ru", name="Русский: tiny-voca-ru (F, M)", license="Apache-2.0", frontend="ru",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json", "LICENSE": "LICENSE", "NOTICE": "NOTICE"},
		voices=[["ru-F", "Русский, женский (F)", "female", 0], ["ru-M", "Русский, мужской (M)", "male", 1]]),
	"ru-vanya-f1": dict(repo="region23/tiny-vanya", rev="4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20",
		language="ru", name="Русский: Tiny Vanya, женский (F1)", license="Dialogs OpenRAIL (use restrictions)", frontend="vanya", bilingual=True,
		files={"web/v0.4.2/f1.onnx": "model.onnx", "onnx/f1.json": "model.json", "LICENSE": "LICENSE",
			"LICENSE-Dialogs-OpenRAIL.md": "LICENSE-Dialogs-OpenRAIL.md", "NOTICE": "NOTICE"},
		voices=[["ru-vanyaF1", "Tiny Vanya, женский (F1)", "female", 0]]),
	"ru-vanya-m1": dict(repo="region23/tiny-vanya", rev="4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20",
		language="ru", name="Русский: Tiny Vanya, мужской (M1)", license="Dialogs OpenRAIL (use restrictions)", frontend="vanya", bilingual=True,
		files={"web/v0.4.2/m1.onnx": "model.onnx", "onnx/m1.json": "model.json", "LICENSE": "LICENSE",
			"LICENSE-Dialogs-OpenRAIL.md": "LICENSE-Dialogs-OpenRAIL.md", "NOTICE": "NOTICE"},
		voices=[["ru-vanyaM1", "Tiny Vanya, мужской (M1)", "male", 1]]),
	"fr-tinyvoca": dict(repo="DanielSuncost/tiny-voca-fr", rev="d64bedcddfbe06f6d7f74f127fef29499a58e0c0",
		language="fr", name="Français: tiny-voca-fr (FR_F1, FR_M1)", license="Apache-2.0", frontend="fork:fr",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json", "LICENSE": "LICENSE"},
		voices=[["fr-F1", "Français, femme (FR_F1)", "female", 0], ["fr-M1", "Français, homme (FR_M1)", "male", 1]]),
	"es-tinyvoca": dict(repo="marcosmaceo/tiny-voca-es", rev="9898eaef9b245d7a5240156eed919ee1bd2a9b84",
		language="es", name="Español: tiny-voca-es (F2, M2)", license="Apache-2.0", frontend="fork:es",
		files={"tiny-voca-es.onnx": "model.onnx", "tiny-voca-es.json": "model.json"},
		voices=[["es-F2", "Español, mujer (F2)", "female", 0], ["es-M2", "Español, hombre (M2)", "male", 1]]),
	"nl-tinyvoca": dict(repo="xxy998/tiny-voca-nl", rev="ba761f35b72b76d473af2f1daea079944601c69f",
		language="nl", name="Nederlands: tiny-voca-nl (Alex)", license="Apache-2.0", frontend="fork:nl",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json", "LICENSE": "LICENSE"},
		voices=[["nl-alex", "Nederlands, Alex", "", 0]]),
	"tr-tinyvoca": dict(repo="oddadmix/tiny-voca-turkish", rev="857b4d0948d654a0f9d486d87d8c1c0a98ca8775",
		language="tr", name="Türkçe: tiny-voca-turkish (kadın, erkek)", license="Apache-2.0", frontend="fork:tr",
		files={"onnx/model.onnx": "model.onnx", "onnx/model.json": "model.json", "LICENSE": "LICENSE"},
		voices=[["tr-female", "Türkçe, kadın", "female", 1], ["tr-male", "Türkçe, erkek", "male", 0]]),
	"si-tinyvoca": dict(repo="eminduperera/tiny-voca-sinhala", rev="c54a456ed65ac8173a666a69b81d99c4ac882dd6",
		language="si", name="සිංහල (Sinhala): tiny-voca-sinhala (F1, M1)", license="GPL-3.0", frontend="fork:si",
		files={"tiny-voca-si.onnx": "model.onnx", "tiny-voca-si.json": "model.json"},
		voices=[["si-F1", "සිංහල, female (F1)", "female", 1], ["si-M1", "සිංහල, male (M1)", "male", 0]]),
	"lg-tinyvoca": dict(repo="henryhale/tiny-voca-lg", rev="e9af16e91b2839fed080035fba85af0e058ea9c8",
		language="lg", name="Luganda: tiny-voca-lg (F2, M2)", license="CC BY-SA 4.0 (weights), Apache-2.0 (code)", frontend="fork:lg",
		files={"model.onnx": "model.onnx", "model.json": "model.json"},
		voices=[["lg-F2", "Luganda, female (F2)", "female", 0], ["lg-M2", "Luganda, male (M2)", "male", 1]]),
}

def tree(repo, rev):
	with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/tree/{rev}?recursive=1", timeout=60) as r:
		return {e["path"]: e for e in json.load(r) if e.get("type") == "file"}

trees = {}
catalog = {"format": 1, "packages": {}}
for pid, p in PACKAGES.items():
	key = (p["repo"], p["rev"])
	if key not in trees:
		trees[key] = tree(*key)
	files = []
	for src, dest in p["files"].items():
		entry = trees[key][src]
		if entry.get("lfs"):
			sha, size = entry["lfs"]["oid"], entry["lfs"]["size"]
		else:
			with urllib.request.urlopen(f"https://huggingface.co/{p['repo']}/resolve/{p['rev']}/{src}", timeout=120) as r:
				data = r.read()
			sha, size = hashlib.sha256(data).hexdigest(), len(data)
		files.append({"src": src, "dest": dest, "size": size, "sha256": sha})
	out = {k: v for k, v in p.items() if k != "files"}
	out["files"] = files
	out["size"] = sum(f["size"] for f in files)
	catalog["packages"][pid] = out
	print(f"{pid:14} {out['size']/1e6:7.1f} MB  {len(files)} files")
OUT.write_text(json.dumps(catalog, ensure_ascii=False, indent="\t") + "\n", encoding="utf-8")
