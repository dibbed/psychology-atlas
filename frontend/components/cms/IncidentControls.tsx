"use client";
import {useEffect,useRef,useState} from "react";
import {cms,CmsError} from "@/lib/cms";
import {CmsState,useCms} from "./CmsShell";

type State={version:number;import_paused:boolean;publication_paused:boolean};
type Action="pause_import"|"resume_import"|"pause_publication"|"resume_publication"|"invalidate_graph";
type Request={version:number;action:Action;reason:string;request_key:string};
type Receipt=State&{id:number;replayed:boolean;graph_generation:string|null};
const labels:Record<Action,string>={
  pause_import:"توقف ورود داده",resume_import:"ادامهٔ ورود داده",
  pause_publication:"توقف Apply انتشار",resume_publication:"ادامهٔ Apply انتشار",
  invalidate_graph:"بی‌اعتبارسازی Cache گراف",
};
export default function IncidentControls(){
  const {me,can}=useCms();
  const [state,setState]=useState<State>();
  const [error,setError]=useState<unknown>();
  const [action,setAction]=useState<Action>("invalidate_graph");
  const [reason,setReason]=useState("INCIDENT_SAFETY");
  const [method,setMethod]=useState("totp");
  const [token,setToken]=useState("");
  const [ack,setAck]=useState(false);
  const [busy,setBusy]=useState(false);
  const [pending,setPending]=useState<Request>();
  const [receipt,setReceipt]=useState<Receipt>();
  const lock=useRef(false);
  const allowed=can("cms_owner");
  async function load(){
    if(lock.current)return;
    lock.current=true;setBusy(true);
    try{setState((await cms<State>("/operations/control/")).data);setAction("invalidate_graph");setAck(false);setError(undefined)}
    catch(e){setError(e)}
    finally{lock.current=false;setBusy(false)}
  }
  useEffect(()=>{if(allowed)void load()},[allowed]);
  async function apply(retry:boolean){
    if(lock.current||!state||!allowed||(!retry&&(!ack||!token.trim())))return;
    const body=retry?pending:{version:state.version,action,reason,request_key:crypto.randomUUID()};
    if(!body)return;
    lock.current=true;setBusy(true);setError(undefined);setReceipt(undefined);setPending(body);
    try{
      if(!retry)await cms("/auth/step-up/",{method:"POST",body:JSON.stringify({action:"operations_control",target_id:1,payload:body,method,token:token.trim()})},me.user.id);
      const response=await cms<Receipt>("/operations/control/",{method:"POST",headers:{"If-Match":'"'+body.version+'"'},body:JSON.stringify(body)},me.user.id);
      setReceipt(response.data);setPending(undefined);setAck(false);setAction("invalidate_graph");
      // A replay can refer to an older receipt: always re-read live state.
      setState((await cms<State>("/operations/control/")).data);
    }catch(e){
      setError(e);
      if(e instanceof CmsError&&e.code!=="UNKNOWN_OUTCOME"&&e.status!==503)setPending(undefined);
    }finally{setToken("");lock.current=false;setBusy(false)}
  }
  if(!allowed)return null;
  const actions:Action[]=state?[state.import_paused?"resume_import":"pause_import",state.publication_paused?"resume_publication":"pause_publication","invalidate_graph"]:[];
  return <section className="card stack" aria-label="کنترل محدود رخداد">
    <h2>کنترل محدود رخداد</h2>
    <p>فقط ورود دادهٔ CMS، Apply جدید و Cache گراف. توقف، اثرهای ثبت‌شده را بازنویسی نمی‌کند؛ Withdrawal و بررسی علمی همچنان مستقل هستند.</p>
    {error!==undefined&&<CmsState error={error}/>}
    {state?<><p role="status">ورود داده: {state.import_paused?"متوقف":"فعال"}؛ Apply جدید: {state.publication_paused?"متوقف":"فعال"}؛ نسخه: {state.version}</p>
      <button type="button" className="button secondary" onClick={()=>void load()} disabled={busy}>خواندن وضعیت جاری کنترل</button>
      {pending?<div className="stack"><p>درخواست با همان شناسه نگهداری شده است. بازیابی نتیجه ممکن است نیازمند MFA تازه باشد.</p>
        <button type="button" className="button secondary" disabled={busy} onClick={()=>void apply(true)}>بررسی نتیجه با همان شناسه</button></div>:<>
        <label>عملیات محدود<select value={actions.includes(action)?action:"invalidate_graph"} disabled={busy}
          onChange={e=>{setAction(e.target.value as Action);setAck(false)}}>{actions.map(value=><option key={value} value={value}>{labels[value]}</option>)}</select></label>
        <label>دلیل رخداد<select value={reason} disabled={busy} onChange={e=>{setReason(e.target.value);setAck(false)}}>
          <option value="INCIDENT_SAFETY">ایمنی</option><option value="INCIDENT_INTEGRITY">یکپارچگی</option><option value="INCIDENT_MAINTENANCE">نگهداری</option></select></label>
        <label>روش تأیید<select value={method} disabled={busy} onChange={e=>setMethod(e.target.value)}>
          <option value="totp">رمز یک‌بارمصرف</option><option value="recovery">کد بازیابی</option></select></label>
        <label>کد تأیید کنترل<input type="password" autoComplete="one-time-code" value={token} disabled={busy} onChange={e=>setToken(e.target.value)}/></label>
        <label className="cms-review-check"><input type="checkbox" checked={ack} disabled={busy} onChange={e=>setAck(e.target.checked)}/>اثر همین عملیات را بررسی کرده‌ام.</label>
        <button type="button" className="button primary" disabled={busy||!ack||!token.trim()||!actions.includes(action)} onClick={()=>void apply(false)}>ثبت کنترل با MFA</button>
      </>}
      {receipt&&<p role="status">رسید ثبت‌شده: {receipt.id}؛ نسخه: {receipt.version} {receipt.replayed?"(بازیابی نتیجه)":""}</p>}
    </>:busy?<CmsState loading/>:<button type="button" className="button secondary" onClick={()=>void load()}>دریافت وضعیت کنترل</button>}
  </section>
}
