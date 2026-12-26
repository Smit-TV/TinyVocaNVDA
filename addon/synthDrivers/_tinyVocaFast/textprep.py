# Tiny Voca Fast — what happens to text before a front end sees it. No NVDA imports.
# Copyright 2026. Licensed under the Apache License 2.0.
"""Writing systems, emoji, abbreviations, long numbers and sentence splitting: the Android app's TextPrep.kt and
TextRules.kt. What Linda does itself (symbol levels, capital letters, the user's speech dictionaries) is not here."""

from __future__ import annotations

import bisect
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# ---- writing systems ----

# By Unicode block. Only letters are looked up.
_SCRIPT_RANGES = sorted([
	(0x0041, 0x024F, "Latin"), (0x1E00, 0x1EFF, "Latin"), (0x2C60, 0x2C7F, "Latin"), (0xA720, 0xA7FF, "Latin"),
	(0x0370, 0x03FF, "Greek"), (0x1F00, 0x1FFF, "Greek"),
	(0x0400, 0x052F, "Cyrillic"), (0x1C80, 0x1C8F, "Cyrillic"), (0x2DE0, 0x2DFF, "Cyrillic"), (0xA640, 0xA69F, "Cyrillic"),
	(0x0530, 0x058F, "Armenian"), (0x0590, 0x05FF, "Hebrew"), (0xFB1D, 0xFB4F, "Hebrew"),
	(0x0600, 0x06FF, "Arabic"), (0x0750, 0x077F, "Arabic"), (0x08A0, 0x08FF, "Arabic"), (0xFB50, 0xFDFF, "Arabic"),
	(0xFE70, 0xFEFF, "Arabic"), (0x0700, 0x074F, "Syriac"), (0x0780, 0x07BF, "Thaana"),
	(0x0900, 0x097F, "Devanagari"), (0xA8E0, 0xA8FF, "Devanagari"), (0x0980, 0x09FF, "Bengali"),
	(0x0A00, 0x0A7F, "Gurmukhi"), (0x0A80, 0x0AFF, "Gujarati"), (0x0B00, 0x0B7F, "Oriya"), (0x0B80, 0x0BFF, "Tamil"),
	(0x0C00, 0x0C7F, "Telugu"), (0x0C80, 0x0CFF, "Kannada"), (0x0D00, 0x0D7F, "Malayalam"), (0x0D80, 0x0DFF, "Sinhala"),
	(0x0E00, 0x0E7F, "Thai"), (0x0E80, 0x0EFF, "Lao"), (0x0F00, 0x0FFF, "Tibetan"), (0x1000, 0x109F, "Myanmar"),
	(0x10A0, 0x10FF, "Georgian"), (0x1C90, 0x1CBF, "Georgian"), (0x1100, 0x11FF, "Hangul"), (0x3130, 0x318F, "Hangul"),
	(0xAC00, 0xD7AF, "Hangul"), (0x1200, 0x139F, "Ethiopic"), (0x1780, 0x17FF, "Khmer"),
	(0xABC0, 0xABFF, "Meetei Mayek"), (0xAAE0, 0xAAFF, "Meetei Mayek"),
	(0x3040, 0x30FF, "Kana"), (0x31F0, 0x31FF, "Kana"), (0xFF66, 0xFF9F, "Kana"),
	(0x3400, 0x4DBF, "Han"), (0x4E00, 0x9FFF, "Han"), (0xF900, 0xFAFF, "Han"), (0x20000, 0x2FA1F, "Han"),
])
_SCRIPT_STARTS = [r[0] for r in _SCRIPT_RANGES]

#: Not a script: Kazakh text, which is written in Cyrillic but read by a voice of its own (kazakhWords).
KAZAKH = "Kazakh"

#: Languages written in each script, most likely first: when text switches to another script, the
#: first of these that has an installed voice reads it.
SCRIPT_LANGUAGES = {
	"Latin": ["en", "fr", "es", "de", "it", "pt", "nl", "tr", "vi", "pl", "cs", "da", "sv", "fi", "id", "sw", "lg", "uz", "mg"],
	KAZAKH: ["kk"],
	"Cyrillic": ["ru", "uk", "be", "bg", "sr", "mk", "kk", "ky", "mn"], "Greek": ["el"], "Armenian": ["hy"],
	"Hebrew": ["he"], "Arabic": ["ar", "fa", "ur", "ckb", "ku"], "Syriac": ["syr"], "Thaana": ["dv"],
	"Devanagari": ["hi", "mr", "ne", "sa", "sd"], "Bengali": ["bn"], "Gurmukhi": ["pa"], "Gujarati": ["gu"], "Oriya": ["or"],
	"Tamil": ["ta"], "Telugu": ["te"], "Kannada": ["kn"], "Malayalam": ["ml"], "Meetei Mayek": ["mni"], "Sinhala": ["si"], "Thai": ["th"],
	"Lao": ["lo"], "Tibetan": ["bo"], "Myanmar": ["my"], "Georgian": ["ka"], "Hangul": ["ko"], "Ethiopic": ["am"],
	"Khmer": ["km"], "Kana": ["ja"], "Han": ["zh", "ja"],
}
LANGUAGE_SCRIPTS: dict[str, str] = {}
for _script, _languages in SCRIPT_LANGUAGES.items():
	for _language in _languages:
		LANGUAGE_SCRIPTS.setdefault(_language, _script)


def scriptOf(char: str) -> str | None:
	if not char.isalpha():
		return None
	code = ord(char)
	i = bisect.bisect_right(_SCRIPT_STARTS, code) - 1
	if i >= 0 and code <= _SCRIPT_RANGES[i][1]:
		return _SCRIPT_RANGES[i][2]
	return None


def wordScript(word: str) -> str | None:
	"""The script of a word: that of its first letter with a known script."""
	for char in word:
		script = scriptOf(char)
		if script:
			return script
	return None


_WORD = re.compile(r"\S+")


def _scriptParts(word: str) -> list[tuple[str | None, str]]:
	"""A word cut where its letters change alphabet; marks and digits stay with the letters before them."""
	parts: list[list] = []
	for char in word:
		script = scriptOf(char)
		if not parts:
			parts.append([script, char])
		elif script is None or script == parts[-1][0]:
			parts[-1][1] += char
		elif parts[-1][0] is None:
			parts[-1][0] = script
			parts[-1][1] += char
		else:
			parts.append([script, char])
	return [(script, piece) for script, piece in parts]


_KAZAKH_LETTERS = frozenset("әғқңөұүһіӘҒҚҢӨҰҮҺІ")
_WITHOUT_I = _KAZAKH_LETTERS - set("іІ")
# Russian words that are not Kazakh ones too (as "он", "не", "да" and "от" are).
_RUSSIAN_WORDS = frozenset(("и в на что это с я как по к из за для но вы мы они она её его был была было были есть так или "
	"уже если только привет спасибо мне меня вас нас вам нам можно нет где когда при до под над чтобы").split())
_RUSSIAN_ENDING = re.compile(r".{2,}(ться|ть|ого|его|ый|ая|ые|ешь|ишь|ает|ют)")


def _strip(word: str, keep=str.isalnum) -> str:
	start, end = 0, len(word)
	while start < end and not keep(word[start]):
		start += 1
	while end > start and not keep(word[end - 1]):
		end -= 1
	return word[start:end]


def kazakhWords(text: str, words: list, byDefault: bool, letters: frozenset = _KAZAKH_LETTERS) -> list[bool]:
	"""For each word, whether it is Kazakh. A sentence is Kazakh when more than a third of its Cyrillic words
	have a letter Russian lacks; one that says neither (no such letters, nothing clearly Russian) goes with
	`byDefault` or the sentence before it. In other sentences only the words with those letters are. `letters`: those
	that are Kazakh and not of the text's own language."""
	out = [False] * len(words)
	previous, start = byDefault, 0
	for i, match in enumerate(words):
		tail = match.group().rstrip("\"'»”)")
		if not (i == len(words) - 1 or tail[-1:] in tuple(".!?…") or "\n" in text[match.end():words[i + 1].start()]):
			continue
		cyrillic = [n for n in range(start, i + 1) if wordScript(words[n].group()) == "Cyrillic"]
		marked = [n for n in cyrillic if letters.intersection(words[n].group())]
		plain = [_strip(words[n].group().lower(), str.isalpha) for n in cyrillic]
		russian = any(w in _RUSSIAN_WORDS or _RUSSIAN_ENDING.fullmatch(w) for w in plain)
		if not cyrillic:
			whole = previous
		elif len(marked) * 3 > len(cyrillic) and not (russian and len(marked) * 2 < len(cyrillic)):
			whole = True
		else:
			whole = not russian and (byDefault or previous)
		for n in (cyrillic if whole else marked):
			out[n] = True
		previous, start = whole, i + 1
	return out


def splitByScript(text: str, pick, kazakh: bool | None = None, sharesI: bool = False) -> list[tuple[object, str]]:
	"""Mixed text as (voice, text) runs; `pick(script)` names the voice (or anything else) for a script, None being text
	without letters. Words with no letters (numbers, symbols) join the next word, so "2 раза" is read in Russian and
	"page 2" in English; at the end of the text they join the run before them. `kazakh`: None leaves Kazakh in "Cyrillic";
	otherwise it is told apart as KAZAKH, and is what unclear text is taken for or not."""
	runs: list[list] = []
	pending = ""
	position = 0
	words = list(_WORD.finditer(text))
	isKazakh = kazakhWords(text, words, kazakh, _WITHOUT_I if sharesI else _KAZAKH_LETTERS) if kazakh is not None else None
	for n, match in enumerate(words):
		before = text[position:match.start()]
		position = match.end()
		# A word that mixes alphabets ("aа", "Wi-Фи") is split where the alphabet changes.
		for i, (script, part) in enumerate(_scriptParts(match.group())):
			piece = part if i else before + part
			if script is None:
				pending += piece
				continue
			if script == "Cyrillic" and isKazakh and isKazakh[n]:
				script = KAZAKH
			voice = pick(script)
			piece, pending = pending + piece, ""
			if runs and runs[-1][0] == voice:
				runs[-1][1] += piece
			else:
				runs.append([voice, piece])
	if pending:
		if runs:
			runs[-1][1] += pending
		else:
			runs.append([pick(None), pending])
	return [(voice, chunk.strip()) for voice, chunk in runs if chunk.strip()]


def ownText(text: str, script: str | None) -> str:
	"""`text` without what is written in another alphabet than `script` (a voice's own): a voice reads its own language
	only, and an alphabet without a voice is not read. Latin letters stay, since names, addresses and units are written
	in them everywhere, and so does a single Greek letter, a sign of mathematics (π, μ). Empty if nothing else is left."""
	if script is None or text.isascii():
		return text
	own = "Cyrillic" if script == KAZAKH else script

	def other(i):
		s = scriptOf(text[i])
		if s is None or s in (own, "Latin") or (own == "Kana" and s == "Han"):
			return False
		return s != "Greek" or (i > 0 and scriptOf(text[i - 1]) == s) or (i + 1 < len(text) and scriptOf(text[i + 1]) == s)

	out = []
	left = leaving = False
	for i, char in enumerate(text):
		if other(i) or (leaving and unicodedata.category(char)[0] == "M"):
			if not leaving:
				out.append(" ")
			leaving = left = True
		else:
			leaving = False
			out.append(char)
	if not left:
		return text
	# the marks around what was left out ("《》", "，") are no text of their own
	if not any(c.isalnum() or ord(c) > 0xFFFF for c in out):
		return ""
	return re.sub(" {2,}", " ", "".join(out)).strip()


def foreignWords(text: str, script: str | None) -> list[str]:
	"""The words of `text` with letters of another alphabet than `script` (a voice's own)."""
	own = {"Cyrillic" if script == KAZAKH else script, None}
	if script == "Kana":
		own.add("Han")  # Japanese is written in both
	words = dict.fromkeys(_strip(m.group()) for m in _WORD.finditer(text))
	return [w for w in words if w and wordScript(w) not in own]


def replaceWords(text: str, words, to) -> str:
	"""`words` in `text` as `to` gives them."""
	if not words:
		return text

	def replaced(match):
		word = _strip(match.group())
		return match.group().replace(word, to(word), 1) if word in words else match.group()

	return _WORD.sub(replaced, text)


# ---- letters voices do not know ----

_SMALL_CAPITALS = dict(zip("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡʏᴢ", "abcdefghijklmnopqrstuvwyz", strict=True))
_INVISIBLE = frozenset("\u00ad\u200b\u2060\ufeff")


def _plain(char: str) -> str:
	code = ord(char)
	if char in _INVISIBLE:
		return ""
	if char in _SMALL_CAPITALS:
		return _SMALL_CAPITALS[char]
	if 0x2460 <= code <= 0x2473:
		return f" {code - 0x245F} "
	if (0x1D400 <= code <= 0x1D7FF or 0xFF01 <= code <= 0xFF5E or 0xFF66 <= code <= 0xFF9F or 0xFB00 <= code <= 0xFB06
			or 0x24B6 <= code <= 0x24E9 or (0x2100 <= code <= 0x214F and char.isalpha())):
		return unicodedata.normalize("NFKC", char)
	if 0x1F130 <= code <= 0x1F149:
		return chr(65 + code - 0x1F130)
	if 0x1F150 <= code <= 0x1F169:
		return chr(65 + code - 0x1F150)
	return char


def plainLetters(text: str) -> str:
	"""Decorated letters and digits (𝓱𝓮𝓵𝓵𝓸, ｆｕｌｌ, ʜᴇʟʟᴏ, 🅗, ①, ligatures) as the plain ones they stand for: front ends
	leave them out. Invisible marks inside words (soft hyphens, zero-width spaces) are taken out."""
	return text if text.isascii() else "".join(map(_plain, text))


# ---- sentences ----

DEFAULT_SPLIT_SYMBOLS = ".!?…;:"
_FILE_THEN_NUMBER = re.compile(r"(?<!\S)(\S*[^\W_]\.[^\W\d_][^\W_]{1,4})[ \t]+(?=\d)")
_TIME_THEN_NUMBER = re.compile(r"(?<!\S)(\d{1,2}:\d\d(?::\d\d)?)[ \t]+(?=\d+(?![\d:]))")
_SHORT_FORMS = frozenset(("mr mrs ms dr prof st no vs ул им стр рис тел кв тыс руб коп др пр см напр проф "
	"вул праспр просп зав пл корп вобл обл тэл стар гл гадз хв").split())
_LONG_SIGNS = frozenset("=+*/^<>%$€£×÷±≤≥≠")


def spokenLength(text: str) -> int:
	"""About how many letters `text` has when it is said: "7" is "seven" and "=" is "equals"."""
	return sum(5 if c.isdecimal() else 7 if c in _LONG_SIGNS else 1 for c in text)


def breakList(text: str) -> str:
	"""A line break after the file name and after the time in "app-20261204.apk 58.4 MB 2026-12-04 21:05 227 downloads", as
	screen readers join the lines of a list: they are different things, and the first is heard sooner."""
	if spokenLength(text) < 100:
		return text
	return _TIME_THEN_NUMBER.sub("\\1\n", _FILE_THEN_NUMBER.sub("\\1\n", text))


def _endsShortForm(text: str) -> bool:
	"""Is the stop at the end of `text` that of an initial or a short form ("А. С. Пушкин", "ул. Абая", "Dr. Smith")?"""
	match = re.search(r"([^\W\d_]*)\.$", text)
	return bool(match) and (len(match.group(1)) == 1 or match.group(1).lower() in _SHORT_FORMS)


def splitSentences(text: str, symbols: str = DEFAULT_SPLIT_SYMBOLS) -> list[str]:
	"""Text split after any of `symbols` when a space follows (and at line breaks), so each piece is spoken as soon as it is
	ready. A short form stays with the word it belongs to: alone, "г." is no word and "С." is hardly heard."""
	out = []
	start = i = 0
	while i < len(text):
		c = text[i]
		after = text[i + 1:i + 2]
		if c == "\n" or (c in symbols and (not after or after.isspace())):
			if not (c == "." and after and after != "\n" and _endsShortForm(text[start:i + 1])):
				while text[i + 1:i + 2] and text[i + 1] in symbols:  # closing marks ("?!", "...") stay with their sentence
					i += 1
				out.append(text[start:i + 1])
				start = i + 1
		i += 1
	out.append(text[start:])
	return [piece.strip() for piece in out if piece.strip()]


def splitFirstClause(pieces: list[str], minLength: int = 60, minPart: int = 15) -> list[str]:
	"""The first piece cut at its first clause mark (, ; : — ، ؛) when it is long: the model takes time in proportion to the
	length of a piece, and the first piece is what is waited for. The mark stays with the first part, so it ends as a
	clause, not a sentence. Short pieces are left whole."""
	if not pieces or spokenLength(pieces[0]) < minLength:
		return pieces
	first = pieces[0]
	for i in range(minPart - 1, len(first) - minPart):
		if first[i] in ",;:—،؛" and first[i + 1].isspace():
			if first[i] == "," and first[i - 1].isdecimal() and first[i + 2:i + 3].isdecimal():
				continue  # not inside a number
			return [first[:i + 1].strip(), first[i + 1:].strip(), *pieces[1:]]
	return pieces


def splitLongStart(pieces: list[str], longest: int = 160, target: int = 90) -> list[str]:
	"""A long first piece without a clause mark, cut between two words. Not beside a number, which must be heard as one,
	except before the next number of a list ("1 B 2 A 3 C")."""
	if not pieces or spokenLength(pieces[0]) <= longest:
		return pieces
	first = pieces[0]

	def plain(word):
		return len(word) > 1 and word.isalpha()

	spoken = 0
	for i, char in enumerate(first):
		spoken += spokenLength(char)
		if char != " " or spoken < target:
			continue
		if spokenLength(first[i:]) < 40:
			break
		before = first[:i].split(" ")[-2:]
		after = first[i + 1:].split(" ", 1)[0]
		item = (len(before) == 2 and before[0][:1].isdecimal() and len(before[1]) == 1 and before[1].isalpha()
			and after[:1].isdecimal())
		if item or (spoken < longest and plain(before[-1]) and plain(after)):
			return [first[:i], first[i + 1:], *pieces[1:]]
	return pieces


# Words that begin with the letter of "and" (و) without meaning it.
_NOT_AND = frozenset(("واحد واحدة وزارة وزير وزراء وسائل وسيلة والد والدة والدي وظيفة وظائف وثيقة وثائق وجود وجوه وحدة وحدات وحده وحدها "
	"وطني وطنية وضوح وصول وفاة وقوع وكالة ولاية ولادة وباء واجب واجبات واضح واضحة واسع واسعة").split())
_SHORT_AND = frozenset("ولا وهو وهي وهم وقد ومن وما ولم ولن وأن وإن وان وفي وعن ومع وكل ولو".split())
# Arabic words that belong to the one after them.
_LEANING = frozenset(("ما لا لم لن في من على إلى الى عن أن إن ان أو ثم قد كل مع بين هذا هذه ذلك تلك هو هي كان كانت الذي التي الذين كيف بعض "
	"غير عند عندما قبل بعد حتى دون لكن لأن أي يا هل سوف منذ خلال ولا وما ولم ولن وفي ومن وعن ومع وقد وهو وهي وأن وإن وكل").split())


def splitArabic(pieces: list[str], start: bool) -> list[str]:
	"""Arabic is given its vowels before it is said, a whole piece at once, and is often written without marks: a long piece
	is cut, best before "and" (و), where a speaker takes breath too. With `start` the first part is short, for it is waited
	for. Not beside a number."""
	wanted = 50 if start else 150

	def isAnd(word):
		return word in _SHORT_AND or (len(word) > 3 and word[0] == "و" and word not in _NOT_AND)

	def after(text, i):
		return text[i + 1:].split(" ", 1)[0]

	def fits(text, i):
		word, following = text[:i].rsplit(" ", 1)[-1], after(text, i)
		return (len(word) > 1 and word not in _LEANING and len(following) > 1 and following not in ("جدا", "جداً")
			and not any(c.isdecimal() for c in word + following))

	out = []
	for piece in pieces:
		while len(piece) > wanted * 4 // 3:
			cuts = [i for i, c in enumerate(piece) if c == " " and wanted * 3 // 5 <= i <= wanted * 5 // 3
				and len(piece) - i > 25 and fits(piece, i)]
			cuts = [i for i in cuts if isAnd(after(piece, i))] or cuts
			if not cuts:
				break
			cut = min(cuts, key=lambda i: abs(i - wanted))
			out.append(piece[:cut].strip())
			piece = piece[cut + 1:].strip()
			wanted = 150
		wanted = 150
		out.append(piece)
	return out


def splitEquations(text: str) -> list[str]:
	"""With sentence splitting off: a list of equations is not one sentence, they do not belong together."""
	def isEquation(line):
		return any(c in "=<>≤≥≠≈" for c in line) or " equals " in line

	lines = [line for line in text.splitlines() if line.strip()]
	if sum(map(isEquation, lines)) < 2:
		return [text]
	out: list[str] = []
	for i, line in enumerate(lines):
		if i and not isEquation(line) and not isEquation(lines[i - 1]):
			out[-1] += "\n" + line
		else:
			out.append(line)
	return out


def splitLines(text: str) -> list[str]:
	"""With sentence splitting off, a text is read whole, but the first line of a long one is not waited for with the others."""
	pieces = splitEquations(text)
	if len(pieces) > 1 or spokenLength(text) < 100:
		return pieces
	first, newline, rest = text.lstrip().partition("\n")
	rest = rest.strip()
	if not newline or not rest or rest[0].islower():  # a sentence that goes on
		return pieces
	return [first.strip(), rest]


# ---- numbers and abbreviations ----

_LONG_NUMBER = re.compile(r"(?<!\d)(?<!\d[.,])\d{7,}(?!\d)(?![.,]\d)")


def digitByDigit(text: str) -> str:
	"""Numbers of 7 digits or more (phone numbers, codes) with their digits apart: "1234567" as "1 2 3 4 5 6 7"."""
	def apart(match):
		before = " " if text[max(0, match.start() - 1):match.start()].isalpha() else ""
		after = " " if text[match.end():match.end() + 1].isalpha() else ""
		return before + " ".join(match.group()) + after

	return _LONG_NUMBER.sub(apart, text)


_SQUARED = frozenset("m mm cm dm km ft in м мм см дм км".split())


def smallNumbers(text: str, reads) -> str:
	"""½ and ² written as plain numbers where the front end leaves them out (Russian and Kazakh read "10²" as "10").
	`reads(with, without)`: does the front end say more for the first text than for the second?"""
	if text.isascii():
		return text

	def small(char):
		return unicodedata.category(char) == "No"

	out = []
	for i, c in enumerate(text):
		if not small(c):
			out.append(c)
			continue
		before, after = text[i - 1:i] if i else "", text[i + 1:i + 2]
		raised = c in "²³¹" or "\u2070" <= c <= "\u2089"
		# Vietnamese reads "5²" and "m²", but leaves the sign out after a word: a note's number ("word²")
		word = re.search(r"[^\W\d_]*$", text[:i]).group() if raised else ""
		said = not word or word.lower() in _SQUARED or reads(word + c, word)
		if said and (reads("5" + c, "5") if raised or before.isdecimal() else reads(c, "")):
			out.append(c)
			continue
		# the digits of one exponent (10¹²) stay together, and the word after it apart (H₂O)
		out.append(("" if before and small(before) else " ") + unicodedata.normalize("NFKC", c).replace("\u2044", "/")
			+ (" " if after.isalpha() else ""))
	return "".join(out)


# ---- names with signs, and addresses ----

_PLUS_PLUS = re.compile(r"(?<=[^\W\d_])\+\+(?!\+)")
_SHARP_NAME = re.compile(r"(?<![^\W_])([A-GJ])#(?![^\W_]|#)")
_SHARP = {
	"ru": "шарп", "kk": "шарп", "ja": "シャープ", "ko": "샤프", "zh": "井", "el": "σαρπ", "he": "שארפ", "ar": "شارب",
	"fa": "شارپ", "ur": "شارپ", "hi": "शार्प", "gu": "શાર્પ", "te": "షార్ప్", "si": "ෂාප්", "bn": "শার্প", "sa": "शार्प",
	"ml": "ഷാർപ്പ്", "be": "шарп", "bg": "шарп", "sr": "шарп", "ta": "ஷார்ப்", "kn": "ಶಾರ್ಪ್", "mr": "शार्प", "pa": "ਸ਼ਾਰਪ", "or": "ସାର୍ପ୍", "sd": "शार्प",
	"mni": "ꯁꯥꯔꯞ", "ckb": "شارپ", "ku": "شارپ",
}


def signedNames(text: str, language: str) -> str:
	""""C++" and "C#" as they are said, "C plus plus" and "C sharp": many front ends read both as "C"."""
	plus = _names("symbols", language).get("+")
	out = text
	if plus and "++" in out:
		out = _PLUS_PLUS.sub(lambda m: f" {plus} {plus} ", out)
	if "#" in out:
		out = _SHARP_NAME.sub(lambda m: f"{m.group(1)} {_SHARP.get(language, 'sharp')}", out)
	return text if out == text else re.sub(r" (?=[.,!?;:)])", "", re.sub(" {2,}", " ", out)).strip()


_HOST = re.compile(r"(?<![\w.-])[\w-]+(?:\.[\w-]+)+")
_MAIL = re.compile(r"(?<=[\w-])@(?=[^\W_])")
_DOT = "\u2024"  # in the tables of symbols: the name of "." inside an address
# What a site's or a file's name ends in: the codes of the countries, and others.
_ENDINGS = frozenset((
	"ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bl bm bn bo bq br bs bt bv bw by bz ca cc cd cf cg ch ci "
	"ck cl cm cn co cr cu cv cw cx cy cz de dj dk dm do dz ec ee eg eh er es et fi fj fk fm fo fr ga gb gd ge gf gg gh gi gl gm gn gp gq "
	"gr gs gt gu gw gy hk hm hn hr ht hu id ie il im in io iq ir is it je jm jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls "
	"lt lu lv ly ma mc md me mf mg mh mk ml mm mn mo mp mq mr ms mt mu mv mw mx my mz na nc ne nf ng ni nl no np nr nu nz om pa pe pf pg "
	"ph pk pl pm pn pr ps pt pw py qa re ro rs ru rw sa sb sc sd se sg sh si sj sk sl sm sn so sr ss st sv sx sy sz tc td tf tg th tj tk "
	"tl tm tn to tr tt tv tw tz ua ug um us uy uz va vc ve vg vi vn vu wf ws ye yt za zm zw "
	"su eu uk ac rf com org net edu gov mil int info biz name pro mobi asia app dev xyz site online shop store tech club live world "
	"space cloud email news blog wiki media top icu bank travel website digital studio moscow tatar рф рус қаз укр бел срб мкд мон дети онлайн орг ком "
	"txt pdf doc docx xls xlsx ppt pptx odt rtf csv zip rar apk exe iso mp3 mp4 wav ogg avi mkv jpg jpeg png gif svg htm html css js json xml yml php log epub fb2").split())


def _isAddress(text: str, at: int, name: str) -> bool:
	parts = name.split(".")
	last = parts[-1]
	if parts[0].lower() == "www" or text[max(0, at - 1):at] == "@" or (at >= 3 and text.startswith("://", at - 3)):
		return any(c.isalpha() for c in name)
	# "e.g.in" is not one; nor is "home.It", where a space was forgotten
	return (all(len(part) != 1 for part in parts[1:]) and last.lower() in _ENDINGS
		and (last != "kg" or any(c.isalpha() for c in parts[0])) and (last == last.lower() or name == name.upper()))


def addresses(text: str, language: str, reads) -> str:
	"""The points of "mysite.kz" and "notes.txt", and the @ before such a name, as words: front ends say them at ".com" at
	the most, and read the rest as "mysite kz". `reads(with, without)`: does the front end itself say the points of this
	one? It is then left as it is, with the "https://" before it and what follows."""
	if "." not in text or not _HOST.search(text):
		return text
	names = _names("symbols", language)
	dot = names.get(_DOT) or names.get(".")
	if not dot:
		return text

	def said(match):
		name, start = match.group(), match.start()
		if not _isAddress(text, start, name):
			return name
		scheme = re.search(r"[^\W\d_]*$", text[:start - 3]).group() + "://" if start >= 3 and text.startswith("://", start - 3) else ""
		site = name.removeprefix("www.")
		# "mysite.kz/news" is read with its points and "/" where "mysite.kz" alone is not
		path = re.match(r"\S*", text[match.end():]).group() if text[match.end():match.end() + 1] == "/" else ""
		if "." in site and reads(scheme + site + path, scheme + site.replace(".", " ") + path):
			return name
		return name.replace(".", f" {dot} ")

	out = _HOST.sub(said, text)
	if "@" in out and names.get("@") and not reads("a@b", "a b"):
		out = _MAIL.sub(lambda m: f" {names['@']} ", out)
	return out


_ABBREVIATIONS = {
	"max": "maximum", "min": "minimum", "approx": "approximately", "avg": "average", "etc.": "et cetera",
	"e.g.": "for example", "i.e.": "that is", "vs": "versus", "misc": "miscellaneous", "info": "information",
	"msg": "message", "pls": "please", "plz": "please", "thx": "thanks", "btw": "by the way",
	"asap": "as soon as possible", "fyi": "for your information", "imo": "in my opinion", "idk": "I don't know",
	"dept": "department", "govt": "government", "tel": "telephone", "pic": "picture", "pics": "pictures",
	"w/o": "without", "w/": "with", "approx.": "approximately",
	"т.е.": "то есть", "т.д.": "так далее", "т.п.": "тому подобное", "т.к.": "так как", "др.": "другие",
	"пр.": "прочее", "напр.": "например", "см.": "смотри", "тыс.": "тысяч", "млн": "миллионов",
	"млрд": "миллиардов", "руб.": "рублей", "коп.": "копеек", "ул.": "улица", "кв.": "квартира",
	"им.": "имени", "спс": "спасибо", "пж": "пожалуйста", "пжл": "пожалуйста", "мб": "может быть",
	"кст": "кстати", "макс.": "максимум", "мин.": "минимум", "г-н": "господин", "г-жа": "госпожа",
}
#: After a number these are units: "5 min" is not "5 minimum", nor "5 см." "5 смотри".
_UNITS = {"min", "мин.", "см."}


@lru_cache(maxsize=1)
def _abbreviationRules():
	rules = []
	for short, full in sorted(_ABBREVIATIONS.items(), key=lambda item: -len(item[0])):
		# "т.е." matches "т. е." too; a key ending in a letter must not run into the next letter
		body = r"\.\s?".join(map(re.escape, short.split("."))).removesuffix(r"\s?")
		edge = r"(?![^\W_])" if short[-1].isalnum() else ""
		unit = "(?<!\\d)(?<!\\d[\\s\u00a0\u202f])" if short in _UNITS else ""
		rules.append((re.compile(unit + r"(?<![^\W_])" + body + edge, re.IGNORECASE), full))
	return rules


def expandAbbreviations(text: str) -> str:
	for pattern, full in _abbreviationRules():
		text = pattern.sub(lambda m, full=full: full[0].upper() + full[1:] if m.group()[0].isupper() else full, text)
	return text


# ---- emoji and symbols ----

@lru_cache(maxsize=8)
def _names(folder: str, language: str) -> dict[str, str]:
	path = DATA_DIR / folder / f"{language}.tsv"
	if not path.is_file():
		path = DATA_DIR / folder / "en.tsv"
	try:
		lines = path.read_text(encoding="utf-8").splitlines()
	except OSError:
		return {}
	rows = (line.split("\t") for line in lines)
	return {row[0]: row[1] for row in rows if len(row) > 1 and row[0]}


@lru_cache(maxsize=8)
def _emojiTable(language: str):
	names = _names("emoji", language)
	return names, max(map(len, names), default=1)


def _isEmojiPart(code: int) -> bool:
	return code in (0x200D, 0xFE0F, 0x20E3) or 0x1F3FB <= code <= 0x1F3FF or 0xE0020 <= code <= 0xE007F


def _looksLikeEmoji(code: int) -> bool:
	return 0x1F000 <= code <= 0x1FAFF or 0x2600 <= code <= 0x27BF or 0x2B00 <= code <= 0x2BFF


def mayHaveEmoji(text: str) -> bool:
	return not text.isascii() and any(ord(c) > 0xFFFF or 0x2300 <= ord(c) <= 0x23FF or 0x2600 <= ord(c) <= 0x2BFF or c in "\ufe0f\u20e3" for c in text)


def emoji(text: str, language: str, read: bool, repeats=None, name=None) -> str:
	"""Emoji replaced by their names, or taken out. Signs that are not emoji (— → ≠) stay as they are. Several of one emoji in
	a row are a mark of `repeats`. With `name(emoji)` only such rows are looked for, and called what it returns (None: not touched)."""
	if not mayHaveEmoji(text):
		return text
	table, longest = _emojiTable(language)
	out = []
	i = 0
	while i < len(text):
		c = text[i]
		code = ord(c)
		after = text[i + 1:i + 2]
		if not (_looksLikeEmoji(code) or 0x2300 <= code <= 0x23FF or (0x2000 <= code <= 0x33FF and after == "\ufe0f")
				or ((c.isdecimal() or c in "#*") and after and after in "\ufe0f\u20e3")):
			out.append(c)
			i += 1
			continue
		for end in range(min(len(text), i + longest + 8), i, -1):  # longest first; the names' keys have no U+FE0F
			key = text[i:end].replace("\ufe0f", "")
			if key and key in table:
				start, i = i, end
				while i < len(text) and _isEmojiPart(ord(text[i])):
					i += 1
				one, count = text[start:i], 1
				if (read or name) and repeats and not repeats.full:
					while text.startswith(one, i) and not (i + len(one) < len(text) and _isEmojiPart(ord(text[i + len(one)]))):
						i += len(one)
						count += 1
				said = table[key] if name is None else name(one) if count > 1 else None
				if count > 1 and said:
					out.append(repeats.mark(count, said))
				elif name:
					out.append(one * count)
				elif read:
					out.append(f" {said} ")
				break
		else:
			if name or not _isEmojiPart(code) and not _looksLikeEmoji(code):
				out.append(c)
			i += 1
	return "".join(out)


def symbolName(char: str, language: str) -> str | None:
	"""The name of a lone sign that Linda has no name for ("⇒" when moving by character), or None if it is not one."""
	if len(char) != 1 or unicodedata.category(char)[0] not in "SP":
		return None
	for table in (_names("symbols", language), _names("emoji", language)):
		for sign in (char, unicodedata.normalize("NFKC", char)):
			if sign in table:
				return table[sign]
	name = unicodedata.name(char, "")
	return name.lower() or None
