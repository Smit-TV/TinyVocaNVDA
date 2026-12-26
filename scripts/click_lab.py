import sys, numpy as np
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
SR = 24000
def hf_spikes(x):
    # energy above ~6 kHz in 2 ms frames; a click is a frame far louder than its 60 ms neighbourhood
    d = np.diff(x, 2)
    f = 48; n = len(d) // f
    e = np.sqrt((d[:n*f].reshape(n, f) ** 2).mean(1)) + 1e-6
    k = 15; med = np.array([np.median(e[max(0,i-k):i+k+1]) for i in range(n)])
    return int(np.sum((e > 6 * med) & (e > 0.02)))
def pad_sonic(w, sp, pad=0.05, q=0):
    p = np.zeros(int(SR*pad), np.float32)
    o = E.SONIC.speedUp(np.concatenate([p, w, p]), sp, quality=q)
    cut = int(len(p) / sp)
    return o[cut:len(o)-cut]
def wsola(x, sp, win=0.030, tol=0.010):
    N = int(SR*win); H = N // 2; T = int(SR*tol); Ha = int(H * sp)
    w = np.hanning(N).astype(np.float32)
    x = np.concatenate([np.zeros(N, np.float32), x, np.zeros(N + T + Ha, np.float32)])
    out = np.zeros(int(len(x)/sp) + N, np.float32); prev = None; pos = 0; o = 0
    while pos + N + T < len(x) and o + N < len(out):
        if prev is None: best = pos
        else:
            lo = max(0, pos - T); seg = x[lo:pos + T + N]
            corr = np.correlate(seg, prev, "valid"); best = lo + int(np.argmax(corr))
        out[o:o+N] += x[best:best+N] * w
        prev = x[best+H:best+H+N]; pos += Ha; o += H
    s = int(N / sp)
    return out[s:s + int((len(x) - 2*N) / sp)]
eng = E.Engine()
TXT = {"en": "Screen readers convert on-screen text into speech, so a blind user can navigate documents and applications using only the keyboard. Link, Downloads. Button, Submit.",
       "ru": "Экранный диктор превращает текст на экране в речь, и незрячий человек может работать с документами только с клавиатуры. Ссылка, Загрузки. Кнопка, Отправить."}
import time
for vid in ("en-a000", "ru-F", "ru-vanyaF1"):
    v = E.VOICES_BY_ID[vid]; fe = eng._frontend(v); waves = []
    for s in fe.sentences(TXT[v.language]):
        for ids, st in eng._encodeFitting(fe, s):
            waves.append(E._limit(E._trim(eng._run(ids, st, v, getattr(fe, "speedBase", 1), getattr(fe, "pitchBase", 0), 1.0), 0.03)))
    base = sum(hf_spikes(w) for w in waves)
    for sp in (3.0, 6.0):
        res = {}
        for name, fn in [("sonic", lambda w: E.SONIC.speedUp(w, sp, 0)), ("sonic+pad", lambda w: pad_sonic(w, sp)),
                         ("wsola", lambda w: wsola(w, sp))]:
            t = time.perf_counter(); outs = [fn(w) for w in waves]; dt = time.perf_counter() - t
            res[name] = (sum(hf_spikes(o) for o in outs), dt * 1000)
        print(f"{vid:10} {sp}x  model-1x spikes {base:2} | " + " | ".join(f"{k} {a} ({b:.0f} ms)" for k, (a, b) in res.items()))
print("--- tuning wsola (spikes summed over 3 voices)")
allw = []
for vid in ("en-a000", "ru-F", "ru-vanyaF1"):
    v = E.VOICES_BY_ID[vid]; fe = eng._frontend(v)
    for s in fe.sentences(TXT[v.language]):
        for ids, st in eng._encodeFitting(fe, s):
            allw.append(E._limit(E._trim(eng._run(ids, st, v, getattr(fe, "speedBase", 1), getattr(fe, "pitchBase", 0), 1.0), 0.03)))
print("source:", sum(hf_spikes(w) for w in allw))
for win in (0.020, 0.030, 0.040, 0.050):
    for tol in (0.005, 0.010, 0.015):
        r = [sum(hf_spikes(wsola(w, sp, win, tol)) for w in allw) for sp in (2.0, 3.0, 4.5, 6.0)]
        print(f"win {win*1000:.0f} ms tol {tol*1000:.0f} ms: 2x {r[0]} 3x {r[1]} 4.5x {r[2]} 6x {r[3]}")
