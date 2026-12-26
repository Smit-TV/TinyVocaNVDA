import sys, numpy as np, wave
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
import onnxruntime as ort, tiny_vanya.text as T
eng = E.Engine(); fe = eng._frontend(E.VOICES_BY_ID["ru-vanyaF1"])
models = {"int8": sys.argv[2], "fp32": sys.argv[3]}
sess = {k: ort.InferenceSession(p, providers=["CPUExecutionProvider"]) for k, p in models.items()}
HOP = 256
def run(s, ids, st, voice, pitch=-3*0.05776, speed=1.2):
    feed = {"tokens": np.array([ids], np.int64), "stress": np.array([st], np.int64), "voice": np.array([voice], np.int64),
            "speed": np.array([speed], np.float32), "pitch_shift": np.array([0.0], np.float32),
            "pitch_range": np.array([1.0], np.float32), "pitch_offset": np.full((1, len(ids)), pitch, np.float32)}
    a, d, _ = s.run(None, feed); return a[0], d[0]
def hf(seg):
    # share of energy above 3.5 kHz, and how long it stays high: z = long noise, d = short burst
    if len(seg) < 64: return 0.0, 0.0
    sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2; f = np.fft.rfftfreq(len(seg), 1 / 24000)
    return float(sp[f > 3500].sum() / (sp.sum() + 1e-12)), len(seg) / 24
WORDS = ["зима", "звонок", "Загрузки", "заказ", "язык", "казак", "зубы", "газета", "сама", "дома"]
TARGET = {"з": 26, "с": 25, "д": 20}
out = []
for w in WORDS:
    ph = T.phonemize(w + ".", pronunciations=fe._pronunciations, frontend_name=fe._name)
    ids, st = list(ph.ids), list(ph.stress)
    line = f"{w:10}"
    for k, s in sess.items():
        for voice in (0, 1):
            a, d = run(s, ids, st, voice)
            starts = np.concatenate([[0], np.cumsum(d)]) * HOP
            res = []
            for i, t in enumerate(ids):
                if t in (26, 25, 20):
                    seg = a[int(starts[i]):int(starts[i + 1])]
                    r, ms = hf(seg); res.append(f"{ {26:'z',25:'s',20:'d'}[t]}:{r:.2f}/{ms:.0f}ms")
            line += f" | {k} {'F1' if voice == 0 else 'M1'} " + " ".join(res)
            if w == "зима": out.append(a)
    print(line)
with wave.open(sys.argv[4], "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    gap = np.zeros(7200, np.float32)
    f.writeframes((np.clip(np.concatenate([x for a in out for x in (a, gap)]), -1, 1) * 32767).astype("<i2").tobytes())
print("--- F1 initial z, HF share, by settings (fp32)")
s = sess["fp32"]
for w in ["звонок", "Загрузки", "заказ", "зубы", "зима", "газета"]:
    ph = T.phonemize(w + ".", pronunciations=fe._pronunciations, frontend_name=fe._name); ids, st = list(ph.ids), list(ph.stress)
    zs = [i for i, t in enumerate(ids) if t in (26, 61, 43)]
    line = f"{w:10} ids {[T.frontend_symbols(fe._name)[ids[i]] for i in zs]}"
    for sp in (1.0, 1.2):
        for pitch in (0.0, -3 * 0.05776):
            a, d = run(s, ids, st, 0, pitch, sp); starts = np.concatenate([[0], np.cumsum(d)]) * HOP
            r = [hf(a[int(starts[i]):int(starts[i + 1])])[0] for i in zs]
            line += f" | sp{sp} p{pitch:+.2f}: " + ",".join(f"{x:.2f}" for x in r)
    print(line)
