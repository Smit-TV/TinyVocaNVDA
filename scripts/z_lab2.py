import sys, numpy as np, wave
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
import onnxruntime as ort, tiny_vanya.text as T
eng = E.Engine(); fe = eng._frontend(E.VOICES_BY_ID["ru-vanyaF1"])
s = ort.InferenceSession(sys.argv[2], providers=["CPUExecutionProvider"]); HOP = 256
SYM = T.frontend_symbols(fe._name)
print("specials:", [(i, SYM[i]) for i in range(0, 12)], "SP =", T.SP, "PAD =", T.PAD)
def run(ids, st, voice=0):
    feed = {"tokens": np.array([ids], np.int64), "stress": np.array([st], np.int64), "voice": np.array([voice], np.int64),
            "speed": np.array([1.2], np.float32), "pitch_shift": np.array([0.0], np.float32),
            "pitch_range": np.array([1.0], np.float32), "pitch_offset": np.full((1, len(ids)), -3*0.05776, np.float32)}
    a, d, _ = s.run(None, feed); return a[0], d[0]
def hf(seg):
    sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2; f = np.fft.rfftfreq(len(seg), 1 / 24000)
    return float(sp[f > 3500].sum() / (sp.sum() + 1e-12))
def zshare(ids, st, voice=0):
    a, d = run(ids, st, voice); starts = np.concatenate([[0], np.cumsum(d)]) * HOP
    return [round(hf(a[int(starts[i]):int(starts[i+1])]), 2) for i, t in enumerate(ids) if t in (26, 61, 43)], a
for text in ["Звонок.", "Это звонок.", "Загрузки.", "Папка загрузки.", "Заказ.", "Новый заказ."]:
    ph = T.phonemize(text, pronunciations=fe._pronunciations, frontend_name=fe._name); ids, st = list(ph.ids), list(ph.stress)
    plain, _ = zshare(ids, st)
    tries = {}
    for name, tok in [("SP", T.SP), (",", SYM.index(",") if "," in SYM else None)]:
        if tok is None or not isinstance(tok, int): continue
        tries[name] = zshare([ids[0], tok] + ids[1:], [st[0], 0] + st[1:])[0]
    print(f"{text:18} plain {plain}  " + "  ".join(f"+{k}: {v}" for k, v in tries.items()))
