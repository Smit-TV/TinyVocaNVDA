"""python3 test_driver3.py <stage dir>: the driver of 3.0 in Linda's place, with the voices of TINY_VOCA_FAST_DATA."""
import os, sys, time
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)) + "/fakenvda", sys.argv[1]]
import synthDrivers.tinyVocaFast as D
import synthDriverHandler as H, nvwave, config
from speech.commands import *
from speech import speech
events = []
H.synthIndexReached.register(lambda synth, index: events.append(index)); H.synthDoneSpeaking.register(lambda synth: events.append("done"))
def check(name, ok, extra=""):
    print("ok  " if ok else "FAIL", name, extra)
    if not ok: check.failed = True
check.failed = False
assert D.SynthDriver.check()
s = D.SynthDriver()
p = nvwave.WavePlayer.instances[-1]
def say(*items, wait=True):
    events.clear(); p.recorded.clear(); s.speak(list(items)); t = time.time()
    while wait and "done" not in events and time.time() - t < 20: time.sleep(.01)
    return len(p.recorded) / 48000
# which voice reads what: seen at the engine
heard = []
real = s._engineObj.synthesize
def spy(text, voice, **k):
    heard.append((voice.id, text)); return real(text, voice, **k)
s._engineObj.synthesize = spy
def read(*items):
    heard.clear(); say(*items); return list(heard)
s.voice = "en-F2"; s.russianVoice = "ru-M"
check("names of settings", [x.id for x in s.supportedSettings if hasattr(x, "id") and x.useConfig] == ["englishVoice", "russianVoice", "speedMethod", "autoScript"])
check("mixed", read("hello привет") == [("en-F2", "hello"), ("ru-M", "привет")], heard)
check("events in order", say("one", IndexCommand(1), "two", IndexCommand(2)) > .5 and events == [1, 2, "done"], events)
check("language mark", read(LangChangeCommand("de"), "Guten Tag")[0][0] == "de-F", heard)
check("Portuguese of two countries", [read(LangChangeCommand(l), "Bom dia")[0][0] for l in ("pt_BR", "pt_PT", "pt")] == ["pt-br-F", "pt-pt-F07", "pt-br-F"])
check("letters", [read(CharacterModeCommand(True), "a", CharacterModeCommand(False))[0][1]] == ["a"])
s.voice = "ru-F"; check("Latin letter with a Russian voice", read("k")[0][0] == "en-F2", heard)
s.voice = "en-F2"; s.autoScript = False; check("by alphabet off", read("hello привет") == [("en-F2", "hello")], heard); s.autoScript = True
config.conf["tinyVocaFast"]["scriptVoices"] = "Cyrillic=ru-vlapkyM;Han=ja-female"
check("chosen for the alphabet", read("привет") == [("ru-vlapkyM", "привет")] and read("你好")[0][0] == "ja-female", heard); config.conf["tinyVocaFast"]["scriptVoices"] = ""
check("Chinese", read("你好")[0][0].startswith("zh"), heard)
config.conf["tinyVocaFast"]["splitSymbols"] = ".!?…;:\\n"; check("a line break written as \\n is no letter", read("Vision Assistant Pro. Main one") == [("en-F2", "Vision Assistant Pro."), ("en-F2", "Main one")], heard); config.conf["tinyVocaFast"]["splitSymbols"] = ".!?…;:"
# formulas, before the signs are words; the text itself stays as it was for others
check("formulas", speech.processText("en", "x^2 = 4", 100).split() == "x squared equals 4".split(), speech.processText("en", "x^2 = 4", 100))
check("not in Russian text", "caret" in speech.processText("ru", "x^2 = 4", 100))
for v in ("en-au-emma", "en-au-george"):
    s.voice = v; got = speech.processText("en", "x^2 = 4", 100); check("formulas with " + v, got.split() == "x squared equals 4".split() and read(got)[0][0] == v, heard)
s.voice = "en-F2"
config.conf["tinyVocaFast"]["mathReading"] = False; check("formulas off", "caret" in speech.processText("en", "x^2 = 4", 100)); config.conf["tinyVocaFast"]["mathReading"] = True
import characterProcessing as C  # signs and emoji in a row; Linda's names for signs are a fake's here
for text, wanted in (("a \\\\\\ b", "a 3 backslash b"), ("no!!", "no!!"), ("ok 😂😂", "ok 😂😂"), ("x^^^2", "x 3 caret, 2")): check("rows " + text, speech.processText("en", text, 100) == wanted, speech.processText("en", text, 100))
heard.clear(); say("ok 😂😂"); check("emoji in a row", heard and "2 " in heard[0][1], heard)
config.conf["tinyVocaFast"]["countRepeats"] = False; heard.clear(); say("ok 😂😂"); check("rows off", "\\" in speech.processText("en", "a \\\\\\ b", 100) and "2 " not in heard[0][1], heard); config.conf["tinyVocaFast"]["countRepeats"] = True
# cancelling a long text
long = "This is a very long sentence without any marks that goes on and on so that the model has to work for quite a while before anything is heard " * 2
s.voice = "ru-vanyaF1"; say("да"); s.voice = "en-phoebe-hd" if "en-phoebe-hd" in s.availableVoices else "en-F2"; say("yes")
worst = 0
for delay in (.0, .02, .05, .1, .2, .3):
    events.clear(); s.speak([long, IndexCommand(9)]); time.sleep(delay); s.cancel(); p.recorded.clear(); p.firstFeedAt = None
    t = time.perf_counter(); s.speak(["yes", IndexCommand(3)])
    while p.firstFeedAt is None and time.perf_counter() - t < 5: time.sleep(.001)
    worst = max(worst, p.firstFeedAt - t)
    while "done" not in events: time.sleep(.01)
    if 9 in events: check("an index of a cancelled text", False)
check("the next phrase after a stop starts soon", worst < .35, f"{worst * 1000:.0f} ms at worst")
s.rate = 100; fast = say("a sentence of some words to hear"); s.rate = 50; check("rate", fast < say("a sentence of some words to hear") / 2.2, fast)
check("speed-up default", s.supportedSettings[-2].defaultVal == "sonic" and s.speedMethod == "sonic")
check("silence for nothing to say", say("...") < .7 and events == ["done"])
s.terminate(); check("the hook is gone", "caret" in speech.processText("en", "x^2", 100))
sys.exit(check.failed)
