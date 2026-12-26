import sys, time, wave, threading
ADDON, OUT = sys.argv[1], sys.argv[2]
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/fakenvda"); sys.path.insert(0, ADDON)
import nvwave, synthDriverHandler as H
from speech.commands import IndexCommand, LangChangeCommand, BreakCommand, PitchCommand, RateCommand, CharacterModeCommand
from synthDrivers.tinyVocaFast import SynthDriver

events = []
H.synthIndexReached.register(lambda synth, index: events.append(("index", index, time.perf_counter())))
H.synthDoneSpeaking.register(lambda synth: events.append(("done", None, time.perf_counter())))
assert SynthDriver.check(), "check() failed"
t = time.perf_counter(); s = SynthDriver(); print(f"init: {(time.perf_counter()-t)*1000:.0f} ms; voices: {len(s.availableVoices)}")
print("  ", ", ".join(f"{k}={v.language}" for k, v in s.availableVoices.items()))
time.sleep(1.0)  # warm-up thread
P = nvwave.WavePlayer.instances[0]
def wait_done(timeout=60):
    t0 = time.time()
    while not any(e[0] == "done" for e in events) and time.time() - t0 < timeout: time.sleep(0.01)

# 1) indexes + done, mixed languages, prosody commands
events.clear()
s.speak(["Hello! ", IndexCommand(1), "Открыть файл, then press Ctrl+S 2 раза.", IndexCommand(2), BreakCommand(300),
         PitchCommand(offset=30), "Capital", PitchCommand(), IndexCommand(3),
         LangChangeCommand("ru_RU"), "Это русская фраза.", LangChangeCommand(None), "Back to English.", IndexCommand(4)])
wait_done()
print("1) events:", [(e[0], e[1]) for e in events])
assert [e[1] for e in events if e[0] == "index"] == [1, 2, 3, 4] and events[-1][0] == "done"

# 2) cancel in the middle: no more indexes/done from cancelled job
events.clear()
s.speak(["This is a long sentence that will be interrupted before it finishes playing. " * 3, IndexCommand(10), "More.", IndexCommand(11)])
time.sleep(0.5); s.cancel(); time.sleep(1.5)
print("2) after cancel:", [(e[0], e[1]) for e in events]); assert not events

# 3) key-navigation latency: speak() -> first audio fed, many times with cancel in between
lat = []
for word in ["button", "link", "heading level 2", "edit", "кнопка", "ссылка", "a", "б", "File menu", "Правка"] * 3:
    s.cancel(); P.firstFeedAt = None
    t = time.perf_counter(); s.speak([word, IndexCommand(99)])
    while P.firstFeedAt is None: time.sleep(0.0005)
    lat.append((P.firstFeedAt - t) * 1000)
lat.sort(); print(f"3) speak->first audio: median {lat[len(lat)//2]:.1f} ms, max {lat[-1]:.1f} ms")
s.cancel(); time.sleep(0.2)

# 4) say-all: several queued speak() calls, indexes in order, one done per call
events.clear()
for i in range(5):
    s.speak([f"Sentence number {i+1} of the say all test. ", IndexCommand(100 + i)])
wait = time.time()
while sum(e[0] == "index" for e in events) < 5 and time.time() - wait < 60: time.sleep(0.01)
print("4) say-all indexes:", [e[1] for e in events if e[0] == "index"], "dones:", sum(e[0] == "done" for e in events))

# 5) rate / boost / pitch / voice settings, record demo per voice
s.cancel(); time.sleep(0.2)
for rate, boost in [(0, False), (50, False), (75, False), (100, False), (100, True)]:
    s.rate, s.rateBoost = rate, boost; print(f"5) rate {rate} boost {boost} -> model x stretch = {s._speeds(rate)}")
s.rate, s.rateBoost = 50, False
s.voice = "en-nf2"; s.voice = "ru-M"; s.voice = "en-am6"
print("   voice:", s.voice, "preferred:", s._preferred)
events.clear(); P.recorded.clear()
s.speak(["Male assistant voice reads English, а русский текст читает мужской русский голос.", IndexCommand(1)]); wait_done()
with wave.open(f"{OUT}/driver_mixed_male.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(bytes(P.recorded))
print("   wrote driver_mixed_male.wav", len(P.recorded)/48000, "s")

# 6) pause/resume and terminate
events.clear(); s.speak(["Pause test sentence, quite long, so that we can pause in the middle.", IndexCommand(7)])
time.sleep(0.3); s.pause(True); time.sleep(0.8); n = len(events); s.pause(False); wait_done()
print("6) events during pause:", n, "after:", [(e[0], e[1]) for e in events])
s.terminate(); print("terminated OK")
