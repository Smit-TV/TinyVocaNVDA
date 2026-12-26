The Windows (x64) libraries of Tiny Voca Fast:
- rubberband.dll   Rubber Band Library 4.0.0 with its own FFT and resampler, GPL-2.0-or-later. LICENSE-rubberband
- sonic.dll        Sonic, NVDA fork (commit b93885dc), Apache-2.0. LICENSE-sonic
- espeak-arz.dll   eSpeak NG with a voice for Egyptian Arabic, oddadmix's fork, GPL-3.0-or-later. LICENSE-espeak-arz
- tvfjs.dll        QuickJS-ng 0.19.0, MIT, with a small host that gives scripts nothing but the language. LICENSE-quickjs
- sndfile.dll      libsndfile, LGPL-2.1-or-later, as in the Python package soundfile 0.14.0. LICENSE-libsndfile
- ../espeakng_loader/espeak-ng.dll   eSpeak NG 1.52.0, GPL-3.0-or-later. LICENSE-espeak-ng
- ../windows/numpy  NumPy 2.5.5, BSD-3-Clause, as published for Windows
- ../onnxruntime/capi/onnxruntime.dll and .pyd  ONNX Runtime 1.32.0, MIT, as published for Windows
The first four and espeak-ng.dll were built with zig 0.17.1 from the unchanged sources; eSpeak NG's file functions take UTF-8
paths (a header included before its sources).
Source code: https://breakfastquay.com/rubberband/ , https://github.com/nvaccess/sonic , https://github.com/quickjs-ng/quickjs ,
https://github.com/espeak-ng/espeak-ng , https://github.com/libsndfile/libsndfile ,
espeak-ng-arz.tar.gz of https://huggingface.co/oddadmix/tiny-voca-neural-egyptian-code-switching
