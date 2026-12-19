from functools import lru_cache
import re
import json
import os
import threading
import subprocess
import shutil
import time
from pathlib import Path
import urllib.request

MODEL = "qwen3:4b-instruct"


_lock = threading.Lock()
_local = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ensure_service():
    with _lock:
        for attempt in range(60):
            try:
                with _local.open("http://127.0.0.1:11434/api/version", timeout=1):
                    return
            except OSError:
                if attempt == 0:
                    exe = shutil.which("ollama") or str(Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe")
                    subprocess.Popen([exe, "serve"], env=dict(os.environ, OLLAMA_HOST="127.0.0.1:11434"),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
                time.sleep(.25)
        raise TimeoutError("Ollama did not start")


@lru_cache(maxsize=8)
def require_local_model(model):
    request = urllib.request.Request("http://127.0.0.1:11434/api/show", json.dumps({"model":model}).encode(), {"Content-Type":"application/json"})
    with _local.open(request,timeout=10) as response:
        info=json.load(response)
    if info.get("remote_model") or info.get("remote_host") or model.endswith("-cloud") or model.endswith(":cloud"):
        raise ValueError("Choose an installed local model.")


def warm_model(model):
    try:
        ensure_service()
        require_local_model(model)
        data = dict(model=model, stream=False, keep_alive="30m", options=dict(num_ctx=3072))
        request = urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(data).encode(),
                                         {"Content-Type": "application/json"})
        with _local.open(request, timeout=110) as response:
            response.read()
    except (ValueError, OSError):
        pass  # The first question retries startup.


def reply_instruction(text, language):
    explicit = re.findall(r"(?:in |answer (?:only )?in |reply (?:only )?in )(english|burmese|myanmar)\b|((?:မြန်မာ|အင်္ဂလိပ်)လို)",text,re.I)
    if explicit:
        word = next(filter(None,explicit[-1])).lower()
        language = "en" if word in ("english","အင်္ဂလိပ်လို") else "my"
    return {"en":"Reply in English.", "my":"Reply in conversational Burmese."}.get(
        language,"Reply in the language of the question. Keep English product names in mixed Burmese sentences.")


def chat(messages, model=MODEL, language="auto", on_token=None, deliberate=False):
    instruction = reply_instruction(messages[-1]["content"], language)
    if deliberate:
        instruction += " Carefully check the constraints and arithmetic before answering. Give the result and a short verification."
    ensure_service()
    require_local_model(model)
    data = dict(model=model, stream=True, keep_alive="30m", options=dict(num_ctx=3072, num_predict=768 if deliberate else 384, temperature=.3),
                messages=[dict(role="system", content=f"You are MERLIN, a warm, friendly wizard. {instruction} Answer directly in one or two natural sentences unless detail is needed. Respect corrections and use recent context. Ask a short question when the reference is unclear. You can explain commands but "
                               "cannot execute them in chat. Never claim to have performed an action.")] + messages)
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(data).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=110) as response:
        pieces = []
        for line in response:
            item = json.loads(line)
            if item.get("error"):
                raise ValueError("Local generation failed")
            piece = item.get("message", {}).get("content", "")
            if piece:
                pieces.append(piece)
                if on_token:
                    on_token(piece)
            if item.get("done"):
                return "".join(pieces).strip()
        raise OSError("Local generation interrupted")


if __name__ == "__main__":
    import time
    for question in ["မင်္ဂလာပါ။ မင်းနာမည် ဘယ်လိုခေါ်လဲ။", "What is 12 times 7?", "Save As ဆိုတာ ဘာလဲ။ မြန်မာလို တစ်ကြောင်းနဲ့ ဖြေပါ။"]:
        start = time.monotonic()
        answer = chat([dict(role="user", content=question)])
        print(round(time.monotonic()-start, 2), answer, flush=True)
