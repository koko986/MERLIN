"""Discover launchable applications from Windows' AppsFolder and running windows."""
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import unicodedata
import winreg

SCAN = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$items = (New-Object -ComObject Shell.Application).NameSpace('shell:AppsFolder').Items()
$rows = foreach ($item in $items) {
    [pscustomobject]@{
        name = $item.Name
        id = $item.ExtendedProperty('System.AppUserModel.ID')
        path = $item.ExtendedProperty('System.Link.TargetParsingPath')
    }
}
ConvertTo-Json -InputObject @($rows) -Compress
"""
ALIASES = {
    "visualstudiocode": ["vs code", "vscode", "code"],
    "word": ["microsoft word", "ms word"],
    "excel": ["microsoft excel", "ms excel"],
    "powerpoint": ["microsoft powerpoint", "ms powerpoint"],
    "fileexplorer": ["explorer", "files"],
    "settings": ["windows settings", "ဆက်တင်"],
    "paint": ["ms paint"],
    "snippingtool": ["screen snip"],
}
lock = threading.Lock()


def key(text):
    return re.sub(r"[\s._-]+", "", unicodedata.normalize("NFKC", text).casefold())


def scan():
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", SCAN],
                            capture_output=True, timeout=30, check=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(result.stdout.decode("utf-8-sig"))


def registered_apps():
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, base) as root:
                for i in range(winreg.QueryInfoKey(root)[0]):
                    try:
                        item = winreg.EnumKey(root, i)
                        path = Path(os.path.expandvars(winreg.QueryValue(root, item).strip('"')))
                        if (path.is_absolute() and path.suffix.lower() == ".exe" and path.is_file()
                                and not re.search("unins|setup|install|update|helper", path.stem, re.I)):
                            yield path
                    except OSError:
                        continue
        except OSError:
            continue


def discover(apps, seeds):
    with lock:
        rows = scan()
        catalog = dict(seeds)
        for row in rows:
            name = (row["name"] or "").strip()
            app_id = row["id"]
            target = row["path"] or ""
            if not name or not app_id or name in seeds or key(name) in ("merlin","marlin"):
                continue
            if re.search(r"(?i)\b(uninstall|uninstaller|remove|setup|installer)\b", name):
                continue
            if '"' in app_id or "\n" in app_id:
                continue
            exe = Path(target).name.lower()
            aliases = list(ALIASES.get(key(name), []))
            if exe.endswith(".exe") and exe not in ("update.exe", "explorer.exe", "applicationframehost.exe"):
                aliases.append(Path(exe).stem)
            else:
                exe = ""
            label = name
            if label in catalog:
                if catalog[label][0] == "shell:AppsFolder\\" + app_id:
                    continue
                label = f"{name} ({exe or app_id})"
                aliases.append(name)
            catalog[label] = ("shell:AppsFolder\\" + app_id, [exe] if exe else [], aliases)
        catalog.setdefault("File Explorer", ("explorer.exe", ["explorer.exe"], ["explorer","files"]))
        for path in registered_apps():
            if not resolve(catalog, path.stem) and key(path.stem) not in ("marlin", "merlin"):
                catalog[path.stem] = (str(path), [path.name.lower()], [])
        # Publish the completed scan in one update, keeping existing actions usable during refresh.
        apps.update(catalog)
        for old in set(apps) - set(catalog):
            if apps[old][0]:
                apps.pop(old, None)


def resolve(apps, name):
    query = key(name)
    if not query:
        return []
    snapshot = apps.copy()
    exact = [n for n in snapshot if query == key(n)]
    aliases = [n for n, (_, _, names) in snapshot.items() if query in map(key, names)]
    if exact:
        return exact + [n for n in aliases if n.startswith(exact[0] + " (")]
    if aliases:
        return aliases
    return []
