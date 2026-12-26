import sys, ctypes, wave, numpy as np
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
OUT = sys.argv[2]
src = open(sys.argv[3]).read(); exec(src[src.index("SR = 24000"):src.index("def pad_sonic")])
def loadSonic(path):
    l = ctypes.CDLL(path); vp = ctypes.c_void_p
    l.sonicCreateStream.restype = vp; l.sonicCreateStream.argtypes = [ctypes.c_int, ctypes.c_int]
    l.sonicDestroyStream.argtypes = [vp]; l.sonicSetSpeed.argtypes = [vp, ctypes.c_float]
    l.sonicSetQuality.argtypes = [vp, ctypes.c_int]
    for f in ("sonicWriteFloatToStream", "sonicReadFloatFromStream"):
        getattr(l, f).argtypes = [vp, vp, ctypes.c_int]
    l.sonicFlushStream.argtypes = [vp]; l.sonicSamplesAvailable.argtypes = [vp]
    def run(w, sp):
        s = l.sonicCreateStream(24000, 1); l.sonicSetSpeed(s, sp); l.sonicSetQuality(s, 0)
        w = np.ascontiguousarray(np.clip(w, -0.98, 0.98), np.float32)
        l.sonicWriteFloatToStream(s, w.ctypes.data, w.size); l.sonicFlushStream(s)
        n = l.sonicSamplesAvailable(s); o = np.empty(n, np.float32); l.sonicReadFloatFromStream(s, o.ctypes.data, n)
        l.sonicDestroyStream(s); return o
    return run
old = loadSonic("/usr/lib/libsonic.so.0.2.0"); nv = loadSonic(sys.argv[4])
eng = E.Engine()
TXT = {"en": "Screen readers convert on-screen text into speech, so a blind user can navigate documents and applications using only the keyboard. Link, Downloads. Button, Submit.",
       "ru": "Экранный диктор превращает текст на экране в речь, и незрячий человек может работать с документами только с клавиатуры. Ссылка, Загрузки. Кнопка, Отправить."}
def waves(v, speed):
    fe = eng._frontend(v); out = []
    for s in fe.sentences(TXT[v.language]):
        for ids, st in eng._encodeFitting(fe, s):
            out.append(E._trim(eng._run(ids, st, v, speed * getattr(fe, "speedBase", 1), getattr(fe, "pitchBase", 0), 1.0), 0.03))
    return out
def save(name, ws):
    pcm = np.concatenate([E._fade(w) for w in ws])
    with wave.open(f"{OUT}/{name}", "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000); f.writeframes((np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes())
MODEL = 1.6   # part of the speed-up the model does itself in the hybrid
for vid in ("en-a000", "ru-F", "ru-vanyaF1"):
    v = E.VOICES_BY_ID[vid]; w1 = waves(v, 1.0); wm = waves(v, MODEL)
    print(f"{vid}: source spikes {sum(hf_spikes(w) for w in w1)}")
    for sp in (3.0, 6.0):
        res = {
          "sonic-old": [old(w, sp) for w in w1],
          "sonic-nvda": [nv(w, sp) for w in w1],
          "wsola": [E.stretch(w, sp) for w in w1],
          "hybrid-nvda": [nv(w, sp / MODEL) for w in wm],
          "hybrid-wsola": [E.stretch(w, sp / MODEL) for w in wm],
        }
        print(f"  {sp}x " + " | ".join(f"{k} {sum(hf_spikes(o) for o in ws)}" for k, ws in res.items()))
        for k in ("sonic-nvda", "hybrid-nvda", "hybrid-wsola"):
            save(f"lab_{vid}_{sp:.0f}x_{k}.wav", res[k])
