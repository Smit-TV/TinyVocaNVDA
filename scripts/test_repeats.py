"""python3 test_repeats.py <stage dir>: rows of signs and emoji, and the voice search (the cases of the app's tests)."""
import sys
sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1] + "/synthDrivers")
from _tinyVocaFast import repeats as R, textprep as T, voicesearch as V
failed = 0
def equal(got, wanted, what=""):
    global failed
    if got != wanted: failed += 1; print("FAIL", what, repr(got), "wanted", repr(wanted))
def read(text, names=T._names("symbols", "en"), emoji=True):
    r = R.Repeats(); t = r.signs(text, lambda c, row: names.get(c))
    return " ".join(r.words(T.emoji(t, "en", emoji, r)).split())
star = T._names("symbols", "en")["*"]; dash = T._names("symbols", "en")["-"]
for text, wanted in {"\\" * 5: "5 backslash", "a" + "\\" * 5 + "b": "a 5 backslash b", "a === b": "a 3 equals b", "***bold***": f"3 {star} bold 3 {star}", "-" * 40: f"40 {dash}",
        "///\\\\\\\\": "3 slash, 4 backslash", "12***34": f"12, 3 {star}, 34", "wait... yes": "wait 3 " + T._names("symbols", "en")["."] + ". yes", "what???!!!": "what 3 question mark? 3 exclamation mark!",
        "a == b": "a == b", "https://a": "https://a", "aaa 111": "aaa 111", "a\ue800b ***": f"a b 3 {star}", "": ""}.items(): equal(read(text), wanted, text)
faces = T._names("emoji", "en"); joy, heart = faces["😂"], faces["❤"]
equal(read("ok 😂😂😂😂😂"), f"ok 5 {joy}"); equal(read("ok😂😂"), f"ok 2 {joy}"); equal(read("❤️❤️❤️"), f"3 {heart}"); equal(read("😂😂❤️❤️❤️end"), f"2 {joy}, 3 {heart} end")
equal(read("ok 😂😂", emoji=False), "ok"); equal(read("😂"), joy); equal(read("🇰🇿🇰🇿"), "2 " + faces["🇰🇿"]); equal(read("👩‍💻" * 3), "3 " + faces["👩‍💻"]); equal(read("👍👍🏽").startswith("2"), False)
def pack(language, locale, name, *voices, hidden=False): return {"language": language, "locale": locale, "name": name, "hidden": hidden, "voices": [[f"{locale}{i}", n, g, i] for i, (n, g) in enumerate(voices)]}
names = {"pl-PL": ["Polish"], "en-US": ["English", "United States"], "ar-SA": ["Arabic", "Saudi Arabia"], "ar-EG": ["Arabic", "Egypt"], "zh-CN": ["Chinese"]}
s = V.VoiceSearch({"pl": pack("pl", "pl-PL", "Polski: słyszę głosy", ("Polski, Agata", "female"), ("Polski, Jan", "male")), "us": pack("en", "en-US", "English: one", ("English, Emma (female)", "female")),
    "sa": pack("ar", "ar-SA", "العربية", ("صوت", "male")), "eg": pack("ar", "ar-EG", "العربية", ("صوت", "")), "zh": pack("zh", "zh-CN", "中文和英文", ("中文，播音员", "male")),
    "dictionary": pack("en", "en-US", "English dictionary", hidden=True)}, names.get)
def ids(*a, **k): return " ".join(s.find(*a, **k))
for (a, k), wanted in ((((), {}), "pl us sa eg zh"), ((("agata",), {}), "pl"), ((("  GLOSY slysze ",), {}), "pl"), ((("arabic",), {}), "sa eg"), ((("arabic saudi",), {}), "sa"), ((("en-us",), {}), "us"),
        ((("播音员",), {}), "zh"), ((("agata jan",), {}), ""), ((("male",), {}), ""), (((), {"language": "ar"}), "sa eg"), (((), {"language": "ar-SA"}), "sa"), (((), {"gender": "male"}), "pl sa zh"),
        (((), {"gender": "unknown"}), "eg"), (((), {"installed": {"us", "sa"}}), "us sa"), ((("agata",), {"gender": "male"}), "")): equal(ids(*a, **k), wanted, (a, k))
equal(s.genders, ["male", "female", "unknown"]); equal(s.find("polish", gender="male"), {"pl": [1]})
print("failed", failed); sys.exit(failed > 0)
