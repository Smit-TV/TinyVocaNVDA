import sys, json, inspect, ctypes
for p in ("/usr/lib/libstdc++.so.6", "/usr/lib/libgcc_s.so.1"): ctypes.CDLL(p, mode=ctypes.RTLD_GLOBAL)
sys.path[:0] = [sys.argv[1], sys.argv[2]]
from tvf import frontends as F
HF = sys.argv[3]
MODEL = {"fr": "DanielSuncost__tiny-voca-fr/onnx__model.json", "es": "marcosmaceo__tiny-voca-es/tiny-voca-es.json",
         "nl": "xxy998__tiny-voca-nl/onnx__model.json", "tr": "oddadmix__tiny-voca-turkish/onnx__model.json",
         "si": "eminduperera__tiny-voca-sinhala/tiny-voca-si.json", "lg": "henryhale__tiny-voca-lg/model.json"}
TEXT = {"fr": "Bonjour, comment allez-vous ?", "es": "Hola, ¿cómo estás?", "nl": "Goedemorgen, hoe gaat het?",
        "tr": "Merhaba! Nasılsın?", "si": "ආයුබෝවන්! ඔබට කොහොමද?", "lg": "Oli otya? Nkwagala nnyo."}
for k, rel in MODEL.items():
    meta = json.load(open(f"{HF}/{rel}"))
    try:
        m = F.load(k)
        fp = m.frontend_fingerprint("nl-NL") if k == "nl" else m.frontend_fingerprint()
        if k == "nl": m = m.inventory("nl-NL")
        fp_ok = meta["frontend_fingerprint"] == fp
        syms = list(getattr(m, "SYMBOLS", []))
        p = m.phonemize(TEXT[k])
        print(f"{k}: fingerprint {'OK' if fp_ok else 'MISMATCH'} | symbols {'OK' if syms == meta['symbols'] else f'DIFF {len(syms)} vs {len(meta[chr(115)+chr(121)+chr(109)+chr(98)+chr(111)+chr(108)+chr(115)])}'} | tokens {len(p.ids)} unknown={getattr(p, 'unknown', None)} | voice {getattr(m, 'ESPEAK_VOICE', '-')}")
    except Exception as e:
        import traceback; print(k, "ERROR", type(e).__name__, e); traceback.print_exc(limit=4)
