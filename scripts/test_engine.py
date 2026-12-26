import sys, time, statistics, wave
sys.path[:0] = [sys.argv[1] + "/../../scripts/fakenvda", sys.argv[1]]
t = time.perf_counter()
from synthDrivers._tinyVocaFast import engine as E, textprep as T
print(f"import: {(time.perf_counter()-t)*1000:.0f} ms, ort {E.ort.__version__}, numpy {E.np.__version__} from {E.np.__file__[:40]}")
eng = E.Engine()
t = time.perf_counter(); eng.warmUp([v for v in E.availableVoices() if v.language in ('en', 'ru')][:4]); print(f"warmUp all: {(time.perf_counter()-t)*1000:.0f} ms")
out = sys.argv[2]
tests = {"en": "Hello! This is tiny voca. Link, Downloads. Button, Submit. It costs $3.50 on 12/15/2026.",
         "ru": "Привет! Это Tiny Voca. Ссылка, Загрузки. Кнопка, Отправить. Встреча в 15:30, 14 марта."}
for v in E.availableVoices():
    if v.language not in tests: continue  # the other languages have their own test
    pcm = b"".join(eng.synthesize(tests[v.language], v))
    with wave.open(f"{out}/{v.id}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(E.SAMPLE_RATE); w.writeframes(pcm)
    print(f"{v.id:8} {v.name:30} {len(pcm)/2/E.SAMPLE_RATE:5.2f}s")
# latency of first chunk for short phrases
for vid, phrase in [("en-F2", "button"), ("en-a000", "button"), ("ru-F", "кнопка"), ("en-F2", "a"), ("ru-M", "Файл, меню, Создать")]:
    v = E.VOICES_BY_ID[vid]; ts = []
    for _ in range(20):
        t = time.perf_counter(); next(iter(eng.synthesize(phrase, v))); ts.append(time.perf_counter() - t)
    print(f"first chunk {vid:8} {phrase!r:24} {statistics.median(ts)*1000:6.1f} ms")
print(T.splitByScript("Open the файл menu, затем press Ctrl+S 2 раза.", lambda script: script or "en"))
# extreme speeds / edge inputs must not raise
for sp in (0.25, 4.0, 8.0):
    n = sum(len(c) for c in eng.synthesize("Testing speed.", E.VOICES_BY_ID["en-F2"], speed=sp)); print("speed", sp, n//2/E.SAMPLE_RATE, "s")
for edge in ["", "   ", "...", "!!!", "—", "😀", "12345", "a" * 3000, "слово " * 400, "x"]:
    try:
        n = sum(len(c) for c in eng.synthesize(edge, E.VOICES_BY_ID["ru-F" if T.wordScript(edge) == "Cyrillic" else "en-F2"]))
        print(f"edge {edge[:12]!r:16} ok {n//2/E.SAMPLE_RATE:.2f}s")
    except Exception as e:
        print(f"edge {edge[:12]!r:16} ERROR {type(e).__name__}: {e}")
