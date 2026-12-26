import os, sys, time
sys.path[:0] = [sys.argv[1] + "/scripts/fakegui", sys.argv[2], sys.argv[2] + "/synthDrivers"]
import wx
app = wx.App(False)
import setup_fakes as F
sys.path.insert(0, sys.argv[2] + "/globalPlugins")
import synthDrivers  # namespace for "synthDrivers._tinyVocaFast"
import tinyVocaFastVoices as P
from _tinyVocaFast import voicestore as S
d = P.VoiceManagerDialog(None); d.Show()
def pump(cond, timeout=120):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        wx.Yield(); time.sleep(0.02)
    return cond()
print("items:"); [print("  ", d.list.GetString(i)) for i in range(d.list.GetCount())]
i = d._ids.index("en-micro"); d.list.SetSelection(i); d._update()
print("selected:", d.list.GetStringSelection(), "| install enabled:", d.installButton.IsEnabled(), "remove enabled:", d.removeButton.IsEnabled())
print("details:", d.details.GetValue().replace("\n", " | "))
d._onRemove(None); print("after remove:", S.isInstalled("en-micro"), "| item:", d.list.GetString(i), "| synth calls:", F.calls, "| said:", F.messages[-1])
F.messages.clear(); d._onInstall(None)
print("while downloading: button =", d.installButton.GetLabel(), "| list enabled:", d.list.IsEnabled())
ok = pump(lambda: not d._busy); print("download finished:", ok, "| installed:", S.isInstalled("en-micro"), "| said:", F.messages, "| synth calls:", F.calls)
# cancel
d._onRemove(None); F.messages.clear(); d._onInstall(None); time.sleep(0.3); wx.Yield(); d._onInstall(None)
pump(lambda: not d._busy); print("cancel:", F.messages, "| installed:", S.isInstalled("en-micro"), "| button:", d.installButton.GetLabel(), d.installButton.IsEnabled())
d._onInstall(None); pump(lambda: not d._busy); print("reinstalled:", S.isInstalled("en-micro"))
d.Close(); print("closed, instance:", P.VoiceManagerDialog._instance)
