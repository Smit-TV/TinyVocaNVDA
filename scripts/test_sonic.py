import sys, time, statistics, wave
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
OUT = sys.argv[2]; eng = E.Engine()
print("sonic:", E.SONIC.available, E.SONIC.path)
def save(name, chunks):
    with wave.open(f"{OUT}/{name}", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(chunks))
EN = "Screen readers convert on-screen text into speech, so a blind user can navigate documents and applications using only the keyboard. Link, Downloads. Button, Submit."
RU = "Экранный диктор превращает текст на экране в речь, и незрячий человек может работать с документами только с клавиатуры. Ссылка, Загрузки. Кнопка, Отправить."
for vid, text in [("en-a000", EN), ("ru-F", RU), ("ru-vanyaF1", RU)]:
    v = E.VOICES_BY_ID[vid]; base = sum(len(c) for c in eng.synthesize(text, v)) / 48000
    for sp in (2.0, 3.0, 4.5, 6.0):
        a = list(eng.synthesize(text, v, speed=sp)); b = list(eng.synthesize(text, v, sonicSpeed=sp))
        save(f"cmp_{vid}_{sp:.1f}x_model.wav", a); save(f"cmp_{vid}_{sp:.1f}x_sonic.wav", b)
        print(f"{vid:10} {sp}x: 1x={base:.1f}s model={sum(map(len,a))/48000:.2f}s sonic={sum(map(len,b))/48000:.2f}s")
# latency overhead of Sonic on a short word
v = E.VOICES_BY_ID["en-F2"]
for sp, kw in [("model 3x", dict(speed=3.0)), ("sonic 3x", dict(sonicSpeed=3.0))]:
    ts = []
    for _ in range(30):
        t = time.perf_counter(); next(iter(eng.synthesize("button", v, **kw))); ts.append(time.perf_counter() - t)
    print(f"first chunk 'button' {sp}: {statistics.median(ts)*1000:.1f} ms")
import numpy as np
w = np.random.default_rng(0).standard_normal(24000).astype(np.float32) * 0.1
ts = []
for _ in range(30):
    t = time.perf_counter(); E.SONIC.speedUp(w, 3.0); ts.append(time.perf_counter() - t)
print(f"sonic alone, 1 s of audio at 3x: {statistics.median(ts)*1000:.2f} ms")
