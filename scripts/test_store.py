import os, sys, time, json, shutil
from pathlib import Path
DATA = Path(sys.argv[2]); os.environ["TINY_VOCA_FAST_DATA"] = str(DATA)
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import voicestore as S
shutil.rmtree(DATA, ignore_errors=True)
print("data dir:", S.dataDir(), "| installed:", S.installed())
print("en-styles needs:", S.required("en-styles"), "download", S.downloadSize("en-styles") // 10**6, "MB")
# 1) cancel half way
seen = []
def prog(done, total): seen.append((done, total))
try:
    S.install("en-micro", prog, cancelled=lambda: len(seen) > 20)
except S.Cancelled:
    print("1) cancelled after", seen[-1][0] // 1000, "KB; installed:", S.installed(), "| partial dirs:", sorted(p.name for p in DATA.iterdir()))
# 2) resume: files finished earlier are reused
seen.clear(); t = time.time(); S.install("en-micro", prog)
print(f"2) en-micro installed in {time.time()-t:.1f}s, progress calls {len(seen)}, last {seen[-1]}; installed:", S.installed())
# 3) a corrupted file is refused
bad = dict(S.catalog()["en-tinyvoca"]); f0 = dict(bad["files"][2]); f0["sha256"] = "0" * 64; bad["files"] = [f0]
S.catalog()["broken"] = dict(bad, voices=[])
try:
    S.install("broken"); print("3) BROKEN ACCEPTED")
except S.DownloadError as e:
    print("3) refused:", str(e)[:80], "| installed broken:", S.isInstalled("broken"))
del S.catalog()["broken"]; shutil.rmtree(DATA / "broken.partial", ignore_errors=True)
# 4) everything else
for p in S.catalog():
    if not S.catalog()[p].get("hidden"):
        t = time.time(); S.install(p); print(f"4) {p:12} ok {time.time()-t:5.1f}s")
print("installed:", S.installed())
# 5) removal keeps the dictionary while an English package needs it
print("5) remove en-micro ->", S.remove("en-micro"), "| phonemizer still:", S.isInstalled("en-phonemizer"))
