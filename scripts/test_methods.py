import sys, time, statistics
sys.path.insert(0, sys.argv[1] + "/scripts/fakenvda"); sys.path.insert(0, sys.argv[2])
import nvwave
fed = []
orig = nvwave.WavePlayer.feed
def feed(self, data, *a, **k):
    fed.append(len(data)); return orig(self, data, *a, **k)
nvwave.WavePlayer.feed = feed
from synthDrivers.tinyVocaFast import SynthDriver
from speech.commands import IndexCommand
from synthDrivers._tinyVocaFast import speedup, engine as E
s = SynthDriver()
print("available:", list(s.availableSpeedmethods), "default:", s.speedMethod)
for m, info in s.availableSpeedmethods.items(): print("  ", m, "=", info.displayName)
TXT = "Экранный диктор превращает текст на экране в речь, и незрячий человек может работать только с клавиатуры."
s.voice = "ru-F"; s.rate = 100
for m in s.availableSpeedmethods:
    s.speedMethod = m
    for boost in (False, True):
        s.rateBoost = boost
        fed.clear(); s.speak([TXT, IndexCommand(1)]); time.sleep(2.5)
        print(f"{m:16} boost={boost!s:5} speeds={tuple(round(x,2) for x in s._speeds(100))} audio={sum(fed)/48000:.2f}s")
eng = E.Engine(); v = E.VOICES_BY_ID["en-F2"]
for m in s.availableSpeedmethods:
    ts = []
    for _ in range(20):
        t = time.perf_counter(); next(iter(eng.synthesize("button", v, stretchSpeed=3.0, method=m))); ts.append(time.perf_counter() - t)
    print(f"first chunk 'button' 3x {m:16} {statistics.median(ts)*1000:.1f} ms")
for m in s.availableSpeedmethods:
    for e in ["", "a", "б", "x" * 2000]:
        n = sum(len(c) for c in eng.synthesize(e, v, stretchSpeed=6.0, method=m))
    print(f"edge cases {m}: ok")
s.speedMethod = "nonsense"; print("invalid value ignored ->", s.speedMethod)
s.terminate(); print("terminated OK")
