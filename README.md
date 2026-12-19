# MERLIN 0.3 · Windows 11 x64

Run MERLIN_0.3.0_x64-setup.exe and launch MERLIN from Start. The wizard starts near the bottom right or at the last saved position. Drag him to move, click for chat, press Escape or minus to collapse. The tray menu can show, hide or quit the app.

For upgrades, quit the old fish app and uninstall version 0.1 with the delete-data option **unchecked**. The app keeps its original Windows data identifier and SQLite filename to preserve history, language, model choice and mascot position.

## Hands-free mode

Open chat and turn on **Hey MERLIN** once. This enables the local Windows microphone while MERLIN is running, including when collapsed. The small turquoise dot shows the setting is on. Turn it off to release the microphone, or quit from the tray. The setting survives restart. The wake detector uses the bundled Vosk small English model. Allow the first launch time to unpack the runtime.

Say **Hey MERLIN**, then your request in Burmese, English or both. MERLIN opens the panel and shows a draft as it recognizes speech. Drafts can change. About 800 ms of quiet ends the turn. Only the final transcript is submitted. The mic button also uses automatic endpoint detection and can end the turn early. If there is a typed draft or an uncertain transcript, review the text before sending. The command times out after 30 seconds. Wake detection uses a short in-memory buffer. Each active speech segment is processed in a temporary file which MERLIN removes after recognition. A missing microphone or missing model is reported in chat.

The local Raj process keeps the model loaded and clears its context between audio segments. In a synthetic hands-free test on the target laptop, the first English draft appeared 2.03 seconds from the start of “Hey MERLIN, open Calculator” and the final request arrived at 2.78 seconds. The first Burmese draft appeared at 2.39 seconds and the final request arrived at 4.22 seconds. These measurements include the wake phrase and speaking time. Short commands may finish before a partial is visible. Voice activation and speech recognition depend on noise, pronunciation and microphone level.

## Windows applications

MERLIN detects registered apps and running programs. Use Settings → Add .exe for portable programs. Try “Open Paint”, “Switch to Word”, “Minimize Paint”, “Maximize Paint”, “Restore Paint”, “Close Paint” or “Calculator ကို ချဲ့ပေးပါ”. Use the Windows app name. When several windows match a close request, choose one in chat. Some system windows, elevated programs, launchers and tray-only apps may reject a command or provide no matching window. Controls apply to the application window. In-app features require dedicated integrations such as the YouTube controls.

## Speak and listen

In Settings, check the installed packs and click Download next to any missing pack. Allow about 500 MB for first-run library extraction in addition to the installer and model sizes. First use may take a minute. Downloads need access to huggingface.co.

| Pack | Size | Use |
|---|---:|---|
| Raj 0.6B Q8 | 847 MB | Recommended for Auto and Burmese, including mixed commands |
| Whisper Small | 486 MB | English mode or fallback. An existing Hugging Face cache is recognized |
| Nara Mini v1 Ko Banyar | 190 MB | Local male speech in both languages |

Click the microphone and speak, then pause for the automatic reply. Recording stops after 30 seconds. Recognized text appears in chat and is processed automatically. Review uncertain Whisper transcripts before sending. Start another recording to interrupt speech. Use Listen to replay a reply, Stop voice to interrupt, and Settings to preview the voice or adjust speed and volume. Typed requests are silent. A local Windows English voice is used if available when Nara cannot speak English.

If recording fails, check the Windows input device and Settings → Privacy & security → Microphone → desktop app access. Raw recordings are temporary. The text transcript is retained in local history. Voice recognition and synthesis run on CPU.

## Music and Windows commands

Try **Open YouTube**, **Play some music**, **Play Shape of You**, **မြန်မာသီချင်း ဖွင့်ပေးပါ**, **Pause the music**, **သီချင်း ဆက်ဖွင့်ပေးပါ**, or **Next song**. MERLIN uses a dedicated Microsoft Edge profile. YouTube receives search terms. Keep that window open for playback controls. If YouTube asks for consent, shows an ad or blocks playback, finish the prompt in Edge and retry. YouTube can pick a different recording or version. Quitting MERLIN closes its managed Edge window.

Try **Notepad ဖွင့်ပေးပါ**, **Calculator ကို open လုပ်ပေးပါ။**, **Open browser** or **Close Notepad**. Windows controls whether an app prompts to save or restores tabs later.

## Local conversation

Install [Ollama for Windows](https://ollama.com/download/windows) and start it. In PowerShell, check installed models and explicitly download the default if missing.

```powershell
ollama list
ollama pull qwen3:4b-instruct
```

Change the model tag in Settings to use another installed chat model. Choose Auto to follow each message's language, or choose English or မြန်မာ. The local model may make mistakes, particularly in Burmese. Local app commands work independently of model setup. If chat is unavailable, start Ollama, check the model tag, and resend the message.

The desktop starts its own FastAPI process on a random loopback port. Chat uses the local Ollama endpoint on port 11434. Messages, settings and position are stored in %LOCALAPPDATA%\io.marlin.companion\marlin.sqlite. Only use trusted local model tags. No API key is needed.

## Build and run from source

Install Python 3.12 x64, Node 24, stable Rust MSVC via rustup, Visual Studio C++ desktop build tools with the Windows 11 SDK, and WebView2. From the project root in PowerShell, use your Python 3.12 executable for the first command.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover backend
npm.cmd ci
.\package-engine.ps1
npm.cmd run tauri -- dev
```

The packaging script downloads the Python 3.12.10 x64 embedded archive from python.org and checks its SHA-256 before staging the runtime and dependencies. Re-run it after Python changes. Quit the dev app before building the installer.

```powershell
npm.cmd run tauri -- build --bundles nsis
```

Find the installer under src-tauri\target\release\bundle\nsis. Run `.venv\Scripts\python.exe -X utf8 backend/chat.py` to time three short local prompts.
## Version 0.2 baseline measurements

On the target laptop, four short Ko Banyar synthetic clips took Raj 4.06, 2.23, 2.13 and 2.47 seconds to recognize. They covered opening YouTube, a Burmese music request, a mixed Calculator request and a greeting. The music transcription had a small spelling variation handled by the command parser. Whisper auto recognized English but misidentified the three other clips. English-only recognition took 4.69 seconds on the first clip. These are synthetic checks, not estimates of accuracy for your microphone.

Ko Banyar took 1.72 seconds for a Burmese greeting, 5.66 seconds for the first English introduction and 1.83 seconds for a mixed YouTube confirmation. Next Chapter’s public Ko Banyar clip was 3.50 seconds versus 3.35 seconds for MERLIN reading its Raj transcript. Both were 24 kHz. Low-energy 20 ms frames accounted for 25.1% and 26.2% respectively. Raj recognized identical Burmese wording from both. Human listening is still needed to judge accent and naturalness.

Voice resources include [Nara Mini v1](https://huggingface.co/YeeNyunn/nara-mini-v1), [Raj 0.6B](https://huggingface.co/aungzaythant/Raj-0.6B), [Whisper Small](https://huggingface.co/Systran/faster-whisper-small) and [llama.cpp](https://github.com/ggml-org/llama.cpp). Nara’s license and notices are under backend/nara. The [Next Chapter speech demo](https://voice.nextchapterkonay.io/#tts) provides the comparison voice.


## Local bilingual conversation

MERLIN displays local Ollama replies as they arrive. For voice turns, it starts playback at the first completed sentence. Say “Hey MERLIN” during a spoken reply to interrupt. After the reply ends, you have eight seconds to continue speaking. Typed questions stay silent. Settings shows the most recent time from the listener’s last speech frame to the browser’s first local audio playback event.

Under Settings → Conversation voice, preview Ko Banyar and Htet Myat on the same Burmese sentence with English app names. Download a missing voice pack before selecting it. Selection applies to desktop speech and Telegram reminders. MERLIN keeps Ko Banyar until you choose another preset.

Ordinary messages in your paired Telegram chat go through local Ollama. Desktop and Telegram keep separate conversation histories. Explicit commands still go through local app and reminder handlers. Telegram transport requires internet. Local desktop conversation with installed model packs uses the loopback Ollama service.

See [conversation measurements](CONVERSATION-RESULTS.md) for latency definitions and limitations.
