import sys, time, wave, string
sys.path.insert(0, sys.argv[1] + "/scripts/fakenvda"); sys.path.insert(0, sys.argv[2])
from synthDrivers.tinyVocaFast import SynthDriver
from speech.commands import IndexCommand, CharacterModeCommand
s = SynthDriver()
used = []; orig = s._engineObj.synthesize
def spy(text, voice, **k):
    used.append((voice.id, text, k.get("characterMode"))); return orig(text, voice, **k)
s._engineObj.synthesize = spy
def say(seq, wait=1.5):
    used.clear(); s.speak(seq + [IndexCommand(1)]); time.sleep(wait); return used[:]
s.voice = "en-F2"
print("char mode k:", say([CharacterModeCommand(True), "k", CharacterModeCommand(False)]))
print("word 'a'   :", say(["a"]), "| char 'a':", say([CharacterModeCommand(True), "a"]))
s.voice = "ru-vanyaF1"; print("Vanya + k  :", say([CharacterModeCommand(True), "k"]))
s.voice = "ru-F"; print("ru-F + K   :", say(["K"]))
s.terminate()
# audio: every letter, as Linda spells them, plus the old way for k
sys.path.insert(0, sys.argv[2] + "/synthDrivers")
from _tinyVocaFast import engine as E
eng = E.Engine(); v = E.VOICES_BY_ID["en-F2"]; gap = E.silence(300)
chunks = []
for ch in string.ascii_lowercase:
    chunks += list(eng.synthesize(ch, v, characterMode=True)) + [gap]
with wave.open(sys.argv[3], "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(chunks))
for ch in "akz":
    n = sum(len(c) for c in eng.synthesize(ch, v, characterMode=True)); print(f"{ch}: {n/48000:.2f}s")
print("ok")
