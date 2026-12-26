# Tiny Voca Fast — voice manager: Tools menu > "Tiny Voca voice manager..."; and the "Tiny Voca Fast" category of the settings.
# Copyright 2026. Licensed under the Apache License 2.0.
"""Lists the voice packages of catalog.json, downloads and removes them, imports voices from zip files,
plays samples, and gives each voice settings of its own."""

from __future__ import annotations

import builtins
import json
import threading

import addonHandler
import config
import globalPluginHandler
import gui
import languageHandler
import nvwave
import synthDriverHandler
import ui
import wx
from gui import guiHelper
from logHandler import log
from scriptHandler import script

addonHandler.initTranslation()

SYNTH = "tinyVocaFast"


def _own(text):
	"""Linda's own translation of a common word."""
	return builtins.__dict__.get("_", str)(text)


def _languageName(code):
	return languageHandler.getLanguageDescription(code) or code


def _languageNames(locale):
	"""What may be typed for a language in the search: its name in Linda's language and in English, with the region."""
	code = locale.replace("-", "_")
	names = [languageHandler.getLanguageDescription(code), languageHandler.getLanguageDescription(code.split("_")[0]), _regionName(locale)]
	for english in ("englishLanguageNameFromNVDALocale", "englishCountryNameFromNVDALocale"):
		try:
			names.append(getattr(languageHandler, english)(code))
		except Exception:
			pass  # an older Linda, or a region she does not know
	return [name for name in names if name]


def _regionName(locale):
	"""The name of a language of one region: "Spanish (Mexico)"."""
	code = locale.replace("-", "_")
	name = languageHandler.getLanguageDescription(code)
	return name if name and name != _languageName(code.split("_")[0]) else f"{_languageName(code.split('_')[0])} ({locale.split('-')[-1]})"


def _store():
	from synthDrivers._tinyVocaFast import voicestore
	return voicestore


def _part(name):
	"""A module of the synthesizer, loaded when it is needed: the engine takes a while."""
	import importlib
	return importlib.import_module(f"synthDrivers._tinyVocaFast.{name}")


class _Sample:
	"""Plays one recording or trial of a voice at a time, in a thread of its own."""

	def __init__(self):
		self._player = None
		self._wanted = 0

	def stop(self):
		self._wanted += 1
		player, self._player = self._player, None
		if player:
			player.stop()

	def play(self, load, done):
		"""`load(isStopped)` gives (16-bit PCM, samples a second, channels)."""
		self.stop()
		wanted = self._wanted

		def work():
			error = None
			try:
				data, rate, channels = load(lambda: wanted != self._wanted)
				if wanted != self._wanted:
					return
				player = nvwave.WavePlayer(channels, rate, 16, outputDevice=config.conf["audio"]["outputDevice"])
				self._player = player
				for start in range(0, len(data), 1 << 15):
					if wanted != self._wanted:
						return
					player.feed(data[start:start + (1 << 15)])
				player.idle()
			except Exception as problem:
				log.warning("Tiny Voca Fast: could not play a sample", exc_info=True)
				error = problem
			if wanted == self._wanted:
				self._player = None
				wx.CallAfter(done, error)

		threading.Thread(target=work, name="TinyVocaFastSample", daemon=True).start()


def _megabytes(size: int) -> str:
	return f"{size / 1e6:.0f} MB" if size >= 1e6 else f"{size / 1e3:.0f} KB"


def _reloadSynth():
	"""Pick up new or removed voices when Tiny Voca Fast is the synthesizer in use."""
	synth = synthDriverHandler.getSynth()
	if synth and synth.name == SYNTH:
		synthDriverHandler.setSynth(SYNTH)


def _recording(voiceId):
	samples = _part("samples")
	return lambda isStopped: samples.decode(samples.file(voiceId))


def _trial(voiceId, tuning):
	"""A few sentences by the voice with `tuning`, at the rate, pitch and volume that Linda speaks with now."""
	from dataclasses import replace
	engine, reader = _part("engine"), _part("reader")
	synth = synthDriverHandler.getSynth()
	ours = synth if synth and synth.name == SYNTH else None
	manner = ours.manner() if ours else reader.Manner(1.0, _part("speedup").DEFAULT)
	options = _part("options").current()
	options = replace(options, voices=options.voices | {voiceId: tuning})

	def load(isStopped):
		voice = engine.VOICES_BY_ID[voiceId]
		text = json.loads((_part("textprep").DATA_DIR / "sentences.json").read_text(encoding="utf-8")).get(voice.language, voice.name)
		speaker = reader.Reader(ours.engine if ours else engine.Engine())
		return b"".join(speaker.read(text, voice, options, [voice], lambda language: voice, manner, byScript=False,
			isCancelled=isStopped)), engine.SAMPLE_RATE, 1

	return load


class VoiceSettingsDialog(wx.Dialog):
	"""Volume, pitch and rate of one voice, if Vocos makes it smoother, and if it is the default voice of its alphabet."""

	def __init__(self, parent, packageId, voiceId, name):
		super().__init__(parent, title=f"{_('Voice settings')}: {name}")
		self._options, self._voiceId = _part("options"), voiceId
		self._sample, self._playing = _Sample(), False
		store = _store()
		package = store.catalog()[packageId]
		tuning = self._options.current().tuning(voiceId)
		sizer = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, sizer=sizer)
		self._numbers = [helper.addLabeledControl(f"{label} (%):", wx.SpinCtrl, min=least, max=most, initial=value) for label, (least, most), value in (
			(_("&Volume"), self._options.VOLUME, tuning.volume), (_("&Pitch"), self._options.PITCH, tuning.pitch),
			(_("Speech &rate"), self._options.RATE, tuning.rate))]
		self.vocos = None
		if store.takesVocos(packageId):
			label = _("&Smoother sound (Vocos)")
			if not store.isInstalled(store.VOCOS):
				label += ". " + _("One download of {size} for all voices.").format(size=_megabytes(store.downloadSize(store.VOCOS)))
			self.vocos = helper.addItem(wx.CheckBox(self, label=label))
			self.vocos.SetValue(tuning.vocos)
		self._script = _part("textprep").LANGUAGE_SCRIPTS[package["language"]]
		self._isDefault = _isDefault(self._script, voiceId)
		self.default = helper.addItem(wx.CheckBox(self, label=_("&Default voice for this alphabet: {name}").format(
			name=_scriptNames().get(self._script, self._script))))
		self.default.SetValue(self._isDefault)
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.tryButton = buttons.addButton(self, label=_("&Try"))
		self.tryButton.Bind(wx.EVT_BUTTON, self._onTry)
		reset = buttons.addButton(self, label=_("R&eset volume, pitch and speech rate"))
		reset.Bind(wx.EVT_BUTTON, lambda evt: [number.SetValue(100) for number in self._numbers])
		buttons.addButton(self, id=wx.ID_OK, label=_own("OK"))
		buttons.addButton(self, id=wx.ID_CANCEL, label=_own("Cancel"))
		helper.addItem(buttons)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizerAndFit(outer)
		self._numbers[0].SetFocus()

	def tuning(self):
		return self._options.Tuning(*(number.GetValue() for number in self._numbers), bool(self.vocos and self.vocos.GetValue()))

	def _onTry(self, evt):
		if self._playing:
			self.stop()
			return
		self._playing = True
		self.tryButton.SetLabel(_own("Stop"))
		self._sample.play(_trial(self._voiceId, self.tuning()), self._tried)

	def _tried(self, error):
		if self:
			self._playing = False
			self.tryButton.SetLabel(_("&Try"))
		if error:
			ui.message(_("Could not play the sample: {error}").format(error=error))

	def stop(self):
		self._sample.stop()
		self._tried(None)

	def save(self):
		"""Returns True where Vocos is wanted but has yet to be downloaded."""
		options = self._options
		tuning = self.tuning()
		options.save({"voices": options.formatTunings(options.current().voices | {self._voiceId: tuning})})
		if self.default.GetValue() != self._isDefault:
			_setDefault(self._script, self._voiceId, self.default.GetValue())
		return tuning.vocos and not _store().isInstalled(_store().VOCOS)


def _selectedVoice():
	"""(the synthesizer, its voice) while Tiny Voca Fast speaks, else (None, None)."""
	synth = synthDriverHandler.getSynth()
	if not synth or synth.name != SYNTH:
		return None, None
	return synth, _part("engine").VOICES_BY_ID.get(synth.voice)


def _isDefault(script, voiceId):
	"""Did the user choose this voice for the alphabet? Not where it is only taken by itself: that could not be unchecked."""
	return _part("options").current().scriptVoices.get(script) == voiceId


def _setDefault(script, voiceId, on):
	options = _part("options")
	chosen = {s: v for s, v in options.current().scriptVoices.items() if s != script}
	if on:
		chosen[script] = voiceId
	options.save({"scriptVoices": options.formatVoices(chosen)})
	synth, selected = _selectedVoice()
	if on and selected and _part("textprep").LANGUAGE_SCRIPTS.get(selected.language) == script:
		synthDriverHandler.changeVoice(synth, voiceId)
		synth.saveSettings()


class VoiceManagerDialog(wx.Dialog):
	_instance = None

	def __init__(self, parent):
		super().__init__(parent, title=_("Tiny Voca voice manager"))
		VoiceManagerDialog._instance = self
		self._busy = False
		self._cancel = threading.Event()
		self._sample = _Sample()
		self._playing = False
		self._speakerIds = []

		sizer = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, sizer=sizer)
		self._search = _part("voicesearch").VoiceSearch(_store().catalog(), _languageNames)
		self._announcing = None
		self.search = helper.addLabeledControl(_("Search") + ":", wx.TextCtrl)
		self.search.SetHint(_("Voice or language"))
		self.search.Bind(wx.EVT_TEXT, self._onFilter)
		names = {}  # a language, and where it has voices of several regions, each of them
		for language, locales in self._search.locales.items():
			names[language] = _languageName(language)
			if len(locales) > 1:
				names.update({locale: _regionName(locale) for locale in locales})
		self._languages = ["", *sorted(names, key=lambda code: (_languageName(code.split("-")[0]).casefold(), "-" in code, names[code].casefold()))]
		self.language = helper.addLabeledControl(_own("&Language") + ":", wx.Choice,
			choices=[_("All languages")] + [names[code] for code in self._languages[1:]])
		self.language.SetSelection(0)
		self.language.Bind(wx.EVT_CHOICE, self._onFilter)
		genderNames = {"male": _("Male"), "female": _("Female"), "neutral": _("Neutral"), "unknown": _("Unknown")}
		self._genders = ["", *self._search.genders]
		self.gender = helper.addLabeledControl(_("Gender: {gender}").format(gender="").strip(), wx.Choice,
			choices=[_("All")] + [genderNames[gender] for gender in self._genders[1:]])
		self.gender.SetSelection(0)
		self.gender.Bind(wx.EVT_CHOICE, self._onFilter)
		self.onlyInstalled = helper.addItem(wx.CheckBox(self, label=_("Installed")))
		self.onlyInstalled.Bind(wx.EVT_CHECKBOX, self._onFilter)
		self._listPackages()
		self.list = helper.addLabeledControl(_("Languages and voices") + ":", wx.ListBox, choices=[])
		self.list.Bind(wx.EVT_LISTBOX, lambda evt: self._update())
		self.details = helper.addLabeledControl(_("&Details:"), wx.TextCtrl,
			style=wx.TE_MULTILINE | wx.TE_READONLY, size=(560, 120))
		self.speakers = helper.addLabeledControl(_own("&Voice") + ":", wx.Choice, choices=[])
		self.speakers.Bind(wx.EVT_CHOICE, lambda evt: self._labelSample())
		self.status = wx.StaticText(self, label="")
		helper.addItem(self.status)
		self.gauge = wx.Gauge(self, range=1000, size=(560, -1))
		helper.addItem(self.gauge)
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.installButton = buttons.addButton(self, label=_("&Install"))
		self.installButton.Bind(wx.EVT_BUTTON, self._onInstall)
		self.removeButton = buttons.addButton(self, label=_own("&Remove"))
		self.removeButton.Bind(wx.EVT_BUTTON, self._onRemove)
		self.sampleButton = buttons.addButton(self, label=_own("&Voice"))
		self.sampleButton.Bind(wx.EVT_BUTTON, self._onSample)
		self.settingsButton = buttons.addButton(self, label=_("Voice &settings") + "...")
		self.settingsButton.Bind(wx.EVT_BUTTON, self._onSettings)
		self.importButton = buttons.addButton(self, label=_("I&mport a voice") + "...")
		self.importButton.Bind(wx.EVT_BUTTON, self._onImport)
		helper.addItem(buttons)
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.removeAllButton = buttons.addButton(self, label=_("Remove &all voices") + "...")
		self.removeAllButton.Bind(wx.EVT_BUTTON, self._onRemoveAll)
		self.clearButton = buttons.addButton(self, label=_("Clear the cac&he") + "...")
		self.clearButton.Bind(wx.EVT_BUTTON, self._onClearCache)
		self.closeButton = buttons.addButton(self, id=wx.ID_CLOSE, label=_own("&Close"))
		self.closeButton.Bind(wx.EVT_BUTTON, lambda evt: self.Close())
		helper.addItem(buttons)
		self.Bind(wx.EVT_CLOSE, self._onClose)
		self.SetEscapeId(wx.ID_CLOSE)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizerAndFit(outer)
		self._fill(0)
		self.list.SetFocus()

	def _listPackages(self):
		self._fitting = self._search.find(self.search.GetValue(), self._languages[self.language.GetSelection()],
			self._genders[self.gender.GetSelection()], _store().installed() if self.onlyInstalled.GetValue() else None)
		self._ids = list(self._fitting)

	def _readCatalog(self):
		"""Imported voices came or went."""
		self._search = _part("voicesearch").VoiceSearch(_store().catalog(), _languageNames)

	def _filters(self):
		return self.search, self.language, self.gender, self.onlyInstalled

	def _found(self):
		return _("Voices found: {voices}, packages: {packages}").format(voices=sum(map(len, self._fitting.values())), packages=len(self._ids))

	def _onFilter(self, evt):
		self._listPackages()
		self._fill(0)
		self.status.SetLabel(self._found())
		if self._announcing:
			self._announcing.Stop()
		self._announcing = wx.CallLater(700, self._announce)  # once, after the last letter

	def _announce(self):
		if self and not self._busy:
			ui.message(self._found())

	def _showAll(self):
		self.search.ChangeValue("")
		self.language.SetSelection(0)
		self.gender.SetSelection(0)
		self.onlyInstalled.SetValue(False)

	def _label(self, packageId):
		store = _store()
		package = store.catalog()[packageId]
		state = _("Installed") if store.isInstalled(packageId) else f"{_('Not installed')}, {_megabytes(store.downloadSize(packageId))}"
		return f"{package['name']} — {state}"

	def _fill(self, selection):
		self.list.Set([self._label(p) for p in self._ids])
		if self._ids:
			self.list.SetSelection(min(max(selection, 0), len(self._ids) - 1))
		self._update()

	def _selected(self):
		index = self.list.GetSelection()
		return self._ids[index] if index != wx.NOT_FOUND else None

	def _update(self):
		packageId = self._selected()
		store = _store()
		if not packageId:
			self.details.SetValue("")
			self._speakerIds = []
			self.speakers.Set([])
			self._labelSample()
			if not self._busy:
				for button in (self.installButton, self.removeButton, self.settingsButton):
					button.Enable(False)
			return
		package = store.catalog()[packageId]
		voices = package.get("voices", [])
		installed = store.isInstalled(packageId)
		lines = [package["name"], ", ".join(v[1] for v in voices)]
		if package.get("imported"):
			lines.append(_("Imported by you from a zip file"))
			if package["license"]:
				lines.append(_("License: {license}").format(license=package["license"]))
		else:
			lines += [_("License: {license}").format(license=package["license"]),
				_("Source: {address}").format(address=self._source(package))]
		lines.append(_("Installed") if installed else f"{_('Not installed')}, {_megabytes(store.downloadSize(packageId))}")
		self.details.SetValue("\n".join(lines))
		speakerIds = [v[0] for v in voices]
		if speakerIds != self._speakerIds:
			self._speakerIds = speakerIds
			self.speakers.Set([v[1] for v in voices])
			self.speakers.SetSelection(0)
		fits = self._fitting.get(packageId)
		if fits and self.speakers.GetSelection() not in fits:
			self.speakers.SetSelection(fits[0])  # the voice that was looked for
		self._labelSample()
		if not self._busy:
			self.installButton.SetLabel(_("&Install"))
			self.installButton.Enable(not installed)
			self.removeButton.Enable(installed)
			self.settingsButton.Enable(packageId in store.usable())
			self.removeAllButton.Enable(bool(store.installed()))

	@staticmethod
	def _source(package):
		address = package["files"][0]["src"] if package.get("files") else ""
		if address.startswith("https://"):
			return "/".join(address.split("/")[2:5])
		return f"huggingface.co/{package['repo']} ({package['rev'][:10]})"

	def _labelSample(self, playing=False):
		"""The sample button says whose sample it plays; choosing something else stops the one that plays."""
		if not playing:
			self._playing = False
			self._sample.stop()
		name = self.speakers.GetStringSelection() or self.list.GetStringSelection()
		text = _("Stop the sample of {name}") if playing else _("Play a sample of {name}")
		self.sampleButton.SetLabel(text.format(name=name))
		index = self.speakers.GetSelection()
		self.sampleButton.Enable(index != wx.NOT_FOUND and _part("samples").available(self._speakerIds[index]))

	def _onSample(self, evt):
		index = self.speakers.GetSelection()
		if self._playing or index == wx.NOT_FOUND:
			self._labelSample()
			return
		self._playing = True
		self._labelSample(True)
		self._sample.play(_recording(self._speakerIds[index]), self._sampleDone)

	def _sampleDone(self, error):
		if self:
			self._labelSample()
		if error:
			ui.message(_("Could not play the sample: {error}").format(error=error))

	def _onSettings(self, evt):
		index = self.speakers.GetSelection()
		packageId = self._selected()
		if self._busy or index == wx.NOT_FOUND or not packageId:
			return
		self._labelSample()
		with VoiceSettingsDialog(self, packageId, self._speakerIds[index], self.speakers.GetStringSelection()) as dialog:
			saved = dialog.ShowModal() == wx.ID_OK
			dialog.stop()
			download = saved and dialog.save()
		if download:
			store = _store()
			self._begin(store.VOCOS, f"{_own('Downloading')} {store.catalog()[store.VOCOS]['name']}")

	def _onRemoveAll(self, evt):
		if self._busy:
			return
		store = _store()
		lines = [_("Remove all voices?"), _("Installed voices take {size}").format(size=_megabytes(store.installedSize()))]
		lines += [f"{package['name']}: {_('It was imported from a file and cannot be downloaded again.')}"
			for package in store.catalog().values() if package.get("imported")]
		if gui.messageBox("\n".join(lines), _("Tiny Voca voice manager"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING, self) == wx.YES:
			self._removing(store.removeAll, _("All voices are removed"), _("Remove all voices"))

	def _onClearCache(self, evt):
		store = _store()
		question = "\n".join((_("Clear the cache?"), _("Temporary files: {size}").format(size=_megabytes(store.cacheSize())),
			_("Temporary files are deleted. Voices and settings stay.")))
		if gui.messageBox(question, _("Tiny Voca voice manager"), wx.YES_NO | wx.ICON_QUESTION, self) != wx.YES:
			return
		try:
			store.clearCache()
			message = _("The cache is cleared")
		except OSError as error:
			message = str(error)
		self.status.SetLabel(message)
		ui.message(message)

	def _onImport(self, evt):
		if self._busy:
			return
		with wx.FileDialog(self, _("Import a voice"), wildcard="*.zip|*.zip", style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			self._begin(None, _("Importing a voice"), dialog.GetPath())

	def _begin(self, packageId, message, path=None):
		self._busy = True
		self._cancel.clear()
		self.installButton.SetLabel(_own("Cancel"))
		self.installButton.Enable(True)
		for control in (self.removeButton, self.removeAllButton, self.settingsButton, self.importButton, self.clearButton, self.list, *self._filters()):
			control.Enable(False)
		self.status.SetLabel(message + "...")
		ui.message(message)
		threading.Thread(target=self._download, args=(packageId, path), daemon=True, name="TinyVocaFastDownload").start()

	def _onInstall(self, evt):
		if self._busy:
			self._cancel.set()
			self.installButton.Enable(False)
			return
		packageId = self._selected()
		if not packageId:
			return
		package = _store().catalog()[packageId]
		if package["frontend"] in _part("jsfront").FRONTENDS and not _part("jsfront").supported():
			message = _("This voice needs the program Node.js. Install it with your system's packages first.")
			self.status.SetLabel(message)
			ui.message(message)
			return
		self._begin(packageId, f"{_own('Downloading')} {package['name']}")

	def _download(self, packageId, path=None):
		store = _store()
		spoken = [0]

		def progress(done, total):
			fraction = done / total if total else 1.0
			wx.CallAfter(self._progress, fraction)
			step = int(fraction * 4)  # say 25%, 50%, 75%
			if 0 < step < 4 and step > spoken[0]:
				spoken[0] = step
				wx.CallAfter(ui.message, f"{step * 25}%")

		try:
			if path is not None:
				packageId = store.importVoice(path, _part("engine").api.detect)
			store.install(packageId, progress, self._cancel.is_set)
		except store.Cancelled:
			wx.CallAfter(self._finished, packageId, _own("Cancel"))
		except store.ImportFailed as error:
			wx.CallAfter(self._finished, packageId, _("Could not import the voice: {error}").format(
				error=_("the zip file has no model.onnx and model.json") if error.reason == "noModel" else
				_("the app has no text front end for this model's language")))
		except Exception as error:
			log.error("Tiny Voca Fast: download failed", exc_info=True)
			wx.CallAfter(self._finished, packageId, _("Could not install {name}: {error}").format(name=store.catalog().get(packageId, {}).get("name", ""), error=error))
		else:
			wx.CallAfter(self._finished, packageId, _("{name} is installed").format(name=store.catalog()[packageId]["name"]), True)

	def _progress(self, fraction):
		if self:
			self.gauge.SetValue(int(fraction * 1000))

	def _finished(self, packageId, message, changed=False):
		self._busy = False
		ui.message(message)
		if not self:
			return
		self.status.SetLabel(message)
		self.gauge.SetValue(0)
		self.list.Enable(True)
		for control in (self.importButton, self.clearButton, *self._filters()):
			control.Enable(True)
		selection = self.list.GetSelection()
		self._readCatalog()
		self._listPackages()
		if packageId not in self._ids and _store().catalog().get(packageId, {}).get("imported"):
			self._showAll()  # the filters would hide what was just imported
			self._listPackages()
		self._fill(self._ids.index(packageId) if packageId in self._ids else selection)
		self.list.SetFocus()
		if changed:
			_reloadSynth()

	def _onRemove(self, evt):
		packageId = self._selected()
		if not packageId or self._busy:
			return
		package = _store().catalog()[packageId]
		name = package["name"]
		question = _("Uninstall {name}?").format(name=name)
		if package.get("imported"):
			question += "\n" + _("It was imported from a file and cannot be downloaded again.")
		if gui.messageBox(question, _("Tiny Voca voice manager"), wx.YES_NO | wx.ICON_QUESTION, self) != wx.YES:
			return
		self._removing(lambda: _store().remove(packageId), _("{name} is removed").format(name=name), name)

	def _removing(self, remove, message, name):
		try:
			remove()
		except OSError as error:
			message = f"{name}: {error}"
		synth = synthDriverHandler.getSynth()
		if synth and synth.name == SYNTH and not synthDriverHandler.setSynth(SYNTH):
			# No Tiny Voca voice left: keep talking with eSpeak.
			synthDriverHandler.setSynth("espeak")
		self.status.SetLabel(message)
		ui.message(message)
		selection = self.list.GetSelection()
		self._readCatalog()
		self._listPackages()
		self._fill(selection)
		self.list.SetFocus()

	def _onClose(self, evt):
		if self._busy:
			self._cancel.set()
		if self._announcing:
			self._announcing.Stop()
		self._sample.stop()
		VoiceManagerDialog._instance = None
		self.Destroy()


def _scriptNames():
	"""The writing systems that voices of the catalog read, named by their first language; two have a name of their own."""
	names = {"Latin": _("Latin"), "Cyrillic": _("Cyrillic")}
	return names | {script: _languageName(language) for script, language in _store().scriptLanguages().items() if script not in names}


class TinyVocaSettingsPanel(gui.settingsDialogs.SettingsPanel):
	title = "Tiny Voca Fast"

	def makeSettings(self, settingsSizer):
		options = _part("options")
		textprep, equalizer = _part("textprep"), _part("equalizer")
		self._options = options
		section = config.conf[options.SECTION]
		helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)

		self._scriptVoices = options.parseVoices(section["scriptVoices"])
		self._changed = set()  # writing systems: the voice settings may have changed others meanwhile
		store = _store()
		usable = store.usable()
		self._voices = {}  # script -> [(voice id, name)]
		names = _scriptNames()
		for script in names:
			languages = textprep.SCRIPT_LANGUAGES[script]
			self._voices[script] = [(v[0], v[1]) for p, package in store.catalog().items() if p in usable and package["language"] in languages
				for v in package.get("voices", [])]
		self._scripts = [script for script in names if self._voices[script]]
		self.script = helper.addLabeledControl(_("&Writing system:"), wx.Choice, choices=[names[s] for s in self._scripts])
		self.script.Bind(wx.EVT_CHOICE, lambda evt: self._fillVoices())
		self.scriptVoice = helper.addLabeledControl(_own("&Voice") + ":", wx.Choice, choices=[_("Automatic")])
		self.scriptVoice.Bind(wx.EVT_CHOICE, self._onScriptVoice)
		if self._scripts:
			self.script.SetSelection(0)
		self.onlyAssigned = helper.addItem(wx.CheckBox(self, label=_("&Use only voices I assigned") + ". " + _(
			"Other installed voices are never chosen automatically. Text in an alphabet without an assigned voice may be left out.")))
		self.onlyAssigned.SetValue(section["onlyAssigned"])
		self.onlyAssigned.Bind(wx.EVT_CHECKBOX, lambda evt: self._fillVoices())
		self._fillVoices()

		def check(key, label):
			box = helper.addItem(wx.CheckBox(self, label=label))
			box.SetValue(section[key])
			return box

		self._checks = {key: check(key, label) for key, label in (
			("mathReading", _("Improved &math reading")),
			("longNumbers", _("Long &numbers as one number")),
			("countRepeats", _("&Count repeated symbols")),
			("readEmoji", _("&Emoji reading")),
			("splitSentences", _("&Separate sentences to reduce latency")),
		)}
		self.splitSymbols = helper.addLabeledControl(_("Symbols for s&plitting sentences"), wx.TextCtrl)
		self.splitSymbols.SetValue(options.parseSymbols(section["splitSymbols"]))
		self.splitSymbols.Enable(section["splitSentences"])
		self._checks["splitSentences"].Bind(wx.EVT_CHECKBOX, lambda evt: self.splitSymbols.Enable(evt.IsChecked()))
		self.abbreviations = helper.addLabeledControl(_("&Abbreviations"), wx.Choice, choices=[_("As written"), _("Read in full")])
		self.abbreviations.SetSelection(int(section["expandAbbreviations"]))

		dictionaries = json.loads((textprep.DATA_DIR / "dictionaries/index.json").read_text(encoding="utf-8"))["dictionaries"]
		self._dictionaries = []
		for language, key, label in (("en", "dictionaryEnglish", _("Extra dictionary for {language}").format(language=_languageName("en"))),
				("ru", "dictionaryRussian", _("Extra dictionary for {language}").format(language=_languageName("ru")))):
			ids = [""] + [i for i, d in dictionaries.items() if d["language"] == language]
			choice = helper.addLabeledControl(label, wx.Choice,
				choices=[_("Off: only the built-in dictionary")] + [dictionaries[i]["name"] for i in ids[1:]])
			choice.SetSelection(ids.index(section[key]) if section[key] in ids else 0)
			use = helper.addLabeledControl(_("Use it"), wx.Choice,
				choices=[_("For words the built-in dictionary lacks"), _("Before the built-in dictionary")])
			use.SetSelection(int(section[key + "First"]))
			use.Enable(choice.GetSelection() > 0)
			choice.Bind(wx.EVT_CHOICE, lambda evt, use=use: (use.Enable(evt.GetSelection() > 0), evt.Skip()))
			self._dictionaries.append((key, ids, choice, use))

		self._presets = ["", *equalizer.PRESETS]
		presetNames = {"clarity": _("Clarity (speech)"), "warm": _("Warm"), "bass": _("More bass"), "treble": _("More treble"),
			"speaker": _("Small speaker"), "headphones": _("Headphones"), "custom": _("Custom")}
		self.equalizer = helper.addLabeledControl(_("E&qualizer"), wx.Choice,
			choices=[_("Off: the voice as the model makes it")] + [presetNames[p] for p in self._presets[1:]])
		self.equalizer.SetSelection(self._presets.index(section["equalizer"]) if section["equalizer"] in self._presets else 0)
		self.equalizer.Bind(wx.EVT_CHOICE, lambda evt: self._showBands())
		gains = options.parseGains(section["equalizerGains"])
		self._bands = [helper.addLabeledControl(f"{band} Hz, dB:", wx.SpinCtrl, min=-equalizer.MAX_DB,
			max=equalizer.MAX_DB, initial=gain) for band, gain in zip(equalizer.BANDS, gains, strict=True)]
		self._showBands()

	def _showBands(self):
		custom = self._presets[self.equalizer.GetSelection()] == "custom"
		for band in self._bands:
			band.Enable(custom)

	def _fillVoices(self):
		if not self._scripts:
			self.script.Enable(False)
			self.scriptVoice.Enable(False)
			return
		script = self._scripts[self.script.GetSelection()]
		self.scriptVoice.Set([_("Not assigned") if self.onlyAssigned.GetValue() else _("Automatic")] + [name for _id, name in self._voices[script]])
		ids = [""] + [i for i, _name in self._voices[script]]
		chosen = self._scriptVoices.get(script, "")
		self.scriptVoice.SetSelection(ids.index(chosen) if chosen in ids else 0)

	def _onScriptVoice(self, evt):
		script = self._scripts[self.script.GetSelection()]
		self._changed.add(script)
		index = self.scriptVoice.GetSelection()
		if index > 0:
			self._scriptVoices[script] = self._voices[script][index - 1][0]
		else:
			self._scriptVoices.pop(script, None)

	def onSave(self):
		values = {key: box.GetValue() for key, box in self._checks.items()}
		values["onlyAssigned"] = self.onlyAssigned.GetValue()
		chosen = self._options.current().scriptVoices
		for script in self._changed:
			chosen[script] = self._scriptVoices.get(script, "")
		values["scriptVoices"] = self._options.formatVoices(chosen)
		self._changed.clear()
		values["splitSymbols"] = self._options.parseSymbols(self.splitSymbols.GetValue())
		values["expandAbbreviations"] = self.abbreviations.GetSelection() == 1
		for key, ids, choice, use in self._dictionaries:
			values[key] = ids[choice.GetSelection()]
			values[key + "First"] = use.GetSelection() == 1
		values["equalizer"] = self._presets[self.equalizer.GetSelection()]
		values["equalizerGains"] = " ".join(str(band.GetValue()) for band in self._bands)
		self._options.save(values)


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		self._menuItem = None
		try:
			_part("options").register()
			gui.settingsDialogs.NVDASettingsDialog.categoryClasses.append(TinyVocaSettingsPanel)
		except Exception:
			log.error("Tiny Voca Fast: could not add the settings category", exc_info=True)
		try:
			menu = gui.mainFrame.sysTrayIcon.toolsMenu
			self._menuItem = menu.Append(wx.ID_ANY, _("Tiny Voca voice manager").replace("Voca", "&Voca", 1) + "...")
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, lambda evt: self._open(), self._menuItem)
		except Exception:
			log.error("Tiny Voca Fast: could not add the menu item", exc_info=True)
		wx.CallLater(4000, self._offerVoices)

	def _offerVoices(self):
		"""Tiny Voca Fast is the chosen synthesizer but has no voice yet (a fresh install, or the update
		from 1.x, whose voices were inside the add-on): say so and open the voice manager."""
		try:
			import config
			if config.conf["speech"]["synth"] != SYNTH:
				return
			store = _store()
			if any(not store.catalog()[p].get("hidden") for p in store.installed()):
				return
		except Exception:
			log.error("Tiny Voca Fast: voice check failed", exc_info=True)
			return
		ui.message("Tiny Voca Fast: " + _("No voice is installed"))
		self._open()

	def _open(self):
		dialog = VoiceManagerDialog._instance
		if dialog:
			dialog.Raise()
			return
		gui.mainFrame.prePopup()
		VoiceManagerDialog(gui.mainFrame).Show()
		gui.mainFrame.postPopup()

	@script(description=_("Tiny Voca voice manager"), category="Tiny Voca Fast")
	def script_openVoiceManager(self, gesture):
		wx.CallAfter(self._open)

	def terminate(self):
		classes = gui.settingsDialogs.NVDASettingsDialog.categoryClasses
		if TinyVocaSettingsPanel in classes:
			classes.remove(TinyVocaSettingsPanel)
		try:
			if self._menuItem:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(self._menuItem)
		except Exception:
			pass
		super().terminate()
