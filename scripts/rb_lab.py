import sys, ctypes, time, wave, numpy as np
sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import engine as E
OUT = sys.argv[2]
src = open(sys.argv[3]).read(); exec(src[src.index("SR = 24000"):src.index("def pad_sonic")])
E._preloadLibstdcxx(); [ctypes.CDLL(p, mode=ctypes.RTLD_GLOBAL) for p in ("/usr/lib/libfftw3.so.3", "/usr/lib/libsamplerate.so.0")]; rb = ctypes.CDLL("/usr/lib/librubberband.so.3"); vp = ctypes.c_void_p; FP = ctypes.POINTER(ctypes.c_float)
rb.rubberband_new.restype = vp; rb.rubberband_new.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_int, ctypes.c_double, ctypes.c_double]
rb.rubberband_delete.argtypes = [vp]
rb.rubberband_set_expected_input_duration.argtypes = [vp, ctypes.c_uint]
rb.rubberband_set_max_process_size.argtypes = [vp, ctypes.c_uint]
for f in ("rubberband_study", "rubberband_process"):
    getattr(rb, f).argtypes = [vp, ctypes.POINTER(FP), ctypes.c_uint, ctypes.c_int]
rb.rubberband_available.argtypes = [vp]; rb.rubberband_retrieve.argtypes = [vp, ctypes.POINTER(FP), ctypes.c_uint]
rb.rubberband_retrieve.restype = ctypes.c_uint
FINER, SHORT, FORMANT, NOTHREAD, SMOOTH = 0x20000000, 0x00100000, 0x01000000, 0x00010000, 0x200
def rubber(w, sp, opts):
    w = np.ascontiguousarray(w, np.float32); s = rb.rubberband_new(24000, 1, opts | NOTHREAD, 1.0 / sp, 1.0)
    rb.rubberband_set_expected_input_duration(s, w.size); rb.rubberband_set_max_process_size(s, w.size)
    ptr = (FP * 1)(w.ctypes.data_as(FP))
    rb.rubberband_study(s, ptr, w.size, 1); rb.rubberband_process(s, ptr, w.size, 1)
    outs = []
    while (n := rb.rubberband_available(s)) > 0:
        o = np.empty(n, np.float32); rb.rubberband_retrieve(s, (FP * 1)(o.ctypes.data_as(FP)), n); outs.append(o)
    rb.rubberband_delete(s)
    return np.concatenate(outs) if outs else w[:0]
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
VAR = {"rb-finer": FINER, "rb-finer-formant": FINER | FORMANT, "rb-faster": 0, "rb-short": SHORT}
for vid in ("en-a000", "ru-F", "ru-vanyaF1"):
    v = E.VOICES_BY_ID[vid]; w1 = waves(v, 1.0)
    print(f"{vid}: source spikes {sum(hf_spikes(w) for w in w1)}, audio {sum(map(len,w1))/24000:.1f}s")
    for sp in (3.0, 6.0):
        line = []
        for k, o in VAR.items():
            t = time.perf_counter(); r = [rubber(w, sp, o) for w in w1]; dt = (time.perf_counter() - t) * 1000
            line.append(f"{k} {sum(hf_spikes(x) for x in r)} ({dt:.0f} ms, {sum(map(len,r))/24000:.2f}s)")
            save(f"rb_{vid}_{sp:.0f}x_{k}.wav", r)
        print(f"  {sp}x " + " | ".join(line))
w = np.random.default_rng(0).standard_normal(24000).astype(np.float32) * 0.1
for k, o in VAR.items():
    ts = []
    for _ in range(5):
        t = time.perf_counter(); rubber(w[:6000], 3.0, o); ts.append(time.perf_counter() - t)
    print(f"{k}: 0.25 s word at 3x: {np.median(ts)*1000:.1f} ms")
