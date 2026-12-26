"""Library (via phonemizer) vs the espeak-ng 1.52.0 program: the words must be identical."""
import subprocess, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
from frontends import espeakcli
TEXTS = {
  "en-us": ["Hello world, this is a test of 3 voices.", "Mr. Smith read the record in 2026.", "I can't believe it's already 10:30!", "Open the File menu and press Ctrl+S."],
  "fr-fr": ["Bonjour, comment allez-vous ?", "Les enfants ont mangé des pommes à midi.", "Il y a vingt-et-un ans, nous étions à Paris.", "C'est l'heure d'aller à l'école."],
  "es": ["Hola, ¿cómo estás?", "Zaragoza está a tres horas de Madrid en tren.", "El niño comió cinco manzanas.", "¡Qué sorpresa! No esperaba verte por aquí."],
  "nl": ["Goedemorgen, hoe gaat het met je?", "De kinderen spelen in de tuin.", "Het weer is vandaag erg mooi.", "Ik woon al twintig jaar in Amsterdam."],
  "tr": ["Merhaba! Siparişiniz iki gün içinde teslim edilecek.", "Yarın sabah saat onda toplantı var.", "Çocuklar bahçede oynuyor.", "Ağaçlar ışığı seviyor."],
  "si": ["ආයුබෝවන්! ඔබට කොහොමද?", "මම හෙට උදේ කොළඹට යනවා."],
  "pt": ["Bom dia, como está?", "O jardim tem muitas flores."],
  "sw": ["Habari za asubuhi! Karibu Kenya.", "Leo ni Jumatatu."],
  "ru": ["Привет, как дела?", "Москва большой город."],
}
bad = 0; total = 0
for voice, texts in TEXTS.items():
    for t in texts:
        cli = subprocess.run(["espeak-ng", "-q", "--ipa", "--sep=_", "-v", voice, "--stdin"], input=t + "\n", text=True, capture_output=True).stdout.split()
        lib = espeakcli.ipa(t, voice).split()
        total += 1
        if cli != lib:
            bad += 1; print("DIFF", voice, t, "\n  cli:", cli, "\n  lib:", lib)
print(f"{total - bad}/{total} identical; {espeakcli.version()}")
