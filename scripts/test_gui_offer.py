import sys, time
sys.path[:0] = [sys.argv[1] + "/scripts/fakegui", sys.argv[2], sys.argv[2] + "/synthDrivers", sys.argv[2] + "/globalPlugins"]
import wx; app = wx.App(False)
import setup_fakes as F, synthDrivers, tinyVocaFastVoices as P
frame = wx.Frame(None); frame.prePopup = lambda: None; frame.postPopup = lambda: None; F.gui.mainFrame = frame
F.gui.mainFrame.sysTrayIcon = type("T", (), {"toolsMenu": wx.Menu(), "Bind": lambda *a: None})()
g = P.GlobalPlugin(); end = time.time() + 6
while time.time() < end: wx.Yield(); time.sleep(0.05)
print("said:", F.messages, "| manager open:", P.VoiceManagerDialog._instance is not None)
