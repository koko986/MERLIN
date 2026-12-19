import {useEffect, useRef, useState} from "react"
import {invoke} from "@tauri-apps/api/core"

export const request = <T,>(data: object) => invoke<T>("request", {data})
type Packs=Record<string,{size:number,ready:boolean,downloading?:boolean,received?:number,error?:string}>
const names:Record<string,string>={"htet-myat":"Htet Myat · Voice","ko-banyar":"Ko Banyar · Voice",raj:"Raj · Burmese + English",whisper:"Whisper · English"}

export function Packs(){
 const [packs,set]=useState<Packs>({})
 const [error,report]=useState("")
 useEffect(()=>{
  let done=false, timer:number
  async function refresh(){
   try{
    const data=await request<Packs>({op:"models"})
    if(!done){set(data);timer=window.setTimeout(refresh,1200)}
   }catch{report("Reconnect to MERLIN and reopen Settings.")}
  }
  refresh()
  return ()=>{done=true;clearTimeout(timer)}
 },[])
 return <div>{error}{Object.entries(packs).map(([key,p])=><div key={key} className="pack">
  <div>{names[key]}<br/><small>{(p.size/1e6).toFixed(1)} MB {p.error}</small></div>
  {p.ready?<small>✓ Installed</small>:p.downloading?<progress max={p.size} value={p.received}/>:<button onClick={()=>request<Packs>({op:"install",pack:key}).then(set).catch(()=>report("Check the connection."))}>Download</button>}
 </div>)}</div>
}

export function useVoice(){
 const [speed,setSpeed]=useState(1)
 const [volume,setVolume]=useState(.8)
 const [speaking,setSpeaking]=useState(false)
 const [stage,setStage]=useState("")
 const [notice,notify]=useState("")
 const cancel=useRef(()=>{})
 const generation=useRef(0)

 function stop(){
  generation.current++
  cancel.current()
  speechSynthesis.cancel()
  setSpeaking(false)
 }
 function fallback(text:string){
  return new Promise<void>((resolve,reject)=>{
   const utterance=new SpeechSynthesisUtterance(text)
   const voices=speechSynthesis.getVoices().filter(v=>v.localService&&v.lang.startsWith("en"))
   utterance.voice=voices.find(v=>/David|Mark|Guy/.test(v.name))??voices[0]??null
   if(!utterance.voice){reject(new Error("Install an English voice in Windows Settings."));return}
   utterance.rate=speed
   utterance.volume=volume
   utterance.onend=()=>resolve()
   utterance.onerror=()=>reject(new Error("Check Windows speech settings."))
   cancel.current=resolve
   speechSynthesis.speak(utterance)
  })
 }
 async function speak(text:string,preset?:string,onPlaying?:()=>void){
  stop()
  notify("")
  const id=generation.current
  setSpeaking(true)
  try{
   for(const part of text.match(/[\s\S]{1,450}(?:\s|$)|[\s\S]{1,450}/g)??[]){
    const data=await request<{audio?:string,error?:string}>({op:"synthesize",text:part,preset})
    if(id!==generation.current)return
    if(!data.audio){
     if(/[\u1000-\u109f]/.test(part))throw new Error(data.error)
     await fallback(part)
    }else{
     const audio=new Audio("data:audio/wav;base64,"+data.audio)
     audio.volume=volume
     audio.playbackRate=speed
     await new Promise<void>((resolve,reject)=>{
       cancel.current=()=>{audio.pause();resolve()}
       audio.onplaying=()=>onPlaying?.()
       audio.onended=()=>resolve()
       audio.onerror=()=>reject(new Error("Check your sound output."))
       audio.play().catch(reject)
     })
    }
    if(id!==generation.current)return
   }
  }catch(e){if(id===generation.current)notify(e instanceof Error?e.message:"Voice unavailable. Check Settings.")}
  finally{if(id===generation.current){setSpeaking(false);cancel.current=()=>{}}}
 }
 useEffect(()=>{
  speechSynthesis.getVoices()
  return stop
 },[])
 return {speak,stop,setStage,stage,notice,notify,speaking,speed,setSpeed,volume,setVolume}
}
