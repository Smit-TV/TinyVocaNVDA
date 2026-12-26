import sys, time, statistics, wave
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
eng = E.Engine(); OUT = sys.argv[2]
F, M = E.VOICES_BY_ID["ru-vanyaF1"], E.VOICES_BY_ID["ru-vanyaM1"]
eng.warmUp([F, M])
for phrase in ["кнопка", "б", "Файл, меню, Создать", "Мы обновили API, и теперь приложение работает в Windows."]:
    ts = []
    for _ in range(10):
        t = time.perf_counter(); next(iter(eng.synthesize(phrase, F))); ts.append(time.perf_counter() - t)
    print(f"vanya first chunk {phrase[:28]!r:32} {statistics.median(ts)*1000:6.1f} ms")
for edge in ["", "...", "😀", "12345", "hello world", "ъ", "ь", "й", "Ё", "x" * 3000, "слово " * 400, "Ты купил ^хлеб?", "з+амок и зам+ок"]:
    try:
        n = sum(len(c) for c in eng.synthesize(edge, F)); print(f"edge {edge[:14]!r:18} ok {n/2/24000:.2f}s")
    except Exception as e:
        print(f"edge {edge[:14]!r:18} ERROR {type(e).__name__}: {e}")
for sp in (0.5, 3.0, 6.0):
    n = sum(len(c) for c in eng.synthesize("Проверка скорости речи.", F, speed=sp)); print(f"speed {sp}: {n/2/24000:.2f}s")
def save(name, chunks):
    with wave.open(f"{OUT}/{name}", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(chunks))
txt = "Здравствуйте! Это Тини Ваня. Ссылка, Загрузки. Кнопка, Отправить. Мы обновили API, и теперь приложение работает в Windows и на iPhone. Встреча в 15:30, 14 марта."
for v in (F, M):
    save(f"vanya_{v.id}.wav", list(eng.synthesize(txt, v)))
save("vanya_F1_3x.wav", list(eng.synthesize(txt, F, speed=3.0)))
gap = E.silence(250)
save("vanya_letters.wav", [c + gap for t in "абвйъьщы" for c in eng.synthesize(t, F)])
print("ok")
