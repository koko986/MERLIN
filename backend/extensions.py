"""Package Windows binaries and their package metadata without Python bytecode."""
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

app = Path("src-tauri/bin/app")
for file in ["actions.py","engine.py","music.py","runtime.py","chat.py","voice.py",
             "catalog.py", "recognition.py", "listener.py", "telegram_bridge.py", "bot_credentials.py", "reminders.py"]:
    shutil.copy2(Path("backend")/file, app)
shutil.copytree("backend/nara", app / "nara", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
tools = app / "llama"
tools.mkdir(exist_ok=True)
for item in Path("build/llama").iterdir():
    if item.name.startswith(("ggml-", "LICENSE")) and item.suffix != ".exe" or item.name in {
        "ggml.dll", "llama-mtmd-cli.exe",
        "libomp.dll", "llama-common.dll", "llama.dll", "mtmd.dll"}:
        shutil.copy2(item, tools)

with ZipFile(app / "extensions.zip", "w", ZIP_DEFLATED, compresslevel=2) as bundle:
    for root in [Path("build/merlin-deps"), Path("build/voice-deps"), Path("build/listening")]:
        for file in root.rglob("*"):
            if not file.is_file() or "__pycache__" in file.parts:
                continue
            name = file.relative_to(root).as_posix()
            if name.startswith(("bin/", "numpy/tests/", "numpy/doc/")) or name in bundle.NameToInfo:
                continue
            bundle.write(file, name)
