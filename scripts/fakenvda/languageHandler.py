_names = dict(en="English", ru="Russian", kk="Kazakh", ar="Arabic", el="Greek", gu="Gujarati", he="Hebrew", hi="Hindi", zh="Chinese", ja="Japanese", ko="Korean", si="Sinhala", te="Telugu", es="Spanish", es_MX="Spanish (Mexico)")
def getLanguageDescription(code): return _names.get(code)
