import ctypes
from ctypes import wintypes
from contextlib import contextmanager
from datetime import datetime
import re
import sqlite3
import time


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def away():
    class Input(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]
    user = ctypes.windll.user32
    user.OpenInputDesktop.restype = ctypes.c_void_p
    desk = user.OpenInputDesktop(0, False, 0x100)
    if not desk:
        return True
    try:
        if not user.SwitchDesktop(ctypes.c_void_p(desk)):
            return True
    finally:
        user.CloseDesktop(ctypes.c_void_p(desk))
    last = Input(ctypes.sizeof(Input), 0)
    return bool(user.GetLastInputInfo(ctypes.byref(last)) and
                (ctypes.windll.kernel32.GetTickCount() - last.tick) % 2**32 >= 300000)


class Reminders:
    def __init__(self, path):
        self.path = path
        with connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY,
                body TEXT, due REAL, phone INTEGER, shown REAL, sent INTEGER DEFAULT 0,
                done INTEGER DEFAULT 0, generation INTEGER DEFAULT 0)""")

    def command(self, text, phone=False):
        normalized = text.translate(str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")).strip()
        if normalized.casefold() in ("list reminders", "/reminders", "သတိပေးချက်များ"):
            with connect(self.path) as db:
                rows = db.execute("SELECT * FROM reminders WHERE done=0 ORDER BY due").fetchall()
            return "\n".join(f"#{r['id']} {self.date(r['due'])} · {r['body']}" for r in rows) or "No pending reminders."
        if not re.search(r"^(?:please\s+)?remind me\b|သတိပေး(?:ပေး)?(?:ပါ)?[။.!]?$", normalized, re.I):
            return None
        phone = phone or bool(re.search(r"\bon telegram\b|telegram\s*(?:မှာ|ကနေ)", normalized, re.I))
        normalized = re.sub(r"\bon telegram\b|telegram\s*(?:မှာ|ကနေ)", "", normalized, flags=re.I).strip()
        match = re.fullmatch(r"remind me\s+(?:in\s+(\d+)\s*(seconds?|minutes?|hours?|days?)\s+(?:to\s+)?(.+)|(?:to\s+)?(.+?)\s+in\s+(\d+)\s*(seconds?|minutes?|hours?|days?))", normalized,re.I)
        burmese = re.fullmatch(r"(\d+)\s*(မိနစ်|နာရီ|ရက်|စက္ကန့်)\s*(?:ကြာရင်|အကြာမှာ|နေရင်|အတွင်း|မှာ)\s*(.+?)(?:ဖို့|ရန်)?\s*သတိပေး(?:ပေး)?(?:ပါ)?[။.!]?", normalized)
        if match:
            a,u,b,c,d,v = match.groups()
            count, unit, body = int(a or d), (u or v).lower().rstrip("s"), b or c
        elif burmese:
            n,unit,body = burmese.groups()
            count=int(n)
        else:
            return "Try “Remind me in 10 minutes to check the oven” or “၁၀ မိနစ်ကြာရင် မီးဖိုစစ်ဖို့ သတိပေးပါ”"
        if not 0 < count <= 36500:
            return "Please choose a shorter, positive interval."
        seconds = {"second":1,"minute":60,"hour":3600,"day":86400,"မိနစ်":60,"နာရီ":3600,"ရက်":86400,"စက္ကန့်":1}
        due = time.time() + count * seconds[unit]
        with connect(self.path) as db:
            db.execute("INSERT INTO reminders(body,due,phone) VALUES (?,?,?)",(body,due,phone))
        return f"{self.date(due)} · {body}"

    @staticmethod
    def date(ts):
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

    def pending(self):
        with connect(self.path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM reminders WHERE done=0 AND due<=? ORDER BY due",(time.time(),))]

    def change(self, rid, generation, action):
        if action not in ("done","snooze"):
            return False
        with connect(self.path) as db:
            return bool(db.execute("""UPDATE reminders SET done=?, due=CASE WHEN ? THEN ? ELSE due END,
                sent=0,shown=NULL,generation=generation+1 WHERE id=? AND generation=? AND done=0""",
                (action=="done",action=="snooze",time.time()+600,rid,generation)).rowcount)

