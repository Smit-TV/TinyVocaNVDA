class _Conf(dict):
    spec = {}
    def __missing__(self, key):  # a section of an add-on, with the defaults of its specification
        import re
        out = {}
        for name, rule in self.spec[key].items():
            value = re.search(r"default='?(.*?)'?\)$", rule).group(1)
            out[name] = value == "True" if rule.startswith("boolean") else value
        self[key] = out
        return out
conf = _Conf({"audio": {"outputDevice": "default"}, "speech": {"synth": "tinyVocaFast", "tinyVocaFast": {"rate": 50, "pitch": 50, "volume": 100}}})
