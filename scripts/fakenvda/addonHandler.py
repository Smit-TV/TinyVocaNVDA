import inspect
def initTranslation():
    inspect.getmodule(inspect.currentframe().f_back)._ = lambda text: text
