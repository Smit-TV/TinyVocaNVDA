import sys, time
sys.path.insert(0, sys.argv[1] + "/scripts/fakenvda"); sys.path.insert(0, sys.argv[2])
from synthDrivers.tinyVocaFast import SynthDriver
from speech.commands import IndexCommand, LangChangeCommand
s = SynthDriver()
used = []
orig = s._engineObj.synthesize
def spy(text, voice, **k):
    used.append((voice.id, text)); return orig(text, voice, **k)
s._engineObj.synthesize = spy
def say(seq):
    used.clear(); s.speak(seq + [IndexCommand(1)]); time.sleep(6.0); return used[:]
print("English list:", [(k, v.displayName) for k, v in s.availableEnglishvoices.items()])
print("Russian list:", [(k, v.displayName) for k, v in s.availableRussianvoices.items()])
MIX = "Откройте меню File и нажмите Save."
s.voice = "ru-F"; print("1) voice ru-F, en auto:", s.englishVoice, s.russianVoice, say([MIX]))
s.englishVoice = "en-sobbieM"; print("2) en = sobbieM (male, other gender):", say([MIX]))
s.russianVoice = "ru-M"; print("3) ru = ru-M -> main voice now", s.voice, say([MIX]))
s.voice = "en-a000"; print("4) main en-a000 -> englishVoice", s.englishVoice, "russianVoice", s.russianVoice, say([MIX]))
s.englishVoice = "en-nf2"; print("5) englishVoice en-nf2 -> main", s.voice)
s.englishVoice = "auto"; print("6) auto while main is English ignored ->", s.englishVoice)
s.russianVoice = "auto"; print("7) russian auto ->", s.russianVoice, say([MIX]))
s.englishVoice = "ru-F"; print("8) wrong language ignored ->", s.englishVoice)
s.voice = "ru-vanyaF1"; s.englishVoice = "en-sobbieF"
print("9) LangChange en while Vanya:", say([LangChangeCommand("en"), "Hello world.", LangChangeCommand(None), "Привет."]))
s.terminate(); print("terminated OK")
