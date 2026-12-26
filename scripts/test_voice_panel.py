"""python3 test_voice_panel.py <unpacked add-on> <config folder to copy nvda.ini from>: the driver inside Linda's own modules, with a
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
import languageHandler; languageHandler.setLanguage(sys.argv[3] if len(sys.argv) > 3 else "en")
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
synth = H._getSynthDriver("tinyVocaFast")()

synth.initSettings(); H._curSynth = synth
import importlib.util, wx, gui
from gui import settingsDialogs as G
bad = 0
def check(name, ok, extra=""):
    global bad; bad += not ok; print("ok  " if ok else "FAIL", name, extra if not ok or extra else "")
app = wx.App(False)
spec = importlib.util.spec_from_file_location("globalPlugins.tinyVocaFastVoices", where + "/addons/tinyVocaFast/globalPlugins/tinyVocaFastVoices.py")
P = importlib.util.module_from_spec(spec); sys.modules[spec.name] = P; spec.loader.exec_module(P)
C = config.conf["tinyVocaFast"]; chosen = lambda: P._part("options").parseVoices(C["scriptVoices"])
frame = wx.Frame(None)
def choose(panel, setting, voice):
    box = getattr(panel, setting + "List"); ids = [x.id for x in getattr(panel, f"_{setting}s")]; box.SetSelection(ids.index(voice))
    e = wx.CommandEvent(wx.wxEVT_CHOICE, box.GetId()); e.SetInt(ids.index(voice)); e.SetEventObject(box); box.ProcessEvent(e)
shown = lambda panel, setting: getattr(panel, f"_{setting}s")[getattr(panel, setting + "List").GetSelection()].id
heard = []; real = synth._engineObj.synthesize
def spy(text, voice, **k): heard.append((voice.id, text)); return iter([bytes(9600)])
synth._engineObj.synthesize = spy
done = []; H.synthDoneSpeaking.register(finished := (lambda synth: done.append(1)))
def read(text):
    heard.clear(); done.clear(); synth.speak([text]); t = time.time()
    while not done and time.time() - t < 15: time.sleep(.01)
    return list(heard)
C["scriptVoices"] = ""; synth.voice = "en-F2"; synth.englishVoice = "en-F2"; synth.russianVoice = "auto"; synth.saveSettings()
panel = G.VoiceSettingsPanel(frame); print([w.GetLabel() for w in panel.GetChildren() if isinstance(w, (wx.StaticText, wx.CheckBox))])
ids = [s.id for s in synth.supportedSettings if s.id.startswith("voice") and s.id != "voice"]
check("a list for each writing system", len(ids) == len(P._scriptNames()) and all(hasattr(panel, i + "List") for i in ids), len(ids))
check("automatic at first", all(shown(panel, i) == "auto" for i in ids))
choose(panel, "voiceHan", "ja-female"); check("heard before it is saved", read("你好") == [("ja-female", "你好")], heard); check("not saved yet", chosen() == {})
panel.onDiscard(); check("cancel takes it back", synth.voiceHan == "auto" and read("你好")[0][0].startswith("zh"), heard)
panel = G.VoiceSettingsPanel(frame); category = P.TinyVocaSettingsPanel(frame)
choose(panel, "voiceHan", "ja-female"); choose(panel, "voiceCyrillic", "ru-vlapkyM"); panel.onSave(); category.onSave()
check("saved, also with the add-on's category open", chosen() == {"Han": "ja-female", "Cyrillic": "ru-vlapkyM"}, chosen()); check("read by it", read("hello привет") == [("en-F2", "hello"), ("ru-vlapkyM", "привет")], heard)
check("nothing of it in the speech section", not any(k.startswith("voice") and k != "voice" for k in config.conf["speech"]["tinyVocaFast"].dict()))
panel = G.VoiceSettingsPanel(frame); check("shown again", shown(panel, "voiceHan") == "ja-female" and shown(panel, "voiceCyrillic") == "ru-vlapkyM")
choose(panel, "voiceLatin", "de-F"); check("the selected voice changes with its own writing system", synth.voice == "de-F" and shown(panel, "voice") == "de-F", synth.voice); panel.onDiscard()
check("and comes back", synth.voice == "en-F2" and "Latin" not in chosen(), synth.voice)
panel = G.VoiceSettingsPanel(frame); choose(panel, "voiceCyrillic", "auto"); panel.onSave(); check("automatic again", chosen() == {"Han": "ja-female"}, chosen())
category = P.TinyVocaSettingsPanel(frame); category.script.SetSelection(category._scripts.index("Greek")); category._fillVoices(); category.scriptVoice.SetSelection(1); category._onScriptVoice(None); category.onlyAssigned.SetValue(True); category.onSave()
check("the category adds to it", set(chosen()) == {"Han", "Greek"} and synth.voiceGreek == chosen()["Greek"], chosen())
panel = G.VoiceSettingsPanel(frame); print("   ", panel.voiceCyrillicList.GetString(0)); check("only the assigned voices", read("hello привет 你好") and {v for v, _ in heard} == {"en-F2", "ja-female"}, heard)
C["scriptVoices"] = "Arabic=gone-voice"; check("a voice that is not installed", synth.voiceArabic == "auto"); C["onlyAssigned"] = False; read("مرحبا hello"); check("another reads then", len(heard) == 2, heard)
synth.voice = "ru-F"; ring = [x.setting.id for x in __import__("globalVars").settingsRing.settings]; check("no voice lists of languages or scripts in the ring", [x for x in ring if "oice" in x] == ["voice"], ring); check("but in the window", hasattr(panel, "englishVoiceList") and hasattr(panel, "russianVoiceList"))
print("failed", bad, "| warnings:", errors); sys.stdout.flush(); os._exit(bool(bad))
