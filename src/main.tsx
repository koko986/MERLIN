import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { createRoot } from "react-dom/client";
import {request,useVoice,Packs} from "./voice"
import {
  getCurrentWindow,
  availableMonitors,
  primaryMonitor,
  PhysicalPosition,
  LogicalSize,
} from "@tauri-apps/api/window";
import {Telegram} from "./Telegram";
import { Wizard } from "./Wizard";
import "./style.css";

type Choice = [string, string, string, number | null];
type Message = { role: string; text: string; choices?: Choice[]; quit?: boolean; playback?: string };
type Position = { x: number; y: number };
type State = {
  settings: {preset?:string;wake?:boolean; speed?:number;volume?:number;position?: Position; language?: string };
  history: [string, string][];
  apps: string[];
  model: string;
};
const win = getCurrentWindow();

let anchor: Position;

async function layout(expanded: boolean, saved?: Position) {
  const monitors = await availableMonitors();
  const point = saved ?? anchor;
  const display =
    monitors.find(
      (m) =>
        point &&
        point.x >= m.position.x &&
        point.y >= m.position.y &&
        point.x < m.position.x + m.size.width &&
        point.y < m.position.y + m.size.height,
    ) ?? (await primaryMonitor())!;
  const { position: p, size: s } = display.workArea;
  const scale = display.scaleFactor;
  const width = expanded ? Math.min(388, s.width / scale) : 124;
  const height = expanded ? Math.min(552, s.height / scale) : 108;
  const x = Math.round(
    Math.max(
      p.x,
      Math.min(
        (point?.x ?? p.x + s.width - 168 * scale) - (width - 124) * scale,
        p.x + s.width - width * scale,
      ),
    ),
  );
  const y = Math.round(
    Math.max(
      p.y,
      Math.min(
        (point?.y ?? p.y + s.height - 144 * scale) - (height - 108) * scale,
        p.y + s.height - height * scale,
      ),
    ),
  );
  if (!expanded) anchor = { x, y };
  await win.setPosition(new PhysicalPosition(x, y));
  await win.setSize(new LogicalSize(width, height));
}

function App() {
  const [open, setOpen] = useState(false);
  const [prefs, setPrefs] = useState(false);
  const [lang, setLang] = useState("auto");
  const [model, setModel] = useState("");

  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState("");
  const [input, setInput] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const drag = useRef<Position | null>(null);
  const voice=useVoice()
  const [wake,setWake]=useState(false)
  const [draft,setDraft]=useState("")

  const [scanning,setScanning]=useState(false)
  async function addApp(){
    setScanning(true)
    try{await request({op:"pick_app"})}
    catch{voice.notify("Couldn't add the app. Try again.")}
    finally{setScanning(false)}
  }
  type Alert={id:number;generation:number;body:string;due:number;shown:number|null}
  const [alert,setAlert]=useState<Alert|null>(null)
  const alertVoice=useRef(voice.speak)
  alertVoice.current=voice.speak
  useEffect(()=>{
    let live=true,timer:number
    async function poll(){
      try {
        const rows=await request<Alert[]>({op:"alerts"})
        if(!live)return
        const first=rows[0]
        setAlert(first??null)
        if(first && !first.shown){
          await layout(true);await win.show();setOpen(true)
          await request({op:"reminder_seen",id:first.id,generation:first.generation})
          void alertVoice.current(first.body)
        }
      } catch { /* Retry when the backend is ready. */ }
      finally {if(live)timer=window.setTimeout(poll,2000)}
    }
    void poll()
    return ()=>{live=false;clearTimeout(timer)}
  },[])
  const speechEnded=useRef<number|null>(null)
  const [replyTime,setReplyTime]=useState("")
  const turnId=useRef("")
  const [conversation,setConversation]=useState(false)
  const [partial,setPartial]=useState("")
  const [preset,setPreset]=useState("ko-banyar")
  function interrupt(){
    const turn=turnId.current
    turnId.current=""
    if(turn)void request({op:"stream_cancel",turn})
    voice.stop();setBusy("");setPartial("")
  }
  const interruptRef=useRef(interrupt)
  interruptRef.current=interrupt
  const blocked=!!busy||voice.speaking
  const latest=useRef({open,blocked,lang,receive:(text:string,uncertain:boolean)=>{}})
  latest.current={open,blocked,lang,receive:(text,uncertain)=>{
    if(uncertain||input.trim()){
      setInput(text);setReview(true);voice.notify("Check the transcript and press Send.")
    }else void send(text,undefined,true)
  }}
  const listen=(mode:string,playback=false)=>request<{monitoring:boolean,listening:boolean,finishing:boolean,draft:string,error?:string,result?:{text:string,review?:boolean,endAgeMs?:number}}>({op:"listen",mode,playback,language:latest.current.lang})
  async function setHandsFree(enabled:boolean){
    await listen(enabled?"enable":"disable")
    setWake(enabled)
    if(!enabled)setConversation(false)
    voice.setStage("")
    setDraft("")
    voice.notify("")
    await request({wake:enabled})
  }
  async function microphone(){
    if(voice.stage){await listen("finish");return}
    interrupt()
    voice.notify("")
    await listen("start")
    voice.setStage("Listening")
  }
  const polling=wake||conversation||!!voice.stage
  useEffect(()=>{
    if(!wake)return
    void listen("resume",blocked)
  },[wake,blocked])
  useEffect(()=>{
    if(!polling)return
    let cancelled=false, timer:number
    async function poll(){
      try{
        const state=await listen("poll")
        if(cancelled)return
        if(!state.monitoring && !turnId.current && !state.result)setConversation(false)
        if(state.listening && turnId.current)interruptRef.current()
        if(state.listening||state.result||state.error){
          if(!latest.current.open){
            await layout(true)
            await win.show()
            setOpen(true)
          }
          setPrefs(false)
        }
        voice.setStage(state.listening?(state.finishing?"Finishing":"Listening"):"")
        setDraft(state.draft)
        if(state.error){
          voice.notify(state.error)
          if(!state.listening && !state.error.startsWith("I didn't hear") && !state.error.startsWith("Please say")){
            setWake(false);void listen("disable");void request({wake:false})
          }
        }
        if(state.result){
          speechEnded.current=state.result.endAgeMs==null?null:performance.now()-state.result.endAgeMs
          latest.current.receive(state.result.text,!!state.result.review)
        }
        timer=window.setTimeout(poll,state.listening?100:240)
      }catch{voice.notify("Microphone disconnected. Try again.");voice.setStage("");setWake(false)}
    }
    void poll()
    return ()=>{cancelled=true;clearTimeout(timer)}
  },[polling])
  const [sleeping,sleep]=useState(false)
  const [playback,setPlayback]=useState("")
  const [review,setReview]=useState(false)
  useEffect(()=>{
    sleep(false)
    if(!open&&!busy&&!voice.speaking){
      const timeout=setTimeout(()=>sleep(true),60000)
      return ()=>clearTimeout(timeout)
    }
  },[open,busy,voice.speaking])
  const my = lang === "my";
  useEffect(() => {
    let timer: number;
    const unlisten = win.onMoved(({ payload }) => {
      clearTimeout(timer);
      timer = window.setTimeout(async () => {
        const size = await win.innerSize();
        if (size.width / (await win.scaleFactor()) < 130) {
          anchor = { x: payload.x, y: payload.y };
          await request({ position: anchor });
        }
      }, 250);
    });
    request<State>({})
      .then(async (state) => {
        setMessages(state.history.map(([role, text]) => ({ role, text })));
        setLang(state.settings.language ?? "auto");
        setModel(state.model);
        setPreset(state.settings.preset??"ko-banyar")
        voice.setSpeed(state.settings.speed??1)
        voice.setVolume(state.settings.volume??.8)

        if(state.settings.wake){await listen("enable");setWake(true)}
        await layout(false, state.settings.position);
      })
      .catch(() => layout(false))
      .finally(() => win.show());
    return () => {
      clearTimeout(timer);
      unlisten.then((stop) => stop());
    };
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView();
    if (open && !busy && !prefs) field.current?.focus();
  }, [messages, busy, open, prefs]);

  async function toggle() {if(voice.stage)return;
    await layout(!open);
    setPrefs(false);
    setOpen(!open);
  }
  async function send(text: string, choice?: Choice, spoken=false) {
    if (busy || !text.trim()) return;
    voice.stop()
    voice.notify("")
    setReview(false)
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    setBusy(
      choice || /play|pause|resume|next|သီချင်း|open|close|launch|quit|start|exit|ဖွ|ပိတ်/i.test(text)
        ? "working"
        : "thinking",
    );
    const start=spoken?speechEnded.current:null
    speechEnded.current=null
    let played=false
    const onPlaying=()=>{
      if(!played && start!==null)setReplyTime(((performance.now()-start)/1000).toFixed(1))
      played=true
    }
    const turn=crypto.randomUUID()
    turnId.current=turn
    let consumed=0
    let queue=Promise.resolve()
    let complete=false
    let streamed=false
    function update(text:string, final=false){
      if(turnId.current!==turn)return
      if(!final && text){setPartial(text);streamed=true}
      if(!spoken)return
      let rest=text.slice(consumed)
      while(rest){
        const match=rest.match(/^[\s\S]*?(?:[။!?]+|\.(?=\s))/u)
        const sentence=match?.[0]??(final?rest:"")
        if(!sentence)break
        consumed+=sentence.length;rest=rest.slice(sentence.length)
        if(sentence.trim())queue=queue.then(async()=>{if(turnId.current===turn)await voice.speak(sentence.trim(),undefined,onPlaying)})
      }
    }
    async function pollStream(){
      while(!complete && turnId.current===turn){
        await new Promise(resolve=>setTimeout(resolve,100))
        if(complete)break
        try{
          const value=await request<{text:string}>({op:"stream_read",turn})
          if(!complete)update(value.text)
        }catch{break}
      }
    }
    try {
      if(spoken){await listen("monitor");setConversation(true)}
      const announce=spoken && (await request<{announce:boolean}>({op:"prepare",text})).announce
      if(announce) await voice.speak(my || (lang==="auto"&&/[\u1000-\u109f]/.test(text))?"သီချင်း ဖွင့်ပေးပါမယ်။":"Starting the music.")
      void pollStream()
      const result = await request<Message>({ text, choice,turn });
      complete=true
      if(turnId.current!==turn)return
      setPartial("")
      if('playback' in result)setPlayback(result.playback??"")
      setMessages((m) => [...m, { ...result, role: "assistant" }]);
      if(result.quit){
        try { if(spoken) await voice.speak(result.text) } finally { await invoke("quit_merlin") }
        return
      }
      if(spoken && (!announce || !result.playback)){
        if(streamed){update(result.text,true);await queue}
        else await voice.speak(result.text,undefined,onPlaying)
        if(turnId.current===turn)await listen("follow")
      }
    } catch {
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: my
            ? "MERLIN ကို ပြန်ဖွင့်ပါ။"
            : "Connection lost. Restart MERLIN from the tray.",
        },
      ]);
    } finally {
      complete=true
      if(turnId.current===turn){turnId.current="";setBusy("");setPartial("");if(spoken)void listen("follow")}
    }
  }
  const wizard = (
    <div className={"wizard " + (voice.speaking?"speaking":voice.stage==="Listening"?"listening":voice.stage?"thinking":busy || (sleeping?"sleeping":"idle"))}>
      <Wizard />
    </div>
  );
  if (!open)
    return (
      <button
        className="pet"
        aria-label="Open MERLIN"
        onKeyDown={(e) => {
          if (e.key === "Enter") toggle();
        }}
        onPointerDown={(e) => {
          if (!e.button) {
            drag.current = { x: e.screenX, y: e.screenY };
            e.currentTarget.setPointerCapture(e.pointerId);
          }
        }}
        onPointerMove={async (e) => {
          const start = drag.current;
          if (
            !start ||
            !(e.buttons & 1) ||
            Math.hypot(e.screenX - start.x, e.screenY - start.y) < 4
          )
            return;
          drag.current = null;
          await win.startDragging();
          const { x, y } = await win.outerPosition();
          anchor = { x, y };
          await request({ position: anchor });
        }}
        onPointerUp={() => {
          if (drag.current) toggle();
          drag.current = null;
        }}
      >
        {wizard}
        {wake&&<span className="wake-dot" title="Hey MERLIN enabled"/>}
      </button>
    );
  return (
    <main
      onKeyDown={(e) => {
        if (e.key === "Escape") prefs ? setPrefs(false) : toggle();
      }}
    >
      <header>
        {wizard}
        <strong>MERLIN</strong>
        <button disabled={!!voice.stage} title="Settings" onClick={() => {setPrefs(!prefs)}}>
          {prefs ? "←" : "⚙"}
        </button>
        <button title="Minimize" onClick={toggle}>
          −
        </button>
      </header>
      <label className="handsfree"><input type="checkbox" checked={wake} onChange={e=>setHandsFree(e.target.checked)}/>Hey MERLIN <small>{wake?(blocked?"Paused":"Listening locally"):"Hands-free"}</small></label>
      {alert&&<div role="alert"><strong>Reminder · {new Date(alert.due*1000).toLocaleTimeString()}</strong><p>{alert.body}</p>
        {(["done","snooze"] as const).map(action=><button key={action} onClick={async()=>{
          await request({op:"reminder_action",action,id:alert.id,generation:alert.generation});setAlert(null)
        }}>{action==="done"?"Done":"Snooze 10 min"}</button>)}</div>}
      {prefs ? (
        <section>
          <h2>{my ? "ဆက်တင်များ" : "Settings"}</h2>
          <label>Speed · {voice.speed.toFixed(1)}×<input type="range" min=".7" max="1.4" step=".1" value={voice.speed} onChange={e=>{const speed=+e.target.value;voice.setSpeed(speed);request({speed})}}/></label>
          <label>Volume · {Math.round(voice.volume*100)}%<input type="range" min="0" max="1" step=".05" value={voice.volume} onChange={e=>{const volume=+e.target.value;voice.setVolume(volume);request({volume})}}/></label>
          {replyTime&&<small>Last spoken reply started {replyTime} s after speech ended</small>}
          <label>Conversation voice<select value={preset} onChange={async e=>{
            const value=e.target.value
            try{await request({preset:value});setPreset(value)}catch{voice.notify("Download this voice pack first.")}
          }}><option value="ko-banyar">Ko Banyar</option><option value="htet-myat">Htet Myat</option></select></label>
          <div className="pack">{["ko-banyar","htet-myat"].map(v=><button key={v} onClick={()=>voice.speak("Chrome ဖွင့်ပြီးပြီ။ YouTube မှာ ဘာနားထောင်ချင်လဲ။",v)}>▷ {v==="ko-banyar"?"Ko Banyar":"Htet Myat"}</button>)}</div>
          <Telegram/>
          <Packs/>
          <label>
            Language · ဘာသာစကား
            <select
              value={lang}
              onChange={(e) => {
                setLang(e.target.value);
                request({ language: e.target.value });
              }}
            >
              <option value="auto">Auto · အလိုအလျောက်</option>
              <option value="en">English</option>
              <option value="my">မြန်မာ</option>
            </select>
          </label>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              request({ model });
              setPrefs(false);
            }}
          >
            <label>
              Ollama model
              <input
                required
                pattern="[a-zA-Z0-9][a-zA-Z0-9._:/\-]*"
                value={model}
                onChange={(e) => setModel(e.target.value)}
              />
            </label>
            <button className="save">Save</button>
          </form>
          <div className="pack">Portable apps<button disabled={scanning} onClick={addApp}>Add .exe</button></div>
        </section>
      ) : (
        <>
          <article>
            {!messages.length && (
              <aside>
                <div className="welcome">✦</div>
                <h2>မင်္ဂလာပါ!</h2>
                <p>{my ? "ဘာကူညီပေးရမလဲ။" : "How can I help?"}</p>
                {["Notepad ဖွင့်ပေးပါ", "Play some music"].map((x) => (
                  <button key={x} onClick={() => send(x)}>
                    {x} ↗
                  </button>
                ))}
              </aside>
            )}
            {messages.map((m, i) => (
              <div key={i} className={m.role}>
                {m.text}
                {m.role==="assistant"&&<button className="read" title="Read aloud" disabled={!!voice.stage||!!busy} onClick={()=>voice.speak(m.text)}>▷ Listen</button>}
                {i === messages.length - 1 &&
                  m.choices?.map((c) => (
                    <button key={c[0]} onClick={() => send(c[0], c)}>
                      {c[0]}
                    </button>
                  ))}
              </div>
            ))}
            {busy && !partial && !voice.speaking && (
              <small>
                {busy === "working"
                  ? my
                    ? "လုပ်နေပါတယ်"
                    : "Working"
                  : my
                    ? "စဉ်းစားနေပါတယ်"
                    : "Thinking"}
                …
              </small>
            )}
            {partial&&<div className="assistant" aria-live="off">{partial}</div>}
            <div ref={end} />
          </article>
          {playback&&<small className="status" title={playback}>♫ {playback}</small>}
          {voice.stage&&<div className="live" role="status"><small>{voice.stage==="Listening"?"● Listening":"Finishing…"}</small><div>{draft}</div></div>}
          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              send(input,undefined,review);
            }}
          >
            <input
              disabled={!!voice.stage}
              ref={field}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={my ? "စာရေးပါ…" : "Ask MERLIN…"}
            />
            <button type="button" title={voice.stage==="Listening"?"Finish recording":"Start recording"} aria-label={voice.stage==="Listening"?"Finish recording":"Start recording"} className="mic" disabled={!!busy||!!voice.stage&&voice.stage!=="Listening"} onClick={microphone}>
              {voice.stage==="Listening"?"■":<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" strokeWidth="2"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8"/></svg>}</button>
            <button disabled={!!voice.stage||!!busy || !input.trim()} aria-label="Send">
              ↑
            </button>
          </form>
        </>
      )}
    {voice.speaking&&<button className="stop" onClick={interrupt}>■ Stop voice</button>}
      {voice.notice&&<button className="notice" onClick={()=>voice.notify("")}>{voice.notice} ×</button>}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
