import wave, numpy as np, glob, os, sys
def load(f):
    with wave.open(f) as w: return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
def clicks(x):
    d = np.abs(np.diff(x)); n = len(d); k = 240
    pad = np.pad(d, k, mode="edge"); c = np.cumsum(pad); local = (c[2*k:] - c[:-2*k])[:n] / (2*k)
    out = []
    for i in np.flatnonzero((d > 0.08) & (d > 8 * local + 1e-4)):
        if not out or i - out[-1] > 240: out.append(i)
    return out
for f in sorted(sum((glob.glob(p) for p in sys.argv[1:]), [])):
    x = load(f); c = clicks(x)
    print(f"{os.path.basename(f):38} clicks {len(c):3}  peak {np.abs(x).max():.3f}")
