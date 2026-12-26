"""python3 test_real.py <unpacked add-on> <config folder to copy nvda.ini from>: the driver inside Linda's own modules, with a
configuration of its own and a player that records instead of playing. Linda herself is not started. TINY_VOCA_FAST_DATA: the voices."""
import os, shutil, sys, tempfile, time
APP = "/usr/share/linda"; sys.dont_write_bytecode = True; sys.path.insert(0, APP)
stage, source = os.path.realpath(sys.argv[1]), sys.argv[2]
from linuxPlatform import bootstrap
bootstrap.install()
import globalVars
globalVars.appDir = APP
where = tempfile.mkdtemp(prefix="linda-test-"); globalVars.appArgs.configPath = where
shutil.copy(source + "/nvda.ini", where); os.mkdir(where + "/addons"); os.symlink(stage, where + "/addons/tinyVocaFast")
globalVars.appArgs.disableAddons = False
os.chdir(APP)
from logHandler import log
import logging
errors = []
class Keep(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING: errors.append(record.getMessage() + (logging.Formatter().formatException(record.exc_info)[-600:] if record.exc_info else ""))
log.addHandler(Keep()); log.setLevel(logging.INFO)
import config; config.initialize()
import languageHandler; languageHandler.setLanguage("ru")
from addonStore import dataManager
dataManager.nvdaAddonStore.isEnabled = lambda: False  # nothing is fetched
dataManager.initialize()
import addonHandler; addonHandler.initialize()
import appModuleHandler, vision, characterProcessing, speech, nvwave  # in the order of Linda's own tests
class Player:
    all = []
    def __init__(self, channels, samplesPerSec, bitsPerSample, **k): self.data = b""; Player.all.append(self)
    def feed(self, data, size=None, onDone=None): self.data += bytes(data); onDone and onDone()
    def stop(self): pass
    idle = sync = close = stop
    def pause(self, on): pass
nvwave.WavePlayer = Player
characterProcessing.initialize()
import speechDictHandler; speechDictHandler.initialize()
import synthDriverHandler as H
synth = H.getSynthInstance("tinyVocaFast") if hasattr(H, "getSynthInstance") else H._getSynthDriver("tinyVocaFast")()
print("voice", synth.voice, "| Russian", synth.russianVoice, "| rate", synth.rate, "| voices", len(synth.availableVoices))
print("settings:", [s.displayName for s in synth.supportedSettings])
print("add-on:", [(a.name, a.version) for a in addonHandler.getAvailableAddons() if a.name == "tinyVocaFast"])
done = []; H.synthDoneSpeaking.register(callback := (lambda synth: done.append(1)))
for text in ("Hello, this is a test", "Привет, это проверка", "x^2 + 5"):
    done.clear(); p = Player.all[-1]; p.data = b""; synth.speak([text]); t = time.time()
    while not done and time.time() - t < 15: time.sleep(.01)
    print(repr(text), round(len(p.data) / 48000, 2), "s of sound", "" if done else "NOT DONE")
from speech import speech as spoken
L = characterProcessing.SymbolLevel
for on in (True, False):
    config.conf["tinyVocaFast"]["countRepeats"] = on
    for locale, text, level in (("en", "a \\\\\\ b", L.ALL), ("en", "a " + "\\" * 5 + " b", L.ALL), ("ru", "\\" * 5, L.ALL), ("ru", "***", L.SOME), ("en", "-----", L.NONE), ("en", "wait... yes", L.SOME), ("en", "wait... yes!!!", L.ALL),
            ("ru", "да 😂😂 нет", L.NONE), ("en", "❤️❤️❤️ 12***34", L.ALL), ("en", "👩‍💻👩‍💻", L.SOME), ("en", "a == b", L.ALL), ("ru", "https://a.kz", L.SOME)):
        print("  rows", on, locale, level.name, repr(text), "->", repr(spoken.processText(locale, text, level)))
t = time.perf_counter()
for _ in range(1000): spoken.processText("ru", "Обычный текст, как он бывает: один, два.", L.SOME)
print("  1000 usual texts", round(time.perf_counter() - t, 3), "s")
config.conf["tinyVocaFast"]["countRepeats"] = True
import importlib.util, wx
app = wx.App(False)
try:
    import gui
    spec = importlib.util.spec_from_file_location("globalPlugins.tinyVocaFastVoices", where + "/addons/tinyVocaFast/globalPlugins/tinyVocaFastVoices.py")
    P = importlib.util.module_from_spec(spec); sys.modules[spec.name] = P; spec.loader.exec_module(P)
    d = P.VoiceManagerDialog(None); print("manager:", d.GetTitle(), d.list.GetCount(), d.language.GetString(0), [d.language.GetString(i) for i in range(1, d.language.GetCount())])
    for words in ("испанский мексика", "spanish mexico", "арабский египет", "emma", "polish", "польский", "日本語", "male"):
        d.search.SetValue(words); print("  search", words, d._ids[:6], d.status.GetLabel())
    d.search.SetValue(""); print("  filters", [w.GetLabel() for w in d.GetChildren() if isinstance(w, (wx.StaticText, wx.CheckBox))][:6], [d.gender.GetString(i) for i in range(d.gender.GetCount())])
    print("buttons:", [w.GetLabel() for w in d.GetChildren() if isinstance(w, wx.Button)])
    i = d._ids.index("en-phoebe-hd"); d.list.SetSelection(i); d._update()
    H._curSynth = synth
    e = P.VoiceSettingsDialog(d, "en-phoebe-hd", "en-phoebe-hd", "Phoebe"); print("settings window:", e.GetTitle(), [w.GetLabel() for w in e.GetChildren() if isinstance(w, (wx.StaticText, wx.CheckBox, wx.Button))])
    print("writing systems:", P._scriptNames())
    f = wx.Frame(None); panel = P.TinyVocaSettingsPanel(f); print("category:", [w.GetLabel() for w in panel.GetChildren() if isinstance(w, (wx.StaticText, wx.CheckBox))][:8], panel.scriptVoice.GetStringSelection())
except Exception:
    import traceback; traceback.print_exc()
print("warnings and errors:", errors); sys.stdout.flush(); os._exit(0)
