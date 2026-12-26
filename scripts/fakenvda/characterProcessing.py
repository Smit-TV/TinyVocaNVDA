"""Linda's names for signs, as the driver asks for them: four of a sign are "  4 name "."""
NAMES = {"\\": "backslash", "^": "caret", "=": "equals"}
def processSpeechSymbols(locale, text, level):
    if len(text) == 4 and text[0] in NAMES and text == text[0] * 4: return f"  4 {NAMES[text[0]]} "
    return text
