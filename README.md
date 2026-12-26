# Tiny Voca Fast for NVDA and Linda

An offline speech synthesizer add-on for the [NVDA](https://www.nvaccess.org/) screen reader on Windows and for the Linda screen
reader on Linux. One add-on file works in both. It speaks with small [tiny-voca](https://github.com/n4ze3m/tiny-voca) neural voices in
45 languages, and is the companion of [Tiny Voca Fast for Android](https://github.com/Smit-TV/TinyVocaAndroid). Text never leaves the
computer: the network is used only to download voices and their samples.

## Features

* A voice manager in the Tools menu: search, listen to samples, install and remove voices, or import your own from a zip file.
* Each writing system is read by its own voice. Choose the voices in the screen reader's voice settings.
* Volume, pitch and speech rate for every voice, a default voice for each alphabet, and "Use only voices I assigned".
* Formulas (with English voices), long numbers, emoji, abbreviations and repeated symbols are read the way you choose.
* Speech up to 6 times faster with Sonic or Rubber Band, an equalizer, and Vocos for a smoother sound.

The [user guide](addon/doc/en/readme.html) describes everything.

## Requirements

* Windows: NVDA 2026.1 or later, Windows 10 or later, x86-64. Tested with NVDA under Wine only, not yet on a real Windows computer.
* Linux: Linda with Python 3.13 or 3.14, x86-64. Korean, Belarusian and some Japanese and Chinese voices need Node.js 20 or gjs.

## What is where

| Folder | Contents |
| --- | --- |
| `addon` | The synthesizer driver, the voice manager and settings, the voice catalog, the user guide |
| `android` | Text front ends, pronunciation data and translations shared with the Android app (copied by `scripts/sync_android.py`) |
| `native` | The Rust library that reads text for some Russian voices |
| `native-windows` | Sources and script for the Windows libraries |
| `scripts` | Building and tests. `scripts/windows` runs NVDA itself under Wine; its files are used from `build/win` |

## Building

`python3 scripts/build_addon.py .` puts the add-on together in `dist`; with `--stage` it only makes `dist/stage`, for the tests.
The third-party libraries are not in this repository, so a fresh clone does not build by itself. The script expects them in `build`:

* `lib`, `lib2`: dizione, tiny_voca_ru, onnxruntime 1.32.0, protobuf, flatbuffers, packaging, phonemizer-fork, espeakng-loader, num2words,
  attrs, cloudpickle, dlinfo, typing_extensions, and `ort-cp314`: ONNX Runtime's compiled part for Python 3.14
* `dl-vanya/src`: tiny_vanya 0.4.14
* `native-speed`, `native-arz`: Rubber Band, FFTW, libsamplerate, Sonic, and eSpeak NG with Egyptian Arabic, for Linux
* `win`: the Windows wheels of onnxruntime, protobuf, numpy and soundfile, unpacked, and the results of `native-windows/build.sh` in `win/out`

## Licenses

The add-on's own code is under the Apache License 2.0. The text front ends and dictionaries have licenses of their own: see
`android/python/tvf/frontends/SOURCES.md`, the `licenses` folder beside it and `android/data/dictionaries/NOTICE.txt`. The finished add-on also contains
GPL libraries (eSpeak NG, phonemizer-fork, Rubber Band, FFTW).

Voices are not part of this repository. Each has its own license, shown in the voice manager; some are not for commercial use, and some
may not be redistributed.
