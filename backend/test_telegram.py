from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from telegram_bridge import Bridge
from reminders import connect


class TelegramTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.sqlite"
        self.call = Mock(return_value={"text":"Opened Chrome."})
        with patch("telegram_bridge.bot_credentials.load",return_value=""), patch("threading.Thread.start"):
            self.bot=Bridge(self.path,Mock(),Mock(),self.call)
        self.api=self.enterContext(patch("telegram_bridge.api",return_value={"username":"test_bot"}))
        self.enterContext(patch("telegram_bridge.bot_credentials.save"))
        self.enterContext(patch("telegram_bridge.away",return_value=False))

    def message(self,text,who=11,age=0,kind="private"):
        self.bot.receive("dummy",{"message":{"from":{"id":who},"chat":{"type":kind,"id":who},
            "date":time.time()-age,"text":text}})

    def test_pair_and_filter(self):
        code=self.bot.settings({"action":"connect","key":"123:"+"a"*35})["code"]
        self.message("/pair "+code,kind="group")
        self.assertFalse(self.bot.config()["owner"])
        self.message("/pair "+code)
        self.message("Open Chrome",who=12)
        self.message("Open Chrome",age=310)
        self.message("Open Chrome")
        self.call.assert_called_once_with("Open Chrome",None)

    def test_schedule_fallback_and_snooze(self):
        self.bot.settings({"action":"format","textOnly":True})
        self.bot.reminders.command("၁၀ မိနစ်ကြာရင် မီးဖိုစစ်ဖို့ သတိပေးပါ",phone=True)
        with connect(self.path) as db:
            row=db.execute("SELECT * FROM reminders").fetchone()
            self.assertAlmostEqual(row["due"]-time.time(),600,delta=2)
            db.execute("UPDATE reminders SET due=0")
        self.bot.deliver("dummy")
        self.assertEqual(self.api.call_args.args[1],"sendMessage")
        self.bot.deliver("dummy")
        self.assertEqual(self.api.call_count,1)
        self.assertTrue(self.bot.reminders.change(row["id"],0,"snooze"))
        self.assertFalse(self.bot.reminders.change(row["id"],0,"done"))
        self.assertFalse(self.bot.reminders.pending())


    def test_one_tap_invite(self):
        import hashlib
        from reminders import connect
        key="temporary-pairing-challenge"
        with connect(self.path) as db:
            db.execute("INSERT INTO telegram_invite VALUES(1,?,?)",(hashlib.sha256(key.encode()).hexdigest(),time.time()-1))
        self.message("/start")
        self.assertIn("Settings",self.api.call_args.args[2]["text"])
        self.message("/start "+key)
        self.assertFalse(self.bot.config()["owner"])
        with connect(self.path) as db:
            db.execute("UPDATE telegram_invite SET expiry=?",(time.time()+60,))
        self.message("/start "+key)
        self.assertEqual(self.bot.config()["owner"],11)
        self.message("/start "+key,who=12)
        self.assertEqual(self.bot.config()["owner"],11)
        self.message("/status")
        self.assertIn("online",self.api.call_args.args[2]["text"])
        self.call.assert_not_called()
