import sys, time, ctypes, wave, struct
for p in ("/usr/lib/libstdc++.so.6", "/usr/lib/libgcc_s.so.1"): ctypes.CDLL(p, mode=ctypes.RTLD_GLOBAL)
stage, out = sys.argv[1], sys.argv[2]
sys.path[:0] = [stage, stage + "/synthDrivers"]
from _tinyVocaFast import voicestore as S, engine as E
NEW = ["fr-tinyvoca", "es-tinyvoca", "nl-tinyvoca", "tr-tinyvoca", "si-tinyvoca", "lg-tinyvoca"]
for pid in NEW:
    if not S.isInstalled(pid):
        t = time.time(); S.install(pid, lambda d, n: None, lambda: False); print(f"installed {pid} in {time.time()-t:.1f}s")
E.refresh()
TEXT = {"fr": "Bonjour, je m'appelle Linda. Il est 15 heures.", "es": "Hola, me llamo Linda. Son las 3 de la tarde.",
        "nl": "Hallo, ik heet Linda. Het is 15 uur.", "tr": "Merhaba, benim adım Linda. Saat 15.",
        "si": "ආයුබෝවන්, මගේ නම ලින්ඩා.", "lg": "Ki kati, nze Linda. Essaawa mukaaga."}
eng = E.Engine()
for v in E.availableVoices():
    if v.language not in TEXT: continue
    t = time.time(); chunks = list(eng.synthesize(TEXT[v.language], v))
    pcm = b"".join(chunks); dur = len(pcm) / 2 / 24000
    peak = max(abs(x) for x in struct.unpack(f"<{len(pcm)//2}h", pcm)) if pcm else 0
    print(f"{v.id:10} {v.language} {dur:5.2f}s audio in {1000*(time.time()-t):6.0f} ms, peak {peak}")
    with wave.open(f"{out}/{v.id}.wav", "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
