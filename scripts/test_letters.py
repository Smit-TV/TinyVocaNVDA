import sys, wave
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
eng = E.Engine(); OUT = sys.argv[2]
def dur(text, vid, **kw): return sum(len(c) for c in eng.synthesize(text, E.VOICES_BY_ID[vid], **kw)) / 2 / E.SAMPLE_RATE
en = dict((c, dur(c, "en-F2")) for c in "abcdefghijklmnopqrstuvwxyzABZ.,!?@#$%&*()-_/1")
ru = dict((c, dur(c, "ru-F")) for c in "абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБЯ")
print("EN silent:", [c for c, d in en.items() if d == 0]); print("EN durs:", {c: round(d, 2) for c, d in list(en.items())[:10]})
print("RU silent:", [c for c, d in ru.items() if d == 0]); print("RU durs:", {c: round(d, 2) for c, d in list(ru.items())[:10]})
def save(name, chunks):
    with wave.open(f"{OUT}/{name}", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(E.SAMPLE_RATE); w.writeframes(b"".join(chunks))
gap = E.silence(250)
save("letters_en_ru.wav", [c + gap for t, v in [("a", "en-F2"), ("b", "en-F2"), ("w", "en-F2"), ("z", "en-F2"), ("б", "ru-F"), ("ж", "ru-F"), ("щ", "ru-F"), ("ы", "ru-F")] for c in eng.synthesize(t, E.VOICES_BY_ID[v])])
txt = "Screen readers convert on-screen text into speech, so a blind user can navigate documents and applications using only the keyboard."
for sp in (3.0, 4.5, 6.0):
    save(f"speed_{sp:.1f}x_en-a000.wav", list(eng.synthesize(txt, E.VOICES_BY_ID["en-a000"], speed=sp)))
ru_txt = "Экранный диктор превращает текст на экране в речь, и незрячий человек может работать с документами только с клавиатуры."
save("speed_3.0x_ru-F.wav", list(eng.synthesize(ru_txt, E.VOICES_BY_ID["ru-F"], speed=3.0)))
# all voices demo with names
parts = []
for v in E.availableVoices():
    line = (f"This is {v.name.split(' (')[0]}, {v.gender} voice. Link, Downloads. Button, Submit." if v.language == "en"
            else f"Это русский {'женский' if v.gender == 'female' else 'мужской'} голос. Ссылка, Загрузки. Кнопка, Отправить.")
    parts += list(eng.synthesize(line, v)) + [E.silence(500)]
save("all_voices.wav", parts)
print("ok")
