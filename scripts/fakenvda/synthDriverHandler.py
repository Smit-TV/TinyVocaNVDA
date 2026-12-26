class _Ext:
    def __init__(self, name): self.name, self.handlers = name, []
    def register(self, h): self.handlers.append(h)
    def notify(self, **kw):
        for h in self.handlers: h(**kw)
synthIndexReached = _Ext("index"); synthDoneSpeaking = _Ext("done")
class VoiceInfo:
    def __init__(self, id, displayName, language=None): self.id, self.displayName, self.language = id, displayName, language
class SynthDriver:
    @classmethod
    def VoiceSetting(cls): return "voice"
    @classmethod
    def RateSetting(cls): return "rate"
    @classmethod
    def RateBoostSetting(cls): return "rateBoost"
    @classmethod
    def PitchSetting(cls): return "pitch"
    @classmethod
    def InflectionSetting(cls): return "inflection"
    @classmethod
    def VolumeSetting(cls): return "volume"
    def __init__(self): pass
    def terminate(self): pass
    # NVDA's AutoPropertyObject: x.voice -> _get_voice
    def __getattr__(self, n):
        g = type(self).__dict__.get("_get_" + n)
        if g: return g(self)
        raise AttributeError(n)
    def __setattr__(self, n, v):
        s = type(self).__dict__.get("_set_" + n)
        if s: s(self, v)
        else: object.__setattr__(self, n, v)
