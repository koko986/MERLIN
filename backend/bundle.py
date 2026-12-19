"""Stage the embedded interpreter, pure Python dependencies and native modules."""
from pathlib import Path
from shutil import copy2
from zipfile import ZipFile, ZIP_DEFLATED

source = Path("src-tauri/bin/runtime")
output = source.with_name("app")
output.mkdir(exist_ok=True)
for item in source.iterdir():
    if item.is_file():
        copy2(item, output)

packages = source / "packages"
with ZipFile(output / "libraries.zip", "w", ZIP_DEFLATED) as archive:
    for item in packages.rglob("*"):
        if item.is_dir() and "opentelemetry" in item.parts:
            archive.mkdir(item.relative_to(packages).as_posix())
        if not item.is_file() or "__pycache__" in item.parts:
            continue
        relative = item.relative_to(packages)
        root = relative.parts[0]
        if root in {"bin", "pythonwin", "adodbapi", "isapi", "win32com", "win32comext",
                    "pythoncom.py", "PyWin32.chm", "pywin32.pth", "pywin32.version.txt"}:
            continue
        if root in {"win32", "pywin32_system32"}:
            if item.name in {"win32gui.pyd", "win32api.pyd", "win32process.pyd", "pywintypes312.dll"}:
                copy2(item, output)
        elif root == "pydantic_core":
            (output / relative.parent).mkdir(parents=True, exist_ok=True)
            copy2(item, output / relative)
        else:
            archive.write(item, relative)
(output / "python312._pth").write_text("python312.zip\n.\nlibraries.zip\n")
