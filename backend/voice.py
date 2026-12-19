import base64
import hashlib
import io
from recognition import Raj
import re
import os
from pathlib import Path
import sys
import threading
import urllib.request
import wave

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "nara"))
NARA = "YeeNyunn/nara-mini-v1/resolve/3bb67349a64aa700c48964687f02c69635d4eeb9/onnx/ko-banyar"
PACKS = {
    "raj": ("aungzaythant/Raj-0.6B/resolve/92b89bafb8b48fe47857665ca834390b7303c7d8/gguf",
            847384032, ["Raj-0.6B-Q8_0.gguf", "mmproj-Raj-0.6B-Q8_0.gguf"]),
    "htet-myat": (NARA.replace("ko-banyar","htet-myat"), 190000928, ["voice.json", "encoder.onnx", "decoder.onnx"]),
    "ko-banyar": (NARA, 190000928, ["voice.json", "encoder.onnx", "decoder.onnx"]),
    "whisper": ("Systran/faster-whisper-small/resolve/main", 486211000,
                ["config.json", "tokenizer.json", "vocabulary.txt", "model.bin"]),
}


class Voice:
    def __init__(self, folder):
        self.root = folder / "models"
        self.lock = threading.Lock()
        self.speech_lock = threading.Lock()
        self.selected = "ko-banyar"
        self.setup = threading.Lock()
        self.progress = {}
        self.recognizer = None
        self.server = Raj()

    def location(self, name):
        paths = [self.root / name]
        if name == "whisper":
            cache = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface"))
            paths.extend((cache / "hub/models--Systran--faster-whisper-small/snapshots").glob("*"))
        for path in paths:
            if all((path / file).is_file() for file in PACKS[name][2]):
                return path
        return None

    def status(self):
        return {name: {"size": spec[1], "ready": bool(self.location(name)),
                       **self.progress.get(name, {})} for name, spec in PACKS.items()}

    def install(self, name):
        if name not in PACKS or self.location(name):
            return self.status()
        with self.setup:
            if not self.progress.get(name, {}).get("downloading"):
                self.progress[name] = dict(downloading=True, received=0)
                threading.Thread(target=self.download, args=(name,), daemon=True).start()
        return self.status()

    def download(self, name):
        try:
            repo, _, files = PACKS[name]
            folder = self.root / name
            folder.mkdir(parents=True, exist_ok=True)
            checks = {line.split()[-1].split("/")[-1]: line.split()[0] for line in
                      (ROOT / "nara/SHA256SUMS").read_text().splitlines() if f"onnx/{name}/" in line}
            received = 0
            checks.update({"Raj-0.6B-Q8_0.gguf": "eb8b09623dcd0e6d135c7f119e8504b66edbeeacd5f961c014ac76974fc3b70a",
                           "mmproj-Raj-0.6B-Q8_0.gguf": "a940a9645e849d1456c0c6e6297e902907794d8422014759f3d28593904fcab9"})
            for file in files:
                temp = folder / (file + ".part")
                digest = hashlib.sha256()
                url = f"https://huggingface.co/{repo}/{file}"
                with urllib.request.urlopen(url, timeout=90) as response, temp.open("wb") as output:
                    while chunk := response.read(262144):
                        output.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        self.progress[name] = dict(downloading=True, received=received)
                if name != "whisper" and digest.hexdigest() != checks[file]:
                    raise ValueError("Invalid model checksum")
                if file == "model.bin" and temp.stat().st_size != 483546902:
                    raise ValueError("Incomplete model")
                temp.replace(folder / file)
            self.progress[name] = {}
        except Exception:
            self.progress[name] = dict(error="Download failed. Check your connection and disk space, then retry.")

    def raj(self, path, pcm, partial=False):
        text = self.server.recognize(path, pcm, partial)
        if not text:
            return {"error": "No clear speech detected. Please try again."}
        text = re.sub(r"(?<=[\u1000-\u109f])\s+(?=[\u1000-\u109f])", "", text)
        return dict(text=text, language="my" if re.search("[\u1000-\u109f]",text) else "en")

    def transcribe(self, pcm, language="auto", partial=False):
        with self.lock:
            import numpy as np
            audio = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
            if len(audio) < 3200 or np.max(np.abs(audio)) < .008:
                return {"error": "I didn't hear speech. Check your microphone and try again."}
            raj = self.location("raj")
            path = self.location("whisper")
            if raj and (language != "en" or not path):
                return self.raj(raj, pcm, partial)
            if not path:
                return {"error": "Install Raj or Whisper in Settings to use the microphone."}
            from faster_whisper import WhisperModel
            if self.recognizer is None:
                self.recognizer = WhisperModel(str(path), device="cpu", compute_type="int8", cpu_threads=4)
            segments, info = self.recognizer.transcribe(
                audio, language=language if language in ("en", "my") else None,
                beam_size=1, vad_filter=not partial, condition_on_previous_text=False)
            text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < .8).strip()
            if not text:
                return {"error": "No clear speech detected. Please try again."}
            return {"text": text, "language": info.language, "review": info.language not in ("my","en") or info.language_probability < .65}

    def synthesize(self, text, preset=None):
        preset = preset or self.selected
        if preset not in ("htet-myat","ko-banyar"):
            return {"error":"Unknown voice."}
        path = self.location(preset)
        if not path:
            return {"error": f"Download {preset} in Settings to preview or speak."}
        with self.speech_lock:
            from synthesize import synthesize
            samples = synthesize(path, text)
            stream = io.BytesIO()
            with wave.open(stream, "wb") as output:
                output.setparams((1, 2, 24000, 0, "NONE", ""))
                output.writeframes((samples * 32767).astype("<i2").tobytes())
            return {"audio": base64.b64encode(stream.getvalue()).decode("ascii")}

    def handle(self, data):
        try:
            if data["op"] == "models":
                return self.status()
            if data["op"] == "install":
                return self.install(data["pack"])
            if data["op"] == "transcribe":
                return self.transcribe(base64.b64decode(data["pcm"], validate=True), data.get("language"))
            if data["op"] == "synthesize":
                return self.synthesize(data["text"], data.get("preset"))
        except Exception as exc:
            return {"error": f"Voice unavailable ({type(exc).__name__}). Check voice packs in Settings."}
        return {"error": "Unsupported voice request."}
