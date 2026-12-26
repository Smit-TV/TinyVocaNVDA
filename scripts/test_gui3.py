"""TINY_VOCA_FAST_DATA=<folder>/voices python3 test_gui3.py <stage dir> <zip of a voice>: the voice manager and the settings category,
on a display of its own (xvfb-run). The folder must have en-phonemizer, en-micro and ru-tinyvoca; downloads en-micro again, and Vocos. Everything in it is deleted."""
import os, sys, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); STAGE = sys.argv[1]
sys.path[:0] = [HERE + "/fakegui", STAGE, STAGE + "/globalPlugins"]
import wx
app = wx.App(False)
import setup_fakes as F
import tinyVocaFastVoices as P, nvwave, config
from synthDrivers._tinyVocaFast import voicestore as S
def check(name, ok, extra=""):
    print("ok  " if ok else "FAIL", name, extra); check.failed |= not ok
check.failed = False
def pump(cond, timeout=40):
    end = time.time() + timeout
    while not cond() and time.time() < end: wx.Yield(); time.sleep(.01)
    return cond()
g = P.GlobalPlugin()
check("menu and category", F.gui.mainFrame.sysTrayIcon.toolsMenu.items == ["Tiny &Voca voice manager..."] and F.settingsDialogs.NVDASettingsDialog.categoryClasses == [P.TinyVocaSettingsPanel])
d = P.VoiceManagerDialog(None); d.Show()
print("   ", d.list.GetCount(), "packages:", d.list.GetString(0), "|", d.list.GetString(14))
print("   ", d.details.GetValue().replace("\n", " | "))
i = d._ids.index("kk-tinyvoca"); d.list.SetSelection(i); d._update()
check("a voice not installed", d.installButton.IsEnabled() and not d.removeButton.IsEnabled() and d.speakers.GetCount() == 2, d.details.GetValue().replace("\n", " | "))
d.language.SetSelection(d._languages.index("de")); d._onFilter(None)
check("one language", d._ids and all(S.catalog()[p]["language"] == "de" for p in d._ids) and d.list.GetCount() == len(d._ids), d._ids)
check("every voice is listed", (d.list.SetSelection(d._ids.index("de-kartoffel-neural")), d._update(), d.speakers.GetCount())[2] == 74 and not d.settingsButton.IsEnabled())
d.language.SetSelection(0); F.messages.clear(); d.search.SetValue("emma"); check("search", d._ids and all("mma" in str(S.catalog()[p]["voices"]) or "mma" in p for p in d._ids) and pump(lambda: F.messages, 3), [d._ids, F.messages, d.speakers.GetStringSelection()])
d.search.SetValue("spanish mexico"); check("search by region", d._ids == ["es-mx1"], d._ids)
d.search.SetValue("nothing like it"); check("nothing found", not d._ids and not d.details.GetValue() and not d.installButton.IsEnabled() and not d.sampleButton.IsEnabled() and d.status.GetLabel() == "Voices found: 0, packages: 0", d.status.GetLabel())
d.search.SetValue(""); d.gender.SetSelection(d._genders.index("male")); d._onFilter(None); d.list.SetSelection(d._ids.index("zh-mix")); d._update(); check("a voice of the gender is selected", d._speakerIds[d.speakers.GetSelection()] == "zh-mix-M" and "en-lj" not in d._ids)
d.gender.SetSelection(0); d.onlyInstalled.SetValue(True); d._onFilter(None); check("installed only", sorted(d._ids) == ["en-micro", "ru-tinyvoca"], d._ids)
d.language.SetSelection(d._languages.index("es-MX")); d.onlyInstalled.SetValue(False); d._onFilter(None); check("one region", d._ids == ["es-mx1"], [d.language.GetString(n) for n in range(d.language.GetCount())])
d._showAll(); d._onFilter(None); d.list.SetSelection(i); d._update(); check("all again", len(d._ids) == 223, len(d._ids))
d._onSample(None); label = d.sampleButton.GetLabel(); check("sample plays", pump(lambda: nvwave.WavePlayer.instances and nvwave.WavePlayer.instances[-1].recorded), label)
n = len(nvwave.WavePlayer.instances[-1].recorded); d._onSample(None); check("sample stops", d.sampleButton.GetLabel().startswith("Play"), d.sampleButton.GetLabel())
from synthDrivers._tinyVocaFast import options as O
def settings(package, speaker=0):
    d.list.SetSelection(d._ids.index(package)); d._update(); d.speakers.SetSelection(speaker)
    return P.VoiceSettingsDialog(d, package, d._speakerIds[speaker], d.speakers.GetStringSelection())
e = settings("en-micro"); print("   ", e.GetTitle(), "|", " / ".join(w.GetLabel() for w in e.GetChildren() if isinstance(w, (wx.StaticText, wx.CheckBox, wx.Button))))
check("the box is not checked for a voice nobody chose", d.settingsButton.IsEnabled() and not e.default.GetValue() and [n.GetValue() for n in e._numbers] == [100, 100, 100] and not e.vocos.GetValue())
check("nothing changed", not e.save() and O.current().voices == {} and O.current().scriptVoices == {})
for n, v in zip(e._numbers, (150, 90, 120)): n.SetValue(v)
count = len(nvwave.WavePlayer.instances); e._onTry(None); check("try", pump(lambda: not e._playing) and len(nvwave.WavePlayer.instances) == count + 1 and len(nvwave.WavePlayer.instances[-1].recorded) > 48000, len(nvwave.WavePlayer.instances[-1].recorded))
e._onTry(None); e.stop(); check("try stops", not e._playing and e.tryButton.GetLabel() == "&Try")
e.vocos.SetValue(True); check("saved, and Vocos wanted", e.save() and O.current().voices == {"en-micro-a000": O.Tuning(150, 90, 120, True)}, config.conf["tinyVocaFast"]["voices"]); e.Destroy()
e = settings("en-micro", 2); check("another voice is as it was", [n.GetValue() for n in e._numbers] == [100, 100, 100] and not e.default.GetValue())
e.default.SetValue(True); e.save(); check("default for the alphabet of the selected voice", F.synth.voice == e._voiceId and F.synth.saved == 1 and O.current().scriptVoices == {"Latin": e._voiceId}, F.calls); e.Destroy()
e = settings("en-micro", 2); check("shown for the selected voice", e.default.GetValue()); e.default.SetValue(False); e.save(); e.Destroy(); e = settings("en-micro", 2); check("and can be unchecked", not e.default.GetValue() and O.current().scriptVoices == {}); e.Destroy()
e = settings("ru-tinyvoca", 1); check("not the default", not e.default.GetValue()); e.default.SetValue(True); e.save(); e.Destroy()
check("default for another alphabet", F.synth.voice.startswith("en") and O.current().scriptVoices["Cyrillic"] == "ru-M", O.current().scriptVoices)
e = settings("ru-tinyvoca", 1); check("shown", e.default.GetValue()); e.default.SetValue(False); e.save(); e.Destroy(); check("default taken back", "Cyrillic" not in O.current().scriptVoices)
F.messages.clear(); d._begin("vocos", "Downloading Vocos"); pump(lambda: not d._busy); check("Vocos", S.isInstalled("vocos"), F.messages)
size = S.cacheSize(); d._onClearCache(None); check("clear the cache", size > 1000 and S.cacheSize() == 0 and S.isInstalled("en-micro"), F.messages[-2:])
config.conf["tinyVocaFast"]["scriptVoices"] = config.conf["tinyVocaFast"]["voices"] = ""
i = d._ids.index("en-micro"); d.list.SetSelection(i); d._update(); d._onRemove(None)
check("Vocos stays", S.isInstalled("vocos"))
check("remove", not S.isInstalled("en-micro") and d._ids[d.list.GetSelection()] == "en-micro", F.messages[-2:])
F.messages.clear(); d._onInstall(None); d._onInstall(None); pump(lambda: not d._busy); check("cancel", not S.isInstalled("en-micro"), F.messages)
F.messages.clear(); d._onInstall(None); check("busy", d.installButton.GetLabel() == "Cancel" and not d.importButton.IsEnabled()); pump(lambda: not d._busy)
check("install", S.isInstalled("en-micro") and d.importButton.IsEnabled(), F.messages)
F.messages.clear(); d._begin(None, "Importing a voice", sys.argv[2]); pump(lambda: not d._busy)
new = [p for p in d._ids if p.startswith("imported-")]
check("import", len(new) == 1 and d._ids[d.list.GetSelection()] == new[0], [F.messages, d.details.GetValue()])
F.messages.clear(); d._begin(None, "Importing a voice", __file__); pump(lambda: not d._busy); check("a file that is no voice", "no model.onnx" in F.messages[-1], F.messages)
d.list.SetSelection(d._ids.index(new[0])); d._update(); check("no sample of it", not d.sampleButton.IsEnabled()); d._onRemove(None)
check("remove the imported one", new[0] not in S.catalog() and not S.packageDir(new[0]).exists(), F.messages[-2:])
d.Close()
frame = wx.Frame(None); panel = P.TinyVocaSettingsPanel(frame); frame.Show(); c = config.conf["tinyVocaFast"]; before = dict(c)
labels = [w.GetLabel() for w in panel.GetChildren() if isinstance(w, (wx.StaticText, wx.CheckBox))]; print("   ", " / ".join(labels))
c["splitSymbols"] = ".!?\\n"; q = P.TinyVocaSettingsPanel(frame); q.onSave(); check("no letters among the marks", c["splitSymbols"] == ".!?", c["splitSymbols"]); c["splitSymbols"] = before["splitSymbols"]
panel.onSave(); check("saving unchanged changes nothing", dict(c) == before, {k: (before[k], v) for k, v in c.items() if before[k] != v})
def choose(control, index): control.SetSelection(index); e = wx.CommandEvent(wx.wxEVT_CHOICE, control.GetId()); e.SetInt(index); e.SetEventObject(control); control.ProcessEvent(e)
choose(panel.scriptVoice, 2); choose(panel.equalizer, 7); check("bands for the custom one only", panel._bands[0].IsEnabled()); panel._bands[1].SetValue(-3)
check("automatic", panel.scriptVoice.GetString(0) == "Automatic" and not panel.onlyAssigned.GetValue()); panel.onlyAssigned.SetValue(True); e = wx.CommandEvent(wx.wxEVT_CHECKBOX, panel.onlyAssigned.GetId()); e.SetInt(1); e.SetEventObject(panel.onlyAssigned); panel.onlyAssigned.ProcessEvent(e)
check("not assigned, and the choice stays", panel.scriptVoice.GetString(0) == "Not assigned" and panel.scriptVoice.GetSelection() == 2)
choose(panel._dictionaries[1][2], 1); panel._dictionaries[1][3].SetSelection(1); panel._checks["mathReading"].SetValue(False); panel.abbreviations.SetSelection(1); panel.onSave()
print("   ", O.current()); check("saved", O.current().onlyAssigned and O.current().scriptVoices and O.current().equalizerGains[1] == -3 and not O.current().mathReading and O.current().dictionaries[0][2])
panel2 = P.TinyVocaSettingsPanel(frame); check("shown again", panel2.onlyAssigned.GetValue() and panel2.scriptVoice.GetSelection() == 2 and panel2._bands[1].GetValue() == -3 and panel2._bands[1].IsEnabled() and panel2._dictionaries[1][3].GetSelection() == 1)
names = P._scriptNames(); print("   ", names); check("a name for every writing system", all(names.values()))
d = P.VoiceManagerDialog(None); F.answers.append(wx.NO); d._onRemoveAll(None); check("remove all: no", S.isInstalled("en-micro"), F.messages[-1])
d._onRemoveAll(None); check("remove all", not S.installed() and not d.removeAllButton.IsEnabled(), [F.messages[-1], [str(x) for x in S.dataDir().iterdir()]]); d.Close()
g.terminate(); check("gone", not F.settingsDialogs.NVDASettingsDialog.categoryClasses and not F.gui.mainFrame.sysTrayIcon.toolsMenu.items)
sys.stdout.flush(); os._exit(check.failed)
