"use client";
import {useEffect,useRef,useState} from "react";
import {cms} from "@/lib/cms";
import {CmsState,useCms} from "./CmsShell";

type Catalog={operations:{key:string;scope:string}[];max_rows:number;deadline_seconds:number};
type Result={operation:string;scope:string;status:string;as_of:string;audit_id:number;scientific_or_release_authorization:false;source_version?:number;counts?:Record<string,number>};
const labels:Record<string,string>={
  audit_brain_atlas:"یکپارچگی اطلس مغز",audit_assessments:"یکپارچگی Assessment",
  audit_case_graphs:"گراف و تاریخچهٔ کیس",audit_study_plans:"یکپارچگی برنامهٔ مطالعه",
  audit_recommendation_feedback:"یکپارچگی بازخورد پیشنهادها",audit_v06_release:"منابع و تاریخ‌گذاری تاریخ روان‌شناسی",
  verify_research_datasets:"یکپارچگی آرشیو پژوهش",verify_brain_receipt:"بازبینی رسید ثابت انتشار مغز",source_impact:"اثر منبع بر مراجع و شواهد"
};
const statuses:Record<string,string>={PASS:"بررسی محدود بدون خطای تشخیص‌داده‌شده",ISSUES_OR_UNAVAILABLE:"مغایرت یا شواهد ناکافی",NOT_APPLICABLE:"برای این هدف قابل اجرا نیست"};
export default function DiagnosticControls(){
  const {me,can}=useCms();
  const allowed=can("cms_owner");
  const [catalog,setCatalog]=useState<Catalog>();
  const [operation,setOperation]=useState("");
  const [target,setTarget]=useState("");
  const [sourceVersion,setSourceVersion]=useState("");
  const [caseRef,setCaseRef]=useState("");
  const [method,setMethod]=useState("totp");
  const [token,setToken]=useState("");
  const [result,setResult]=useState<Result>();
  const [error,setError]=useState<unknown>();
  const [busy,setBusy]=useState(false);
  const lock=useRef(false);
  useEffect(()=>{
    if(!allowed)return;
    let active=true;
    void cms<Catalog>("/operations/diagnostics/").then(r=>{if(active){setCatalog(r.data);setOperation(r.data.operations[0]?.key??"");setCaseRef(crypto.randomUUID())}}).catch(e=>{if(active)setError(e)});
    return ()=>{active=false};
  },[allowed]);
  const scope=catalog?.operations.find(x=>x.key===operation)?.scope;
  const corpus=scope?.endsWith("_corpus");
  const targetId=Number(target);
  const version=Number(sourceVersion);
  const valid=!!scope&&(corpus||Number.isSafeInteger(targetId)&&targetId>0)&&
    (scope!=="source"||(/^\d+$/.test(sourceVersion)&&Number.isSafeInteger(version)&&version>=0));
  async function run(){
    if(lock.current||!valid||!token.trim())return;
    lock.current=true;setBusy(true);setError(undefined);setResult(undefined);
    const body={operation,target_id:corpus?0:targetId,case_ref:caseRef,...(scope==="source"?{source_version:version}:{})};
    try{
      await cms("/auth/step-up/",{method:"POST",body:JSON.stringify({action:"operations_diagnostic",target_id:1,payload:body,method,token:token.trim()})},me.user.id);
      setResult((await cms<Result>("/operations/diagnostics/",{method:"POST",body:JSON.stringify(body)},me.user.id)).data);
    }catch(e){setError(e)}
    finally{setToken("");lock.current=false;setBusy(false)}
  }
  if(!allowed)return null;
  return <section className="card stack" aria-label="تشخیص محدود یکپارچگی">
    <h2>تشخیص محدود یکپارچگی</h2>
    <p>فقط اعتبارسنجی ثبت‌شده، بدون دسترسی به ترمینال یا خروجی خام. نتیجهٔ موفق، تأیید علمی یا مجوز انتشار نیست. اجرای حجیم و آزمون‌های کامل خارج از این مسیر هستند.</p>
    {error!==undefined&&<CmsState error={error}/>}
    {catalog&&<>
      <p>سقف رکورد انتخابی: {catalog.max_rows.toLocaleString("fa-IR")}؛ بودجهٔ زمان: {catalog.deadline_seconds.toLocaleString("fa-IR")} ثانیه.</p>
      <label>نوع تشخیص<select value={operation} disabled={busy} onChange={e=>{setOperation(e.target.value);setTarget("");setSourceVersion("");setResult(undefined)}}>{catalog.operations.map(o=><option key={o.key} value={o.key}>{labels[o.key]??o.key}</option>)}</select></label>
      {corpus?<p>محدوده: کل دامنهٔ ثبت‌شده، فقط در سقف مجاز.</p>:<label>شناسهٔ دقیق {scope==="user"?"کاربر":scope==="case"?"کیس":scope==="source"?"منبع":"دیتاست"}<input inputMode="numeric" dir="ltr" value={target} disabled={busy} onChange={e=>{setTarget(e.target.value);setResult(undefined)}}/></label>}
      {scope==="source"&&<label>نسخهٔ فعلی منبع<input inputMode="numeric" dir="ltr" value={sourceVersion} disabled={busy} onChange={e=>{setSourceVersion(e.target.value);setResult(undefined)}}/></label>}
      <label>شناسهٔ درخواست پشتیبانی<input dir="ltr" value={caseRef} disabled={busy} onChange={e=>setCaseRef(e.target.value)}/></label>
      <label>روش تأیید تشخیص<select value={method} disabled={busy} onChange={e=>setMethod(e.target.value)}><option value="totp">رمز یک‌بارمصرف</option><option value="recovery">کد بازیابی</option></select></label>
      <label>کد تأیید تشخیص<input type="password" autoComplete="one-time-code" value={token} disabled={busy} onChange={e=>setToken(e.target.value)}/></label>
      <button type="button" className="button secondary" disabled={busy||!valid||!token.trim()||!caseRef} onClick={()=>void run()}>{busy?"در حال تشخیص…":"اجرای تشخیص با MFA"}</button>
      {result&&<div role="status"><p>{result.scope==="source"&&result.status==="PASS"?"بررسی اثر تکمیل شد؛ وجود یا نبود مراجع به معنی تأیید علمی نیست.":statuses[result.status]??result.status}</p>{result.counts&&<><p>نسخهٔ منبع: {result.source_version}</p><dl>{Object.entries(result.counts).map(([k,v])=><div key={k}><dt>{({canonical:"مراجع جاری",review:"شواهد بازبینی",archives:"آرشیو",successors:"جانشینی‌ها"} as Record<string,string>)[k]??k}</dt><dd>{v.toLocaleString("fa-IR")}</dd></div>)}</dl></>}<p>Audit: {result.audit_id}؛ زمان: <time dateTime={result.as_of}>{result.as_of}</time></p></div>}
    </>}
  </section>
}
