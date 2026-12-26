import os, sys, time
sys.path.insert(0, sys.argv[1] + "/scripts/fakenvda"); sys.path.insert(0, sys.argv[2])
from synthDrivers.tinyVocaFast import SynthDriver
from synthDrivers._tinyVocaFast import textprep as E
from speech.commands import IndexCommand
for w in ["hello", "привет", "γειά", "שלום", "مرحبا", "नमस्ते", "ආයුබෝවන්", "สวัสดี", "안녕", "こんにちは", "你好", "Ünïcødé", "123", "x2"]:
    print(f"{w}: {E.wordScript(w)}", end="  ")
print()
print(E.splitByScript("Привет, Hello! Γειά σου 2 раза مرحبا 15.", lambda script: script or "ru"))
s = SynthDriver(); used = []; orig = s._engineObj.synthesize
def spy(text, voice, **k): used.append((voice.id, text)); return orig(text, voice, **k)
s._engineObj.synthesize = spy
def say(t):
    used.clear(); s.speak([t, IndexCommand(1)]); time.sleep(4); return used[:]
s.voice = "ru-F"
print("1) ru-F:", say("Привет, Hello! Γειά σου, друг."))
s.voice = "en-F2"
print("2) en-F2:", say("Hello, привет! 你好 world."))
s.voice = "ru-vanyaF1"
print("3) Vanya:", say("Откройте File, затем Γειά."))
s.autoScript = False
print("4) autoScript off, en-F2:", (setattr(s, "voice", "en-F2"), say("Hello привет."))[1])
s.terminate()
