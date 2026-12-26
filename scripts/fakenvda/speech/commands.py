import config
class SpeechCommand: pass
class IndexCommand(SpeechCommand):
    def __init__(self, index): self.index = index
class CharacterModeCommand(SpeechCommand):
    def __init__(self, state): self.state = state
class LangChangeCommand(SpeechCommand):
    def __init__(self, lang): self.lang = lang
class BreakCommand(SpeechCommand):
    def __init__(self, time=0): self.time = time
class _Prosody(SpeechCommand):
    settingName = None
    def __init__(self, offset=0, multiplier=1): self._o, self._m = offset, multiplier
    @property
    def newValue(self):
        d = config.conf["speech"]["tinyVocaFast"][self.settingName]
        return d + self._o if self._o else int(d * self._m)
class PitchCommand(_Prosody): settingName = "pitch"
class RateCommand(_Prosody): settingName = "rate"
class VolumeCommand(_Prosody): settingName = "volume"
