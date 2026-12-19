import unittest
from unittest.mock import patch

from actions import act, parse
from music import parse_music
from listener import strip_wake


class Commands(unittest.TestCase):
    def test_spoken_controls(self):
        for phrase, action in [
            ("Hey Merlin, minimize Calculator", "minimize_app"),
            ("restore calculator", "restore_app"),
            ("switch to Calculator", "focus_app"),
            ("Calculator ကို ချဲ့ပေးပါ", "maximize_app"),
            ("Calculator ကို ပိတ်ပေးပါ", "close_app"),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(parse(phrase), (action, ["Calculator"]))

    def test_wake_transcription(self):
        self.assertEqual(strip_wake("Hey, maulin open calculator."), "open calculator.")
        self.assertEqual(strip_wake("ဟေ့မာလင်းသီချင်းလေးဖွင့်ပေးပါ"), "သီချင်းလေးဖွင့်ပေးပါ")

    def test_music(self):
        for text, expected in [
            ("Open YouTube.", ("open_youtube", "")),
            ("YouTube ကို ဖွင့်ပေးပါ", ("open_youtube", "")),
            ("သီချင်းလေး ဖွင့်ပေးပါ", ("play_music", "relaxing instrumental music mix")),
            ("သီချင်းလေ့ဖွင့်ပေးပါ.", ("play_music", "relaxing instrumental music mix")),
            ("ဒီမှာလည်းသီချင်းလည်းဖွင့်ပေးပါ.", ("play_music", "relaxing instrumental music mix")),
            ("MERLIN, play Shape of You", ("play_music", "Shape of You")),
            ("မြန်မာသီချင်း ဖွင့်ပေးပါ", ("play_music", "Myanmar Burmese songs playlist")),
            ("Pause the music", ("control_playback", "pause")),
            ("သီချင်း ဆက်ဖွင့်ပေးပါ", ("control_playback", "resume")),
            ("Next song", ("control_playback", "next")),
            ("Can I play music?", None),
            ("Open Calculator", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse_music(text), expected)

    def test_offline_commands(self):
        for text, expected in [
            ("Notepad ဖွင့်ပေးပါ", ("open_app", ["Notepad"])),
            ("Calculator ကို open လုပ်ပေးပါ။", ("open_app", ["Calculator"])),
            ("Close Notepad", ("close_app", ["Notepad"])),
            ("Calculator ကို ပိတ်ပေးပါ", ("close_app", ["Calculator"])),
            ("open unknown app", ("open_app", [])),
            ("How do I close Notepad?", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse(text), expected)

    @patch("actions.gui.PostMessage")
    @patch("actions.windows", return_value={1: "A", 2: "B"})
    def test_multiple_windows_and_stale_choice(self, windows, post):
        result = act("close_app", ["Notepad"], False)
        self.assertEqual(len(result["choices"]), 2)
        windows.return_value = {2: "B"}
        act("close_app", ["Notepad"], False, 1)
        post.assert_not_called()

    @patch("actions.gui.IsWindowEnabled", return_value=False)
    @patch("actions.gui.IsWindowVisible", return_value=True)
    @patch("actions.time.sleep")
    @patch("actions.gui.IsWindow", return_value=True)
    @patch("actions.gui.PostMessage")
    @patch("actions.windows", return_value={1: "New document"})
    def test_pending_save(self, windows, post, exists, sleep, visible, enabled):
        result = act("close_app", ["Notepad"], False)
        post.assert_called_once_with(1, 0x10, 0, 0)
        self.assertIn("waiting for input", result["text"])
