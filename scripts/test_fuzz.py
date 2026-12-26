"""python3 test_fuzz.py <stage> <part> <parts>: unusual texts with a voice of every front end. Prints what was not read without an error, or took long."""
import sys, time, traceback; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1] + "/synthDrivers"); sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
from _tinyVocaFast import engine as E, reader as R, options as O
TEXTS = ["", " ", "\n", "\x00", "a\x00b", "\ud83d", "ok \udc00 yes", "\u200b\u200d\ufeff", "\u202eabc\u202c", "...", "—", "(((", "!" * 300, "0", "00000000000000000000000000000000000001", "-1", "1e400", "1/0", "3.14.15", "99:99",
 "32.13.2026", "$1,000,000.50", "€", "½", "²", "٣٤٥", "१२३", "x" * (60 if "short" in sys.argv else 600), "аб" * 300, "中" * 300, "a b " * 200, "http://a.b/c?d=e&f=%20#g", "C:\\a\\b.txt", "a@b", "#include <x>", "{}[]<>|~`", "👨‍👩‍👧‍👦", "🏳️‍🌈", "👍🏽" * 5, "é", "e\u0301\u0301\u0301", "Ω≈ç√∫", "ﷺ", "ﬁ", "Ａ１",
 "日本語、あいろぐ", "سلام hello привет 你好 안녕 שלום", "І", "ß", "İı", "ʻ", "̈", "\t\r\n", "NaN", "１２３", "㍿", "Ⅻ", "ﾊﾝｶｸ", "𝔘𝔫𝔦", "🅰", "\U000e0041", "1" * 400, "1,2,3,4,5,6,7,8,9", "12345678901234567890 €", "٪", "؟", "।", "a\u0300" * 50]
vs = E.availableVoices(); first = {}
for v in vs: first.setdefault(f"{v.language}/{E.MODELS[v.model].frontend}", v)
en = E.Engine(); now = ["", ""]; bad = 0
def problem(m):
    global bad; bad += 1; print("PROBLEM", now[0], ascii(now[1][:40]), m, "|", traceback.format_exc().strip().splitlines()[-1][:200], flush=True)
r = R.Reader(en, problem); quick = "all" not in sys.argv
en.synthesize = (lambda real: lambda text, voice, **k: (en._encode(text, voice, False, len(text) == 1), iter([b"\0\0"]))[1])(en.synthesize) if quick else en.synthesize
keys = [k for k in sorted(first) if "rest" not in sys.argv or k.split("/")[0] not in ("ar", "fa")]
for key in keys[int(sys.argv[2])::int(sys.argv[3])]:
    v = first[key]; now[0] = key
    for o in (O.Options(), O.Options(splitSentences=False, longNumbers=False, expandAbbreviations=True, readEmoji=False)):
        for t in TEXTS:
            now[1] = t; s = time.time()
            try: list(r.read(t, v, o, [v], lambda l: v, R.Manner())); list(r.read(t, v, o, [v], lambda l: v, R.Manner(), characterMode=True)) if len(t) < 3 else None
            except Exception: bad += 1; print("RAISED", key, ascii(t[:40]), traceback.format_exc()[-500:], flush=True)
            if time.time() - s > 3: print("SLOW", key, ascii(t[:30]), len(t), round(time.time() - s, 1), flush=True)
    en.forget()
print("done", bad)
