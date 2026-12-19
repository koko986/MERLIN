import hashlib
import webbrowser
import base64
import io
import json
import re
import secrets
import subprocess
import threading
import time
import urllib.request
from urllib.parse import quote

import bot_credentials
from reminders import Reminders, away, connect


def api(key, method, values=None, audio=None):
    url = "https://api.telegram.org/bot" + key + "/" + method
    values = values or {}
    if audio is None:
        data = json.dumps(values).encode()
        content = "application/json"
    else:
        boundary = secrets.token_hex(16)
        parts = []
        for name, value in values.items():
            text = json.dumps(value,ensure_ascii=False) if isinstance(value,dict) else str(value)
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{text}\r\n'.encode())
        parts += [f'--{boundary}\r\nContent-Disposition: form-data; name="voice"; filename="reminder.ogg"\r\nContent-Type: audio/ogg\r\n\r\n'.encode(),
                  audio, f'\r\n--{boundary}--\r\n'.encode()]
        data = b"".join(parts)
        content = "multipart/form-data; boundary=" + boundary
    request = urllib.request.Request(url,data,{"Content-Type":content})
    with urllib.request.urlopen(request,timeout=15) as response:
        return json.load(response)["result"]


def convert(audio, args):
    return subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-i","pipe:0",*args,"pipe:1"],
                          input=audio,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW,timeout=45,check=True).stdout


class Bridge:
    def __init__(self,path,voice,ready,dispatch):
        self.path,self.voice,self.ready,self.dispatch=path,voice,ready,dispatch
        self.reminders=Reminders(path)
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.code=""
        self.expiry=0
        self.options=[]
        self.error=""
        try:
            self.key=bot_credentials.load()
        except OSError:
            self.key=""
            self.error="Windows Credential Manager unavailable."
        with connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS telegram_config(id INTEGER PRIMARY KEY, owner INTEGER,
                       handle TEXT, offset INTEGER DEFAULT 0, text_only INTEGER DEFAULT 0)""")
            db.execute("CREATE TABLE IF NOT EXISTS telegram_invite(id INTEGER PRIMARY KEY, digest TEXT, expiry REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS telegram_history(role TEXT,content TEXT)")
            db.execute("INSERT OR IGNORE INTO telegram_config(id) VALUES (1)")
        threading.Thread(target=self.run,daemon=True).start()

    def config(self):
        with connect(self.path) as db:
            return dict(db.execute("SELECT * FROM telegram_config WHERE id=1").fetchone())

    def settings(self,data):
        with self.lock:
            action=data.get("action")
            if action=="connect":
                key=data.get("key","").strip()
                if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{25,100}",key):
                    return {"error":"Enter the complete token from BotFather."}
                try:
                    identity=api(key,"getMe")
                    bot_credentials.save(key)
                except Exception:
                    return {"error":"Could not verify or securely save the token. Check the token and connection."}
                with connect(self.path) as db:
                    db.execute("DELETE FROM telegram_history")
                    db.execute("UPDATE telegram_config SET owner=NULL,offset=0,handle=?",(identity["username"],))
                self.key=key
                self.options=[]
                action="pair"
            if action=="pair" and self.key and not self.config()["owner"]:
                self.code=secrets.token_hex(5)
                self.expiry=time.time()+300
                with connect(self.path) as db:
                    db.execute("DELETE FROM telegram_invite")
            elif action=="open_pair" and self.key and not self.config()["owner"]:
                self.code=secrets.token_hex(8)
                self.expiry=time.time()+300
                handle=self.config()["handle"]
                if not re.fullmatch(r"[A-Za-z0-9_]+",handle or ""):
                    return {"error":"Reconnect the bot to refresh its username."}
                with connect(self.path) as db:
                    db.execute("DELETE FROM telegram_invite")
                webbrowser.open(f"https://t.me/{handle}?start={self.code}")
            elif action=="disconnect":
                bot_credentials.save("")
                self.key=self.code=""
                self.options=[]
                with connect(self.path) as db:
                    db.execute("DELETE FROM telegram_invite")
                    db.execute("DELETE FROM telegram_history")
                    db.execute("UPDATE telegram_config SET owner=NULL,handle=NULL,offset=0")
            elif action=="format":
                with connect(self.path) as db:
                    db.execute("UPDATE telegram_config SET text_only=?",(bool(data.get("textOnly")),))
            row=self.config()
            return dict(connected=bool(self.key),paired=bool(row["owner"]),handle=row["handle"],
                        code=self.code if self.expiry>time.time() else "",textOnly=bool(row["text_only"]),status=self.error)

    def run(self):
        while not self.stop.wait(1):
            key=self.key
            if not key:
                continue
            try:
                updates=api(key,"getUpdates",dict(offset=self.config()["offset"],timeout=1,limit=10,
                                                   allowed_updates=["message","callback_query"]))
                for update in updates:
                    with self.lock:
                        if self.key!=key:
                            break
                        with connect(self.path) as db:
                            claimed=db.execute("UPDATE telegram_config SET offset=? WHERE offset<=?",
                                (update["update_id"]+1,update["update_id"])).rowcount
                        if claimed:
                            self.receive(key,update)
                with self.lock:
                    if key==self.key and self.config()["owner"]:
                        self.deliver(key)
                self.error=""
            except Exception:
                self.error="Telegram unavailable. Check the connection, token, and that only MERLIN polls this bot."
                self.stop.wait(4)

    def receive(self,key,update):
        cb=update.get("callback_query",{})
        message=cb.get("message") or update.get("message",{})
        chat=message.get("chat",{})
        sender=(cb or message).get("from",{}).get("id")
        if chat.get("type")!="private" or sender!=chat.get("id") or not sender:
            return
        text=message.get("text","").strip()
        owner=self.config()["owner"]
        def reply(body):
            api(key,"sendMessage",dict(chat_id=sender,text=body[:4000]))
        if not owner:
            parts=text.split()
            verb=parts[0].lower() if parts else ""
            if verb not in ("/start","/pair","/help"):
                return
            supplied=parts[1] if len(parts)==2 else ""
            digest=hashlib.sha256(supplied.encode()).hexdigest()
            with connect(self.path) as db:
                invite=db.execute("SELECT digest,expiry FROM telegram_invite WHERE id=1").fetchone()
                valid=bool(supplied and verb in ("/start","/pair") and (
                    self.code and time.time()<self.expiry and secrets.compare_digest(self.code.encode(),supplied.encode())
                    or invite and time.time()<invite["expiry"] and secrets.compare_digest(invite["digest"],digest)))
                if valid:
                    valid=bool(db.execute("UPDATE telegram_config SET owner=? WHERE owner IS NULL",(sender,)).rowcount)
                    db.execute("DELETE FROM telegram_invite")
            if valid:
                self.code=""
                reply("Paired with MERLIN. Try Open Chrome, /status, or /reminders.")
            else:
                reply("Open MERLIN Settings → Telegram → Pair in Telegram, then tap Start. You can also send /pair followed by the current code.")
            return
        if sender!=owner:
            return
        if cb:
            match=re.fullmatch(r"(done|snooze):(\d+):(\d+)",cb.get("data",""))
            ok=match and self.reminders.change(int(match[2]),int(match[3]),match[1])
            api(key,"answerCallbackQuery",dict(callback_query_id=cb["id"],text="Updated" if ok else "Already handled"))
            return
        if time.time()-message.get("date",0)>300:
            return
        if text.lower() in ("/help","/start"):
            reply("Try Open Chrome, Chrome ဖွင့်ပေးပါ, or Remind me in 10 minutes to take a break. Send text or a short voice note. /reminders lists pending reminders. /status checks the laptop connection.")
            return
        if text.lower()=="/status":
            reply("MERLIN is online on your laptop. This chat is paired.")
            return
        if "voice" in message:
            info=message["voice"]
            if info.get("duration",0)>60 or not self.ready.is_set():
                reply("Please type the command or send a voice message under one minute.")
                return
            try:
                path=api(key,"getFile",dict(file_id=info["file_id"]))["file_path"]
                with urllib.request.urlopen("https://api.telegram.org/file/bot"+key+"/"+quote(path),timeout=15) as response:
                    audio=response.read(2_000_001)
                if len(audio)>2_000_000:
                    raise ValueError()
                pcm=convert(audio,["-t","60","-ar","16000","-ac","1","-f","s16le"])
                transcript=self.voice.transcribe(pcm)
                if transcript.get("review") or not transcript.get("text"):
                    raise ValueError()
                text=transcript["text"]
            except Exception:
                reply("I couldn't understand the voice message. Please type the command.")
                return
        choice=None
        if text.isascii() and text.isdigit() and len(text)<4 and 0<int(text)<=len(self.options):
            choice=self.options[int(text)-1]
        self.options=[]
        result=self.dispatch(text,choice)
        self.options=result.get("choices",[])
        options="".join(f"\n{i}. {item[0]}" for i,item in enumerate(self.options,1))
        reply(result["text"]+options)

    def deliver(self,key):
        config=self.config()
        for row in self.reminders.pending():
            if row["sent"] or not (row["phone"] or away() or row["shown"] and time.time()-row["shown"]>=60):
                continue
            caption=f"{self.reminders.date(row['due'])} · {row['body']}"[:1000]
            values=dict(chat_id=config["owner"],reply_markup={"inline_keyboard":[[
                dict(text=label,callback_data=f"{action}:{row['id']}:{row['generation']}")
                for label,action in [("Done","done"),("Snooze 10 min","snooze")]]]})
            audio=None
            if not config["text_only"] and self.ready.is_set():
                try:
                    speech=self.voice.synthesize(row["body"])
                    audio=convert(base64.b64decode(speech["audio"]),["-c:a","libopus","-f","ogg"])
                except Exception:
                    pass
            if audio:
                api(key,"sendVoice",dict(values,caption=caption),audio)
            else:
                api(key,"sendMessage",dict(values,text=caption))
            with connect(self.path) as db:
                db.execute("UPDATE reminders SET sent=1 WHERE id=? AND generation=?",(row["id"],row["generation"]))

    def alerts(self):
        rows=self.reminders.pending()
        if not rows:
            return []
        remote=bool(self.key and self.config()["owner"])
        absent=away() if remote else False
        visible=[r for r in rows if not remote or not (r["phone"] or absent or r["sent"])]
        return visible

