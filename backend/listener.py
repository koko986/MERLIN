"""Local wake detection, silence endpointing and bounded incremental recognition."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import queue
import re
import threading
import time


class Wake:
    def __init__(self):
        import vosk
        vosk.SetLogLevel(-1)
        path = Path(vosk.__file__).parent.parent / "vosk-model-small-en-us-0.15"
        self.model = vosk.Model(str(path))
        self.decoder = vosk.KaldiRecognizer(self.model, 16000, json.dumps(["hey merlin", "hey marlin", "[unk]"]))

    def feed(self, frame):
        if self.decoder.AcceptWaveform(frame):
            text = json.loads(self.decoder.Result())["text"]
        else:
            text = json.loads(self.decoder.PartialResult())["partial"]
        if re.search(r"\bhey m[ae]rlin\b", text):
            self.decoder.Reset()
            return True
        return False


def strip_wake(text):
    return re.sub(r"^(?:hey[, ]*|ဟေ[း့]?\s*)?(?:m[ae]rl[iy]n|maulin|မာလင်း|မာလင့်|မာလင်|မားလင်|မယ်လင်|မလင်)[,.! ။၊]*",
                  "", text.strip(), flags=re.I).strip()


class Listener:
    def __init__(self, voice, ready):
        self.voice = voice
        self.ready = ready
        self.pool = ThreadPoolExecutor(1)
        self.lock = threading.RLock()
        self.wake = None
        self.enabled = False
        self.active = False
        self.generation = 0
        self.draft = ""
        self.result = None
        self.error = ""
        self.lang = "auto"
        self.thread = None
        self.paused = False
        self.finish = False
        self.closing = False
        self.play_until = 0
        self.follow_until = 0
        self.last_poll = time.monotonic()

    def command(self, data):
        with self.lock:
            self.last_poll = time.monotonic()
            action = data.get("mode")
            self.lang = data.get("language", self.lang)
            if action == "enable":
                self.enabled = True
            elif action == "disable":
                self.enabled = False
                self.reset()
            elif action == "start":
                self.begin(False)
            elif action == "finish":
                self.finish = True
            elif action == "monitor" and not self.active:
                self.play_until = time.monotonic()+180
                self.follow_until = 0
                self.paused = False
            elif action == "follow" and not self.active:
                self.play_until = 0
                self.follow_until = time.monotonic()+8
                self.paused = False
            elif action == "resume":
                self.follow_until = 0 if data.get("playback") else self.follow_until
                self.paused = False
            elif action == "pause" and not self.active:
                self.paused = True
            if self.monitoring() and not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self.capture, daemon=True)
                self.thread.start()
            state = dict(monitoring=self.monitoring(), enabled=self.enabled, listening=self.active, draft=self.draft,
                         finishing=self.finish and self.active)
            if action == "poll":
                if self.result:
                    state["result"], self.result = self.result, None
                    if state["result"].get("endAgeMs") is not None:
                        state["result"]["endAgeMs"]+=round(1000*(time.monotonic()-self.published))
                if self.error:
                    state["error"], self.error = self.error, ""
            return state

    def monitoring(self):
        return self.enabled or self.active or max(self.play_until,self.follow_until)>time.monotonic()

    def reset(self):
        self.play_until = 0
        self.generation += 1
        self.follow_until = 0
        self.active = self.finish = self.paused = False
        self.draft = ""
        self.result = None

    def begin(self, hands_free, prefix=b""):
        self.reset()
        self.active = True
        self.hands_free = hands_free
        self.pcm = bytearray(prefix)
        self.elapsed = self.quiet = self.spoken = 0
        self.speech_end = None
        self.last_decode = -1
        self.pending = None

    def feed(self, frame, loud, recent):
        with self.lock:
            if self.paused:
                recent.clear()
                return
            if not self.active:
                if self.monitoring() and self.wake:
                    recent.append(frame)
                    if self.follow_until > time.monotonic() and loud:
                        self.begin(False, b"".join(recent))
                        recent.clear()
                    elif self.wake.feed(frame):
                        self.begin(True, b"".join(recent)[-9600:])
                        recent.clear()
                return
            if self.finish:
                self.schedule(True)
                return
            self.elapsed += 1
            self.pcm.extend(frame)
            if loud:
                self.speech_end=time.monotonic()
                self.spoken += 1
                self.quiet = 0
            else:
                self.quiet += 1
            # Each microphone frame spans 50 ms. Wait for 800 ms of trailing silence.
            if self.spoken >= 3 and self.quiet >= 16 or self.elapsed >= 600:
                self.finish = True
                self.schedule(True)
            elif self.spoken < 3 and self.elapsed >= 120:
                self.reset()
                self.error = "I didn't hear a command. Try again."
            elif self.spoken >= 3 and self.elapsed >= 10 and self.quiet <= 4:
                self.schedule(False)

    def schedule(self, final):
        if self.pending and not self.pending.done():
            return
        if not final and self.elapsed - self.last_decode < 10:
            return
        # Reuse a completed hypothesis when only trailing silence has been added.
        if final and self.draft and self.last_decode >= self.elapsed - self.quiet:
            self.publish(self.last_result)
            return
        self.last_decode = self.elapsed
        self.pending = self.pool.submit(self.decode, bytes(self.pcm), self.generation, final, self.lang)

    def decode(self, pcm, generation, final, lang):
        try:
            answer = self.voice.transcribe(pcm, lang, partial=not final)
        except Exception:
            answer = {"error":"Speech recognition failed. Check the installed voice packs and retry."}
        with self.lock:
            if generation != self.generation:
                return
            if self.hands_free and "text" in answer:
                answer["text"] = strip_wake(answer["text"])
            if final:
                self.publish(answer)
            elif answer.get("text"):
                self.draft = answer["text"]
                self.last_result = answer
            else:
                self.draft = ""

    def publish(self, answer):
        self.reset()
        if answer.get("text"):
            # A short pause after the wake phrase can split the brand into two words.
            answer["text"] = re.sub(r"^(open|launch|start) you (?:to|too|tube)[.!?]?$",
                                    r"\1 YouTube", answer["text"], flags=re.I)
            answer["endAgeMs"]=round(1000*(time.monotonic()-self.speech_end)) if self.speech_end else None
            self.result = answer
            self.published = time.monotonic()
            self.paused = True
        else:
            self.error = answer.get("error", "Please say the command again.")

    def capture(self):
        try:
            if not self.ready.wait(60):
                raise RuntimeError("Voice setup is still running. Try again shortly.")
            import numpy as np
            import sounddevice as sd
            if self.voice.location("raj"):
                self.pool.submit(self.voice.server.start, self.voice.location("raj"))
            elif not self.voice.location("whisper"):
                raise RuntimeError("Install Raj or Whisper in Settings first.")
            frames = queue.Queue(maxsize=40)

            def record(data, count, timing, status):
                if not frames.full():
                    frames.put_nowait(bytes(data))

            recent = deque(maxlen=6)
            noise = .001
            with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16",
                                   blocksize=800, callback=record):
                while not self.closing and self.monitoring():
                    if time.monotonic() - self.last_poll > 15:
                        raise RuntimeError("Microphone stopped. Reopen MERLIN to reconnect.")
                    if not self.wake and (self.enabled or self.play_until or self.follow_until):
                        self.wake = Wake()
                    frame = frames.get(timeout=3)
                    rms = float(np.sqrt(np.mean(np.square(np.frombuffer(frame, "<i2").astype("float32"))))) / 32768
                    if not self.active:
                        noise = .97 * noise + .03 * min(rms, .009)
                    self.feed(frame, rms > max(.005, 2.2 * noise), recent)
        except Exception as exc:
            with self.lock:
                self.reset()
                self.enabled = False
                self.error = str(exc) if isinstance(exc, RuntimeError) else "Check your microphone and Windows microphone permissions for desktop apps."
        finally:
            with self.lock:
                self.thread = None
                if self.wake:
                    self.wake.decoder.Reset()

    def close(self):
        self.closing = True
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.voice.server.close()
