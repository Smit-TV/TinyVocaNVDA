"""Stand-in for the `joblib` package. phonemizer imports it to share work among processes, which a screen reader must
never start and this add-on never asks for; the real one also needs a part of Python that NVDA leaves out."""


def delayed(function):
	return lambda *args, **kwargs: (function, args, kwargs)


class Parallel:
	def __init__(self, n_jobs=1, **_options):
		pass

	def __call__(self, calls):
		return [function(*args, **kwargs) for function, args, kwargs in calls]
