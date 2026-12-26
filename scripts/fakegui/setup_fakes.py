import sys, types, wx
messages = []
def mod(name, **attrs):
    m = types.ModuleType(name); m.__dict__.update(attrs); sys.modules[name] = m; return m
class _Synth:
    name = "tinyVocaFast"; voice = "en-micro-a000"; saved = 0
    def saveSettings(self): _Synth.saved += 1
    def manner(self):
        from synthDrivers._tinyVocaFast import reader
        return reader.Manner(1.5, "sonic")
    @property
    def engine(self):
        from synthDrivers._tinyVocaFast import engine
        return engine.Engine()
synth = _Synth()
def changeVoice(which, voice): which.voice = voice; calls.append(voice)
calls = []
mod("ui", message=lambda t: messages.append(t))
mod("logHandler", log=types.SimpleNamespace(error=lambda *a, **k: messages.append(("LOGERROR", a)), warning=lambda *a, **k: None))
mod("globalPluginHandler", GlobalPlugin=type("GlobalPlugin", (), {"__init__": lambda self: None, "terminate": lambda self: None}))
mod("scriptHandler", script=lambda **k: (lambda f: f))
mod("synthDriverHandler", getSynth=lambda: synth, changeVoice=changeVoice, setSynth=lambda name: calls.append(name) or True)
class BoxSizerHelper:
    def __init__(self, parent, sizer): self.parent, self.sizer = parent, sizer
    def addLabeledControl(self, label, cls, **kw):
        self.sizer.Add(wx.StaticText(self.parent, label=label)); c = cls(self.parent, **kw); self.sizer.Add(c); return c
    def addItem(self, item): self.sizer.Add(item.sizer if isinstance(item, ButtonHelper) else item); return item
class ButtonHelper:
    def __init__(self, orientation): self.sizer = wx.BoxSizer(orientation)
    def addButton(self, parent, **kw): b = wx.Button(parent, **kw); self.sizer.Add(b); return b
guiHelper = mod("gui.guiHelper", BoxSizerHelper=BoxSizerHelper, ButtonHelper=ButtonHelper, BORDER_FOR_DIALOGS=10)
answers = []
class SettingsPanel(wx.Panel):
    def __init__(self, parent):
        super().__init__(parent); self.settingsSizer = wx.BoxSizer(wx.VERTICAL); self.makeSettings(self.settingsSizer); self.SetSizer(self.settingsSizer)
settingsDialogs = mod("gui.settingsDialogs", SettingsPanel=SettingsPanel, NVDASettingsDialog=type("NVDASettingsDialog", (), {"categoryClasses": []}))
class _Menu:
    items = []
    def Append(self, id, label): self.items.append(label); return label
    def Remove(self, item): self.items.remove(item)
gui = mod("gui", guiHelper=guiHelper, settingsDialogs=settingsDialogs, messageBox=lambda *a, **k: (messages.append(a[0]), answers.pop(0) if answers else wx.YES)[1],
          mainFrame=types.SimpleNamespace(prePopup=lambda: None, postPopup=lambda: None, sysTrayIcon=types.SimpleNamespace(toolsMenu=_Menu(), Bind=lambda *a: None)))
import os
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fakenvda"))  # config, nvwave, addonHandler, languageHandler
