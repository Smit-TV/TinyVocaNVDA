import sys, time, statistics, wave
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
exec(open(sys.argv[3]).read().split("def pad_sonic")[0].split("from _tinyVocaFast")[1].split("\n", 1)[1])
OUT = sys.argv[2]; eng = E.Engine()
def save(name, chunks):
    with wave.open(f"{OUT}/{name}", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(chunks))
import numpy as np
def spikes(chunks): return sum(hf_spikes(np.frombuffer(c, "<i2").astype(np.float32) / 32768) for c in chunks)
EN = "Screen readers convert on-screen text into speech, so a blind user can navigate documents and applications using only the keyboard. Link, Downloads. Button, Submit."
RU = "Экранный диктор превращает текст на экране в речь, и незрячий человек может работать с документами только с клавиатуры. Ссылка, Загрузки. Кнопка, Отправить."
for vid, text in [("en-a000", EN), ("ru-F", RU), ("ru-vanyaF1", RU)]:
    v = E.VOICES_BY_ID[vid]; src = spikes(list(eng.synthesize(text, v)))
    for sp in (2.0, 3.0, 4.5, 6.0):
        a = list(eng.synthesize(text, v, speed=sp)); b = list(eng.synthesize(text, v, stretchSpeed=sp))
        save(f"new_{vid}_{sp:.1f}x_stretch.wav", b)
        print(f"{vid:10} {sp}x: spikes 1x {src:2}, model {spikes(a):2}, stretch {spikes(b):2}; length stretch {sum(map(len,b))/48000:.2f}s")
v = E.VOICES_BY_ID["en-F2"]
for name, kw in [("no speed-up", {}), ("stretch 3x", dict(stretchSpeed=3.0))]:
    ts = []
    for _ in range(30):
        t = time.perf_counter(); next(iter(eng.synthesize("button", v, **kw))); ts.append(time.perf_counter() - t)
    print(f"first chunk 'button' {name}: {statistics.median(ts)*1000:.1f} ms")
w = np.random.default_rng(0).standard_normal(24000).astype(np.float32) * 0.1
ts = []
for _ in range(20):
    t = time.perf_counter(); E.stretch(w, 3.0); ts.append(time.perf_counter() - t)
print(f"stretch alone, 1 s of audio at 3x: {statistics.median(ts)*1000:.2f} ms")
for e in ["", "a", "x" * 3000]:
    n = sum(len(c) for c in eng.synthesize(e, v, stretchSpeed=6.0)); print(f"edge {e[:8]!r} ok {n/48000:.2f}s")
