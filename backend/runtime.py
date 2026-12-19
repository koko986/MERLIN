"""Stage optional native speech and browser libraries once per build."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile


def prepare(folder):
    archive = Path(__file__).with_name("extensions.zip")
    if not archive.exists():
        return
    with archive.open("rb") as stream:
        version = hashlib.file_digest(stream, "sha256").hexdigest()[:16]
    target = folder / ("extensions-" + version)
    if not target.is_dir():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            stage = Path(temp) / "packages"
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(stage)
            try:
                os.rename(stage, target)
            except OSError:
                if not target.is_dir():
                    raise
    sys.path.append(str(target))
