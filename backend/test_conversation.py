import threading
import unittest
from collections import deque
from unittest.mock import Mock,patch
from listener import Listener
from chat import reply_instruction
from reminders import Reminders

class ConversationTests(unittest.TestCase):
    def test_explicit_language_wins(self):
        self.assertIn("English",reply_instruction("Explain သတိပေးပါ in English.","my"))
        self.assertIn("Burmese",reply_instruction("Explain backup မြန်မာလို။","en"))
        self.assertIsNone(Reminders.command(None,"Explain သတိပေးပါ in English."))

    def test_followup_and_expiry(self):
        mic=Listener(Mock(),threading.Event())
        mic.thread=Mock()
        mic.thread.is_alive.return_value=True
        mic.wake=Mock()
        mic.wake.feed.return_value=False
        with patch("listener.time.monotonic",return_value=10):
            mic.command({"mode":"follow"})
            self.assertEqual(mic.follow_until,18)
            mic.feed(bytes(1600),True,deque(maxlen=6))
            self.assertTrue(mic.active)
            self.assertFalse(mic.hands_free)
            mic.reset()
            mic.command({"mode":"follow"})
        with patch("listener.time.monotonic",return_value=19):
            mic.feed(bytes(1600),True,deque(maxlen=6))
            self.assertFalse(mic.active)
        mic.close()

    def test_wake_only_during_output(self):
        mic=Listener(Mock(),threading.Event());mic.thread=Mock();mic.wake=Mock()
        mic.command({"mode":"monitor"})
        mic.wake.feed.return_value=False
        mic.feed(bytes(1600),True,deque(maxlen=6))
        self.assertFalse(mic.active)
        mic.wake.feed.return_value=True
        mic.feed(bytes(1600),True,deque(maxlen=6))
        self.assertTrue(mic.active)
        mic.close()
