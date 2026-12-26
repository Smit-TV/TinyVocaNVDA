def processText(locale, text, symbolLevel, normalize=False):
    """Linda puts words for signs before the text reaches the synthesizer."""
    return text.replace("^", " caret ").replace("=", " equals ")
