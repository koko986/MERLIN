import {useEffect,useState} from "react"
import {request} from "./voice"

type Status={connected?:boolean;paired?:boolean;code?:string;handle?:string;textOnly?:boolean;error?:string;status?:string}
export function Telegram(){
  const [state,setState]=useState<Status>({})
  const [key,setKey]=useState("")
  const [error,setError]=useState("")
  const [busy,setBusy]=useState(false)
  useEffect(()=>{
    let live=true
    async function poll(){
      try {const result=await request<Status>({op:"telegram"});if(live)setState(result)}
      catch {if(live)setError("Could not read Telegram settings.")}
    }
    void poll()
    const timer=setInterval(poll,4000)
    return ()=>{live=false;clearInterval(timer)}
  },[])
  async function update(action:string,extra:object={}){
    setBusy(true);setError("")
    try{
      const result=await request<Status>({op:"telegram",action,...extra})
      if(result.error)setError(result.error)
      else {setState(result);setKey("")}
    }catch{setError("Could not update Telegram settings.")}
    finally{setBusy(false)}
  }
  return <fieldset><legend>Telegram</legend>
    {state.connected?<><p>@{state.handle} · {state.paired?"Paired":"Waiting for pairing"}</p>
      {!state.paired&&<button disabled={busy} onClick={()=>update("open_pair")}>Pair in Telegram</button>}
      {state.code?<p>Send <code>/pair {state.code}</code> in your bot’s private chat within five minutes.</p>:
      !state.paired&&<button disabled={busy} onClick={()=>update("pair")}>New pairing code</button>}
      <label><input type="checkbox" checked={!!state.textOnly} onChange={e=>update("format",{textOnly:e.target.checked})}/> Text-only reminders</label>
      <button disabled={busy} onClick={()=>update("disconnect")}>Disconnect</button></>:
      <><label>Bot token<input type="password" autoComplete="off" value={key} onChange={e=>setKey(e.target.value)} /></label>
      <button disabled={busy||!key.trim()} onClick={()=>update("connect",{key})}>{busy?"Connecting…":"Connect bot"}</button></>}
    {(error||state.status)&&<p role="status">{error||state.status}</p>}
  </fieldset>
}

