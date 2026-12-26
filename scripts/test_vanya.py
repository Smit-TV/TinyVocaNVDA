import sys, time, statistics, shutil, wave
from pathlib import Path
B = Path(sys.argv[1]); OUT = Path(sys.argv[2])
for p in (B / "lib", B / "lib2", B / "dl-vanya/src"): sys.path.append(str(p))
import numpy, ctypes; ctypes.CDLL("libstdc++.so.6") if False else None
t = time.perf_counter()
from tiny_vanya.onnx_infer import Speech
print(f"import {1000*(time.perf_counter()-t):.0f} ms")
M = B / "models/ru-vanya"
tmp = Path(sys.argv[3])
for name, f in [("fp32", "f1.onnx"), ("int8", "f1.int8.onnx")]:
    # Speech reads <model>.json next to the model
    d = tmp / name; d.mkdir(exist_ok=True); (d / "f1.onnx").unlink(missing_ok=True); (d / "f1.onnx").symlink_to(M / f); shutil.copy(M / "f1.json", d / "f1.json")
    t = time.perf_counter(); sp = Speech(d / "f1.onnx", threads=4); print(f"{name}: load {1000*(time.perf_counter()-t):.0f} ms")
    for phrase in ["кнопка", "Файл, меню, Создать", "Мы обновили API, и теперь приложение работает в Windows и на iPhone."]:
        sp.speak(phrase, "F1"); ts = []
        for _ in range(10):
            t = time.perf_counter(); a = sp.speak(phrase, "F1", speed=1.0); ts.append(time.perf_counter() - t)
        print(f"   {phrase[:30]!r:34} {statistics.median(ts)*1000:7.1f} ms for {len(a)/24000:.2f}s audio")
    a = sp.speak("Здравствуйте! Это Тини Ваня. Ссылка, Загрузки. Кнопка, Отправить. Мы обновили API, и теперь приложение работает в Windows.", "F1", speed=1.0)
    with wave.open(str(OUT / f"vanya_f1_{name}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes((numpy.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
