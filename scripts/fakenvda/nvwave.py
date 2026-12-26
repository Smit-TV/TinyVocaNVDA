"""Fake player: plays in real time on a background clock, records everything to a WAV."""
import threading, time, wave, collections
LOG = []
class WavePlayer:
    instances = []
    def __init__(self, channels, samplesPerSec, bitsPerSample, outputDevice=None, **kw):
        self.rate = samplesPerSec; self.buf = collections.deque(); self.cv = threading.Condition()
        self.paused = False; self.closed = False; self.recorded = bytearray(); self.firstFeedAt = None
        WavePlayer.instances.append(self)
        threading.Thread(target=self._clock, daemon=True).start()
    def feed(self, data, size=None, onDone=None):
        with self.cv:
            if self.firstFeedAt is None: self.firstFeedAt = time.perf_counter()
            self.buf.append((bytes(data), onDone)); self.recorded += data; self.cv.notify_all()
    def _clock(self):
        while not self.closed:
            with self.cv:
                while (not self.buf or self.paused) and not self.closed: self.cv.wait()
                if self.closed: return
                data, onDone = self.buf[0]
            time.sleep(len(data) / 2 / self.rate)
            with self.cv:
                if self.buf and self.buf[0][0] is data:
                    self.buf.popleft()
                    if onDone: onDone()
                self.cv.notify_all()
    def sync(self):
        with self.cv:
            while self.buf and not self.closed: self.cv.wait(0.05)
    def idle(self): self.sync()
    def stop(self):
        with self.cv: self.buf.clear(); self.cv.notify_all()
        LOG.append(("stop", time.perf_counter()))
    def pause(self, switch):
        with self.cv: self.paused = switch; self.cv.notify_all()
    def close(self):
        self.stop(); self.closed = True
        with self.cv: self.cv.notify_all()
