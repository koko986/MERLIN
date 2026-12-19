"""Run Raj locally, reusing its model weights across independent utterances."""
from pathlib import Path
import subprocess
import tempfile
import threading
import wave


class Raj:
    def __init__(self):
        self.process = None
        self.lock = threading.RLock()
        self.workspace = None
        root = Path(__file__).resolve().parent
        self.tools = root / "llama" if (root / "llama").is_dir() else root.parent / "build/llama"

    def start(self, folder):
        with self.lock:
            if self.process and self.process.poll() is None:
                return
            self.close()
            self.workspace = tempfile.TemporaryDirectory()
            self.process = subprocess.Popen([
                self.tools / "llama-mtmd-cli.exe", "-m", folder / "Raj-0.6B-Q8_0.gguf",
                "--mmproj", folder / "mmproj-Raj-0.6B-Q8_0.gguf", "--no-warmup",
                "-t", "4", "-c", "2048", "-n", "384", "--temp", "0",
            ], cwd=self.workspace.name, creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def recognize(self, folder, pcm, partial=False):
        with self.lock:
            self.start(folder)
            path = Path(self.workspace.name) / "speech.wav"
            process = self.process
            deadline = threading.Timer(25, process.terminate)
            deadline.daemon = True
            try:
                with wave.open(str(path), "wb") as wav:
                    wav.setparams((1, 2, 16000, 0, "NONE", ""))
                    wav.writeframes(pcm)
                deadline.start()
                # The CLI acknowledges /clear after completing the preceding turn.
                process.stdin.write(b"/audio speech.wav\n<__audio__>\n/clear\n")
                process.stdin.flush()
                lines = []
                for line in process.stdout:
                    if b"Chat history cleared" in line:
                        break
                    lines.append(line)
                else:
                    raise RuntimeError("Raj stopped while processing speech")
                output = b"".join(lines).decode("utf-8")
                return output.partition("<asr_text>")[2].strip()
            finally:
                deadline.cancel()
                path.unlink(missing_ok=True)

    def close(self):
        with self.lock:
            if self.process:
                if self.process.poll() is None:
                    self.process.terminate()
                    self.process.wait(timeout=2)
                self.process.stdin.close()
                self.process.stdout.close()
                self.process = None
            if self.workspace:
                self.workspace.cleanup()
                self.workspace = None
