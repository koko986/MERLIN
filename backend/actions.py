import ctypes
import catalog
import os
import re
import subprocess
import time
import winreg
from pathlib import Path

if os.path.isdir(Path(__file__).parent / "packages/pywin32_system32"):
    dll_dir = os.add_dll_directory(str(Path(__file__).parent / "packages/pywin32_system32"))

import win32gui as gui
import win32process
import win32api

APPS = {
    "Notepad": ("notepad.exe", ["notepad.exe"], ["note pad", "နုတ်ပက်", "မှတ်စု"]),
    "Calculator": ("calc.exe", ["calculatorapp.exe", "calculator.exe"], ["calc", "ဂဏန်းတွက်စက်"]),
}
for name, exe, alias in [
    ("Google Chrome", "chrome.exe", "chrome"),
    ("Microsoft Edge", "msedge.exe", "edge"),
    ("Firefox", "firefox.exe", "mozilla"),
    ("Brave", "brave.exe", "brave browser"),
]:
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            path = winreg.QueryValue(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe).strip('"')
            if Path(path).is_file():
                APPS[name] = (path, [exe], [alias, "browser", "ဘရောက်ဇာ"])
                break
        except OSError:
            pass


SEEDS = APPS.copy()


def add_portable(path):
    executable_path = Path(path)
    if executable_path.suffix.lower() != ".exe" or not executable_path.is_absolute() or not executable_path.is_file():
        return
    entry = (str(executable_path), [executable_path.name.lower()], [])
    name = executable_path.stem + " (portable)"
    SEEDS[name] = APPS[name] = (*entry[:2], [executable_path.stem])


def pick_application():
    try:
        selected = gui.GetOpenFileNameW(Title="Add an application to MERLIN",
                                        Filter="Windows application\0*.exe\0\0", Flags=0x1808)
        return selected[0]
    except gui.error:
        return None


VERBS = {
    "open_app": ("open", "launch", "start", "ဖွင့်", "ဖွင့်"),
    "close_app": ("close", "quit", "exit", "ပိတ်"),
    "focus_app": ("focus", "switch to", "show", "ရှေ့ယူ", "ပြ"),
    "minimize_app": ("minimize", "minimise", "ချုံ့", "ဖျောက်"),
    "maximize_app": ("maximize", "maximise", "အပြည့်ချဲ့", "ချဲ့"),
    "restore_app": ("restore", "ပြန်တင်"),
}


def refresh():
    catalog.discover(APPS, SEEDS)


def running_apps():
    def add(hwnd, _):
        try:
            if not gui.IsWindowVisible(hwnd) or gui.GetWindow(hwnd, 4) or not gui.GetWindowText(hwnd):
                return
            exe = executable(hwnd)
            if not exe or exe in ("merlin.exe", "applicationframehost.exe", "explorer.exe", "shellexperiencehost.exe"):
                return
            name = Path(exe).stem
            if not catalog.resolve(APPS, name):
                APPS.setdefault(name, ("", [exe], []))
        except (OSError, gui.error):
            pass
    gui.EnumWindows(add, None)


def parse(text):
    text = text.lower().strip(" .?။!").strip()
    text = re.sub(r"^(?:(?:hey )?m[ae]rlin[, ]+|(?:can|could|would) you |please )+", "", text)
    for action, verbs in VERBS.items():
        pattern = "|".join(map(re.escape, verbs))
        match = re.fullmatch(rf"(?:{pattern})\s+(?:the )?(.+?)(?: please)?", text)
        if not match:
            match = re.fullmatch(rf"(.+?)(?:\s*ကို)?\s*(?:{pattern})\s*(?:လုပ်)?(?:ပေး)?(?:ပါ)?(?:ဦး|ဦး)?", text)
        if match:
            name = match[1].strip()
            found = catalog.resolve(APPS, name)
            if not found:
                running_apps()
                found = catalog.resolve(APPS, name)
            return action, found
    return None


def executable(hwnd, app_id=""):
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    handle = win32api.OpenProcess(0x1000, False, pid)
    buf = ctypes.create_unicode_buffer(32768)
    if "!" in app_id:
        count = ctypes.c_ulong(len(buf))
        if ctypes.windll.kernel32.GetApplicationUserModelId(int(handle), ctypes.byref(count), buf) == 0:
            if buf.value.casefold() == app_id.casefold():
                return "@package"
    size = ctypes.c_ulong(len(buf))
    if ctypes.windll.kernel32.QueryFullProcessImageNameW(int(handle), 0, buf, ctypes.byref(size)):
        return Path(buf.value).name.lower()


def windows(name):
    found = {}
    path, executables, _ = APPS[name]
    app_id = path.removeprefix("shell:AppsFolder\\")

    def visit(hwnd, _):
        if not gui.IsWindowVisible(hwnd) or gui.GetWindow(hwnd, 4) or not gui.GetWindowText(hwnd):
            return
        try:
            if name == "File Explorer" and gui.GetClassName(hwnd) not in ("CabinetWClass", "ExploreWClass"):
                return
            exe = executable(hwnd, app_id)
            if exe == "applicationframehost.exe":
                child = gui.FindWindowEx(hwnd, 0, "Windows.UI.Core.CoreWindow", None)
                if child:
                    exe = executable(child, app_id)
            if exe == "@package" or exe in executables:
                found[hwnd] = gui.GetWindowText(hwnd)
        except OSError:
            pass
        except gui.error:
            pass

    gui.EnumWindows(visit, None)
    return found


def act(action, names, my, target=None):
    def say(en, mm):
        return {"text": mm if my else en}

    if not names:
        return say("I couldn't find that app in my catalog.", "အဲဒီအက်ပ်ကို စာရင်းထဲမှာ ရှာမတွေ့ပါ။")
    if len(names) > 1:
        return dict(say("Which app?", "ဘယ်အက်ပ်ကို ရွေးမလဲ။"),
                    choices=[(n, action, n, None) for n in names])
    name = names[0]
    current = windows(name)
    if action in ("open_app", "focus_app"):
        if target is not None and target not in current:
            return say("That window is gone.", "ဝင်းဒိုး မရှိတော့ပါ။")
        if current and (len(current) == 1 or target is not None or action == "open_app"):
            hwnd = target or next(iter(current))
            if gui.IsIconic(hwnd):
                gui.ShowWindow(hwnd, 9)
            try:
                gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            if gui.GetForegroundWindow() == hwnd:
                return say(f"Focused {name}.", f"{name} ကို ရှေ့ကို ယူလာပါပြီ။")
            return say(f"{name} is already open.", f"{name} ဖွင့်ထားပြီးပါပြီ။")
        if action == "open_app":
            path = APPS[name][0]
            if not path:
                return say(f"{name} is no longer running.", f"{name} ပိတ်ထားပါတယ်။")
            if path.startswith("shell:AppsFolder"):
                os.startfile(path)
            else:
                if not os.path.isabs(path):
                    path = os.path.join(os.environ["SystemRoot"], "System32", path)
                subprocess.Popen([path], cwd=os.environ["SystemRoot"], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                time.sleep(.25)
                if windows(name):
                    return say(f"Opened {name}.", f"{name} ကို ဖွင့်ပေးလိုက်ပါပြီ။")
            return say(f"Couldn't verify that {name} opened.", f"{name} ဖွင့်ပြီးကြောင်း အတည်မပြုနိုင်ပါ။")
    if not current or (target is not None and target not in current):
        return say(f"No matching {name} window.", f"{name} ဝင်းဒိုးကို ရှာမတွေ့ပါ။")
    if len(current) > 1 and target is None:
        return dict(say("Which window?", "ဘယ်ဝင်းဒိုးကို ရွေးမလဲ။"),
                    choices=[(f"{i}. {title}", action, name, h)
                             for i, (h, title) in enumerate(current.items(), 1)])
    hwnd = target or next(iter(current))
    if action != "close_app":
        mode, label, burmese = {
            "minimize_app": (6, "Minimized", "ချုံ့ပေးထားပါတယ်"),
            "maximize_app": (3, "Maximized", "ချဲ့ပေးထားပါတယ်"),
            "restore_app": (9, "Restored", "ပြန်တင်ပေးထားပါတယ်"),
        }[action]
        ctypes.windll.user32.ShowWindowAsync(hwnd, mode)
        for _ in range(35):
            time.sleep(.06)
            if gui.GetWindowPlacement(hwnd)[1] == (2 if mode == 6 else 1 if mode == 9 else 3):
                return say(f"{label} {name}.", f"{name} ကို {burmese}။")
        return say(f"Couldn't verify the change to {name}.", "ဝင်းဒိုး အပြောင်းအလဲကို အတည်မပြုနိုင်ပါ။")
    gui.PostMessage(hwnd, 0x10, 0, 0)
    for _ in range(60):
        time.sleep(.1)
        if not gui.IsWindow(hwnd) or not gui.IsWindowVisible(hwnd):
            return say(f"Closed the {name} window.", f"{name} ဝင်းဒိုးကို ပိတ်လိုက်ပါပြီ။")
        if not gui.IsWindowEnabled(hwnd):
            return say(f"{name} is waiting for input. Check the dialog.",
                       f"{name} က အတည်ပြုချက် စောင့်နေပါတယ်။ ပေါ်လာတဲ့ စာကို စစ်ကြည့်ပါ။")
    return say(f"{name} is still open. Please check its window.",
               f"{name} ပွင့်နေသေးပါတယ်။ ဝင်းဒိုးကို စစ်ကြည့်ပါ။")
