import json
import ctypes
import msvcrt
import time
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Header, HTTPException

from actions import act, parse, APPS, VERBS, refresh, running_apps, pick_application, add_portable
from listener import Listener
from chat import chat, MODEL, warm_model
from urllib.error import HTTPError
from voice import Voice
from music import Music, parse_music
import runtime
from telegram_bridge import Bridge
from reminders import connect

folder = Path(sys.argv[1])
folder.mkdir(parents=True, exist_ok=True)
database = folder / "marlin.sqlite"
with sqlite3.connect(database) as db:
    db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS history(role TEXT,content TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS portable(path TEXT PRIMARY KEY)")
    for (path,) in db.execute("SELECT path FROM portable"):
        add_portable(path)
    row = db.execute("SELECT value FROM settings WHERE key='model'").fetchone()
    db.execute("CREATE TABLE IF NOT EXISTS telegram_history(role TEXT,content TEXT)")
    saved_voice = db.execute("SELECT value FROM settings WHERE key='preset'").fetchone()
    startup_model = json.loads(row[0]) if row else MODEL
db.close()
threading.Thread(target=warm_model, args=(startup_model,), daemon=True).start()
api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
token = sys.stdin.readline().strip()
voice = Voice(folder)
voice.selected = json.loads(saved_voice[0]) if saved_voice else "ko-banyar"
streams = {}
stream_lock = threading.Lock()
music = Music(folder)
ready = threading.Event()
listener_state = Listener(voice, ready)


def scan_apps():
    try:
        refresh()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    running_apps()
    return sorted(APPS, key=str.casefold)


def load_extensions():
    runtime.prepare(folder)
    ready.set()


threading.Thread(target=load_extensions, daemon=True).start()
threading.Thread(target=scan_apps, daemon=True).start()


@api.post("/request")
def request(data: dict, authorization: str = Header("")):
    if not secrets.compare_digest(authorization, "Bearer " + token):
        raise HTTPException(403)
    op = data.get("op")
    if op in ("stream_read","stream_cancel"):
        with stream_lock:
            state = streams.get(data.get("turn"))
            if op == "stream_cancel" and state:
                state["cancelled"]=True
            return {"text":state["text"] if state else ""}
    if op == "telegram":
        return bridge.settings(data)
    if op == "alerts":
        return bridge.alerts()
    if op == "reminder_seen":
        with connect(database) as db:
            db.execute("UPDATE reminders SET shown=COALESCE(shown,?) WHERE id=? AND generation=?", (time.time(),data["id"],data["generation"]))
        return True
    if op == "reminder_action":
        with bridge.lock:
            return bridge.reminders.change(data["id"],data["generation"],data["action"])
    if op == "listen":
        return listener_state.command(data)
    if op == "catalog":
        return scan_apps()
    if op == "pick_app":
        selected = pick_application()
        if selected:
            add_portable(selected)
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("INSERT OR IGNORE INTO portable VALUES (?)", (selected,))
        return sorted(APPS, key=str.casefold)
    if op in ("models", "install", "transcribe", "synthesize"):
        if op in ("transcribe", "synthesize") and not ready.wait(60):
            return {"error": "Voice setup is taking longer than expected. Check free space and restart MERLIN."}
        return voice.handle(data)
    if op == "prepare":
        command = parse_music(data["text"])
        return {"announce": bool(command and (command[0] == "play_music" or
                command[1] in ("next", "resume")))}
    with closing(sqlite3.connect(database)) as db, db:
        if "preset" in data:
            if data["preset"] not in ("htet-myat","ko-banyar") or not voice.location(data["preset"]):
                raise HTTPException(400,"Download this voice first.")
            voice.selected=data["preset"]
        for key in ("preset","language", "position", "model", "speed", "volume", "wake"):
            if key in data:
                db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(data[key])))
        settings = {k: json.loads(v) for k, v in db.execute("SELECT * FROM settings")}
        if "text" not in data:
            return dict(settings=settings, apps=list(APPS), model=settings.get("model", MODEL),
                        history=db.execute("SELECT * FROM history ORDER BY rowid").fetchall())
        text = data["text"].strip()
        language = settings.get("language", "auto")
        my = language == "my" or (language == "auto" and bool(re.search(r"[\u1000-\u109f]", text)))
        media = parse_music(text)
        command = parse(text)
        choice = data.get("choice")
        reminder = bridge.reminders.command(text)
        if reminder is not None:
            result = dict(text=reminder)
            db.executemany("INSERT INTO history VALUES (?,?)", [("user", text), ("assistant", reminder)])
            return result
        quit_text = text.casefold().strip(" .!?။၊")
        if re.fullmatch(r"(?:hey[, ]+merlin[, ]+)?(?:please )?(?:(?:quit|exit|close|turn ?off|shut ?down|trunoff) (?:merlin|yourself)|(?:turn yourself off|shut yourself down)|(?:merlin|မာလင်|မာလင်း)\s*(?:ကို)?\s*ပိတ်(?:ပေး)?(?:ပါ)?)(?: please)?", quit_text):
            result = dict(text="သွားတော့မယ်နော်။" if my else "Goodbye!", quit=True)
        elif media and not choice:
            if ready.wait(40):
                result = music.run(media, my)
            else:
                result = {"text": "YouTube tools are still loading. Try again shortly."}
        elif choice or command:
            try:
                if choice:
                    _, action, name, hwnd = choice
                    if name not in APPS or action not in VERBS:
                        raise HTTPException(400)
                    result = act(action, [name], my, hwnd)
                else:
                    result = act(*command, my)
            except Exception:
                result = dict(text="အက်ပ်ကို ထိန်းချုပ်လို့ မရပါ။" if my else "Windows couldn't complete that action.")
        else:
            history = db.execute("SELECT * FROM history ORDER BY rowid DESC LIMIT 8").fetchall()
            messages = [dict(role=r, content=c) for r, c in reversed(history)]
            messages.append(dict(role="user", content=text))
            model = settings.get("model", MODEL)
            turn=data.get("turn")
            state={"text":"","cancelled":False}
            if turn:
                with stream_lock:
                    streams[turn]=state
            def delta(piece):
                with stream_lock:
                    if state["cancelled"]:
                        raise InterruptedError()
                    state["text"]+=piece
            try:
                result = dict(text=chat(messages, model, language, on_token=delta))
            except InterruptedError:
                return dict(text=state["text"],interrupted=True)
            except HTTPError as error:
                if error.code == 404:
                    result = dict(text=f"Ollama could not find {model}. Check the model name in Settings.")
                else:
                    result = dict(text=f"Ollama could not run {model} (HTTP {error.code}).")
            except (OSError, ValueError, KeyError):
                result = dict(text="Ollama could not answer in time. Try your question again.")
            finally:
                with stream_lock:
                    streams.pop(turn,None)
        db.executemany("INSERT INTO history VALUES (?,?)", [("user", text), ("assistant", result["text"])])
        return result


def remote_command(text,choice):
    reminder=bridge.reminders.command(text,phone=True)
    if reminder is not None:
        return dict(text=reminder)
    my=bool(re.search(r"[\u1000-\u109f]",text))
    if choice:
        _, action, name, hwnd=choice
        return act(action,[name],my,hwnd)
    media=parse_music(text)
    if media:
        return music.run(media,my) if ready.is_set() else dict(text="Music tools are loading.")
    command=parse(text)
    if command:
        return act(*command,my)
    with closing(sqlite3.connect(database)) as db, db:
        history=db.execute("SELECT role,content FROM telegram_history ORDER BY rowid DESC LIMIT 8").fetchall()
        settings={k:json.loads(v) for k,v in db.execute("SELECT key,value FROM settings")}
        messages=[dict(role=r,content=c) for r,c in reversed(history)]+[dict(role="user",content=text)]
        try:
            answer=chat(messages,settings.get("model",MODEL),settings.get("language","auto"))
        except (OSError,ValueError,KeyError):
            return dict(text="Local chat is unavailable. Check Ollama on your laptop.")
        db.executemany("INSERT INTO telegram_history VALUES (?,?)",[("user",text),("assistant",answer)])
        return dict(text=answer)


bridge=Bridge(database,voice,ready,remote_command)


class Server(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets)
        print(listener.getsockname()[1], flush=True)


listener = socket.socket()
listener.bind(("127.0.0.1", 0))
server = Server(uvicorn.Config(api, log_config=None, access_log=False, timeout_graceful_shutdown=1))


def watch_parent():
    # A blocking CRT read on the parent pipe can stall native audio DLL loading.
    pipe = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno()))
    available = ctypes.c_ulong()
    while ctypes.windll.kernel32.PeekNamedPipe(pipe, None, 0, None, ctypes.byref(available), None):
        time.sleep(.2)
    server.should_exit = True
    timer = threading.Timer(4, os._exit, args=(0,))
    timer.daemon = True
    timer.start()


threading.Thread(target=watch_parent, daemon=True).start()
try:
    server.run(sockets=[listener])
finally:
    bridge.stop.set()
    listener_state.close()
    music.shutdown()
