import sys, time
sys.path.insert(0, sys.argv[1] + "/scripts/fakenvda"); sys.path.insert(0, sys.argv[2])
from synthDrivers.tinyVocaFast import SynthDriver
from speech.commands import IndexCommand
s = SynthDriver(); used = []; orig = s._engineObj.synthesize
def spy(text, voice, **k): used.append((voice.id, text)); return orig(text, voice, **k)
s._engineObj.synthesize = spy
def say(*t):
    used.clear(); s.speak([*t, IndexCommand(1)]); time.sleep(4); return used[:]
print("voices:", len(s.availableVoices))
for vid, text in [("fr-F1", "Bonjour hello, привет ආයුබෝවන් 2 fois."), ("si-M1", "ආයුබෝවන් Linda, привет."),
                  ("ru-F", "Привет Bonjour ආයුබෝවන්."), ("tr-female", "Merhaba Ğ ş."), ("es-M2", "¿Hola? 123 كيف"),]:
    s.voice = vid; print(vid, "->", say(text))
s.voice = "fr-M1"; print("letter k fr ->", say("k")); s.voice = "ru-F"; print("letter k ru ->", say("k"))
s.terminate()
