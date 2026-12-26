"""Every voice package says a sentence: python3 test_voices.py <stage> <part> <parts> [out folder [packages...]] (TINY_VOCA_FAST_DATA: the voices)
Prints for each: length, loudness, time, and what differs from what is expected at other speeds and pitches."""
import sys, time, wave
from pathlib import Path
import numpy as np
stage, part, parts = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
out = Path(sys.argv[4]) if len(sys.argv) > 4 else None
sys.dont_write_bytecode = True
sys.path.insert(0, stage + "/synthDrivers")
from _tinyVocaFast import engine as E
TEXT = {
"en": "Hello, my name is Linda, and today is a good day.", "ru": "Привет, меня зовут Линда, сегодня хороший день.", "fr": "Bonjour, je m'appelle Linda, il fait beau.",
"es": "Hola, me llamo Linda y hoy es un buen día.", "nl": "Hallo, ik heet Linda en het is mooi weer.", "tr": "Merhaba, benim adım Linda, bugün hava güzel.",
"si": "ආයුබෝවන්, මගේ නම ලින්ඩා, අද හොඳ දවසක්.", "ar": "مرحبا، اسمي ليندا، واليوم يوم جميل.", "kk": "Сәлеметсіз бе, менің атым Линда, бүгін жақсы күн.",
"pt": "Olá, meu nome é Linda e hoje é um bom dia.", "de": "Hallo, ich heiße Linda und heute ist ein guter Tag.", "it": "Ciao, mi chiamo Linda e oggi è una bella giornata.",
"gu": "નમસ્તે, મારું નામ લિન્ડા છે, આજે સારો દિવસ છે.", "mg": "Manao ahoana, Linda no anarako, tsara ny andro androany.", "he": "שלום, קוראים לי לינדה, היום יום יפה.",
"zh": "你好，我叫小红，今天天气很好。", "sw": "Habari, jina langu ni Linda, leo ni siku nzuri.", "fa": "سلام، اسم من لیندا است، امروز روز خوبی است.",
"vi": "Xin chào, tôi tên là Linda, hôm nay trời đẹp.", "uz": "Salom, mening ismim Linda, bugun yaxshi kun.", "ur": "السلام علیکم، میرا نام لنڈا ہے، آج اچھا دن ہے۔",
"el": "Γεια σας, με λένε Λίντα, σήμερα είναι ωραία μέρα.", "hi": "नमस्ते, मेरा नाम लिंडा है, आज अच्छा दिन है।", "te": "నమస్కారం, నా పేరు లిండా, ఈ రోజు మంచి రోజు.",
"pl": "Cześć, mam na imię Linda, dzisiaj jest ładny dzień.", "ko": "안녕하세요, 제 이름은 린다입니다, 오늘 날씨가 좋아요.", "ja": "こんにちは、私の名前はリンダです、今日はいい天気です。",
"lg": "Gyebale ko, nze Linda, leero lunaku lulungi.", "bn": "নমস্কার, আমার নাম লিন্ডা, আজ ভালো দিন।", "sa": "नमस्ते, मम नाम लिण्डा, अद्य शोभनं दिनम्।",
"ml": "നമസ്കാരം, എന്റെ പേര് ലിൻഡ, ഇന്ന് നല്ല ദിവസമാണ്.", "be": "Вітаю, мяне завуць Лінда, сёння добры дзень.", "da": "Hej, jeg hedder Linda, og i dag er en god dag.",
"ta": "வணக்கம், என் பெயர் லிண்டா, இன்று நல்ல நாள்.", "kn": "ನಮಸ್ಕಾರ, ನನ್ನ ಹೆಸರು ಲಿಂಡಾ, ಇಂದು ಒಳ್ಳೆಯ ದಿನ.", "mr": "नमस्कार, माझे नाव लिंडा आहे, आज चांगला दिवस आहे.",
"pa": "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ, ਮੇਰਾ ਨਾਮ ਲਿੰਡਾ ਹੈ, ਅੱਜ ਚੰਗਾ ਦਿਨ ਹੈ।", "or": "ନମସ୍କାର, ମୋର ନାମ ଲିଣ୍ଡା, ଆଜି ଭଲ ଦିନ।", "sd": "नमस्ते, मुंहिंजो नालो लिंडा आहे, अॼु सुठो ॾींहुं आहे.",
"mni": "ꯈꯨꯔꯨꯝꯖꯔꯤ, ꯑꯩꯒꯤ ꯃꯤꯡ ꯂꯤꯟꯗꯥ ꯀꯧꯏ, ꯉꯁꯤ ꯅꯨꯃꯤꯠ ꯑꯁꯤ ꯐꯩ.", "ckb": "سڵاو، ناوم لیندایە، ئەمڕۆ ڕۆژێکی خۆشە.", "fi": "Hei, nimeni on Linda, ja tänään on hyvä päivä.", "bg": "Здравейте, казвам се Линда, днес е хубав ден.", "sr": "Здраво, зовем се Линда, данас је леп дан.",
"ku": "سلاڤ، ناڤێ من لیندایە، ئەڤرۆ ڕۆژەکا خۆشە."}
engine = E.Engine()
voices = {}
for v in E.availableVoices():
	voices.setdefault(v.model, v)
missing = set(E.MODELS) - set(voices)
if missing and part == 0: print("NOT USABLE", missing)
def say(voice, **how):
	start = time.perf_counter(); firstAt = None; chunks = []
	for pcm in engine.synthesize(TEXT[voice.language], voice, **how):
		firstAt = firstAt or time.perf_counter() - start
		chunks.append(np.frombuffer(pcm, "<i2") / 32768)
	sound = np.concatenate(chunks) if chunks else np.zeros(1)
	return sound, firstAt or 0, time.perf_counter() - start, len(chunks)
def pitch(x):  # median F0 by autocorrelation over loud frames
	found = []
	for i in range(0, x.size - 1200, 600):
		f = x[i:i + 1200] - x[i:i + 1200].mean()
		if np.sqrt((f * f).mean()) < 0.03: continue
		c = np.correlate(f, f, "full")[1199:]
		lag = 60 + int(np.argmax(c[60:400]))
		if c[lag] > 0.5 * c[0]: found.append(24000 / lag)
	return float(np.median(found)) if found else 0.0
only = sys.argv[5:]
for name in only or sorted(voices)[part::parts]:
	voice = voices[name]
	try:
		say(voice)  # loads
		engine._said.clear(); usual, firstAt, all_, n = say(voice)
		engine._said.clear(); fast = say(voice, speed=2.0)[0]
		engine._said.clear(); slow = say(voice, speed=0.6)[0]
		engine._said.clear(); high = say(voice, pitchShift=0.3)[0]
		again = say(voice, pitchShift=0.3)[2]
	except Exception as error:
		print(f"FAIL {name}: {type(error).__name__}: {error}", flush=True); continue
	t = usual.size / 24000
	rms = float(np.sqrt((usual ** 2).mean()))
	p, h = pitch(usual), pitch(high)
	notes = []
	if not 1.5 < t < 7: notes.append("LENGTH")
	if not 0.03 < rms < 0.35: notes.append("LOUDNESS")
	if not 0.4 < fast.size / usual.size < 0.62: notes.append("FAST %.2f" % (fast.size / usual.size))
	if not 1.4 < slow.size / usual.size < 2.0: notes.append("SLOW %.2f" % (slow.size / usual.size))
	if p and not 1.15 < h / p < 1.6: notes.append("PITCH %.2f" % (h / p))
	if not 0.75 < high.size / usual.size < 1.3: notes.append("HIGH LENGTH %.2f" % (high.size / usual.size))
	if again > 0.01: notes.append("REPEAT %.0f ms" % (again * 1000))
	print(f"{'ok  ' if not notes else 'LOOK'} {name:24} {voice.language:3} {t:4.1f} s rms {rms:.3f} F0 {p:3.0f} first {firstAt*1000:4.0f} all {all_*1000:4.0f} ms parts {n} {' '.join(notes)}", flush=True)
	if out:
		with wave.open(str(out / f"{name}.wav"), "wb") as w:
			w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes((usual * 32767).astype("<i2").tobytes())
	engine.forget()
