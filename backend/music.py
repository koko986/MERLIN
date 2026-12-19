"""Serialize all Playwright calls on one thread so a session survives chat requests."""
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import quote_plus, urlparse


def parse_music(text):
    query = re.sub(r"^(?:(?:hey )?merlin[ ,]+|please |(?:can|could) you )+", "",
                   text.strip(" ။.!?"), flags=re.I)
    key = query.casefold().replace("ဖွင့်", "ဖွင့်").replace("သီချင်းလေ့","သီချင်းလေး")
    key = re.sub(r"^(?:ဒီမှာလည်း|ဒီမှာ|လည်း)\s*(?=သီချင်း)", "", key)
    key = key.replace("သီချင်းလည်း", "သီချင်းလေး")
    if re.fullmatch(r"(?:open|launch|start) youtube|(?:youtube|ယူကျု|ယူကျုဘ်)\s*(?:ကို)?\s*(?:ဖွင့်|open\s*လုပ်)(?:ပေး)?(?:ပါ)?", key):
        return "open_youtube", ""
    if re.fullmatch(r"(?:pause|stop|resume|continue)(?: the)?(?: music| song| playback| video| youtube)?", key):
        return "control_playback", "pause" if key.startswith(("pause", "stop")) else "resume"
    if re.fullmatch(r"(?:next(?: song| track| video)?|skip(?: this song)?|နောက်တစ်ပုဒ်.*|နောက်သီချင်း.*)", key):
        return "control_playback", "next"
    if re.fullmatch(r"(?:သီချင်း|သီချင်းကို|သီချင်းလေး)?\s*(?:ခဏ)?\s*(ရပ်|နား|ပိတ်|ဆက်ဖွင့်|ပြန်ဖွင့်)(?:ထား)?(?:ပေး)?(?:ပါ)?", key):
        return "control_playback", "resume" if "ဖွင့်" in key else "pause"
    if re.fullmatch(r"play(?: me)?(?: some| a)?(?: music| song| songs)?(?: on youtube)?|သီချင်း(?:လေး)?\s*(?:တစ်ပုဒ်)?\s*ဖွင့်(?:ပေး)?(?:ပါ)?", key):
        return "play_music", "relaxing instrumental music mix"
    if re.fullmatch(r"(?:မြန်မာ|ဗမာ)\s*သီချင်း.*ဖွင့်(?:ပေး)?(?:ပါ)?", key):
        return "play_music", "Myanmar Burmese songs playlist"
    match = re.fullmatch(r"play\s+(.+?)(?:\s+on youtube)?", query, re.I)
    if match:
        return "play_music", match[1].strip()
    match = re.fullmatch(r"(.+?)\s*သီချင်း(?:လေး)?\s*(?:ကို)?\s*ဖွင့်(?:ပေး)?(?:ပါ)?", key)
    if match:
        return "play_music", match[1].strip()
    return None


class Music:
    def __init__(self, folder):
        self.folder = folder / "merlin-edge"
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.context = self.page = self.driver = None

    def shutdown(self):
        def close():
            try:
                if self.context:
                    self.context.close()
            finally:
                if self.driver:
                    self.driver.stop()
        self.worker.submit(close)
        self.worker.shutdown(wait=False)

    def run(self, command, my):
        try:
            return self.worker.submit(self.perform, *command, my).result(timeout=70)
        except Exception:
            return {"text": "Edge နဲ့ အင်တာနက်ချိတ်ဆက်မှုကို စစ်ပြီး ပြန်ကြိုးစားပါ။" if my else
                    "Couldn't reach YouTube. Check Edge and your connection, then try again."}

    def browser(self):
        if self.page and not self.page.is_closed():
            return self.page
        if not self.driver:
            from playwright.sync_api import sync_playwright
            self.driver = sync_playwright().start()
        if not self.context:
            self.context = self.driver.chromium.launch_persistent_context(
                str(self.folder), channel="msedge", headless=False, no_viewport=True,
                timeout=15000)
            self.context.on("close", lambda *_: setattr(self, "context", None))
        self.page = next(iter(self.context.pages), None) or self.context.new_page()
        self.page.set_default_timeout(8000)
        return self.page

    def perform(self, action, value, my):
        def say(en, mm, status=None):
            return {"text": mm if my else en, "playback": status}

        if action == "control_playback" and (not self.page or self.page.is_closed()
                or urlparse(self.page.url).hostname != "www.youtube.com"):
            return say("Ask me to play a song first.", "သီချင်းအရင် ဖွင့်ခိုင်းပေးပါ။")
        page = self.browser()
        page.bring_to_front()
        blocked = say("Check the YouTube window for a consent or sign-in prompt, then retry.",
                      "YouTube မှာ အတည်ပြုဖို့ လိုသလား စစ်ပြီး ပြန်ကြိုးစားပါ။")
        if action in ("open_youtube", "play_music"):
            path = "" if action == "open_youtube" else "results?search_query=" + quote_plus(value)
            page.goto("https://www.youtube.com/" + path, wait_until="domcontentloaded", timeout=18000)
            if urlparse(page.url).hostname != "www.youtube.com" or page.locator("ytd-consent-bump-v2-lightbox").count():
                return blocked
            if action == "open_youtube":
                return say("Opened YouTube.", "YouTube ကို ဖွင့်ပေးလိုက်ပါပြီ။", "YouTube")
            videos = page.locator('ytd-video-renderer a#video-title[href^="/watch"]')
            try:
                videos.first.wait_for()
                candidates = videos.evaluate_all("""links => links.slice(0,8).map(a=>[a.href,a.textContent.trim()])""")
                words = set(re.findall(r"\w+", value.lower()))
                def rank(item):
                    title = item[1].lower()
                    return sum(word in title for word in words) - 2 * ("#shorts" in title)
                url, title = max(candidates, key=rank)
                if urlparse(url).hostname != "www.youtube.com":
                    return blocked
                page.goto(url, wait_until="domcontentloaded", timeout=18000)
            except Exception:
                return say("Couldn't select a video. Check YouTube results and any prompts.",
                           "ဗီဒီယို ရွေးလို့မရပါ။ YouTube မှာ စစ်ကြည့်ပါ။")
        video = page.locator("video.html5-main-video").first
        try:
            video.wait_for(state="attached")
            if action == "control_playback":
                if value == "pause":
                    if video.evaluate("v => { v.pause(); return v.paused }"):
                        return say("Paused.", "ခဏရပ်ထားပါတယ်။", "Paused")
                    return say("Couldn't pause.", "ရပ်လို့မရပါ။")
                if value == "next":
                    previous = page.url
                    old_title = page.title()
                    page.locator(".ytp-next-button:visible").first.click()
                    page.wait_for_function("old => location.href !== old", arg=previous)
                    page.wait_for_function("old => document.title !== old && document.title.includes(' - YouTube')", arg=old_title)
            if video.evaluate("v => v.paused"):
                page.locator(".ytp-play-button").first.click()
            page.wait_for_function("""() => {
                const v=document.querySelector('video.html5-main-video')
                return v && !v.paused && v.readyState>=2 && !document.querySelector('.ad-showing')
            }""", timeout=28000)
            start = video.evaluate("v=>v.currentTime")
            page.wait_for_function("""start=>{
                const v=document.querySelector('video.html5-main-video')
                return v && !v.paused && v.currentTime>start+0.35
            }""", arg=start, timeout=5000)
            title = page.title().removesuffix(" - YouTube")
            if video.evaluate("v=>v.muted || !v.volume"):
                return say("Video is playing muted. Unmute it in YouTube.", "အသံပိတ်ထားပါတယ်။ YouTube မှာ အသံဖွင့်ပါ။", "Muted")
            return say("Playing " + title, title + " ကို ဖွင့်ထားပါတယ်။", title)
        except Exception:
            return say("Playback unconfirmed. Check the YouTube window for ads or prompts, or press Play.",
                       "ဖွင့်ပြီးကြောင်း အတည်မပြုနိုင်ပါ။ YouTube မှာ Play ကို နှိပ်ကြည့်ပါ။")
