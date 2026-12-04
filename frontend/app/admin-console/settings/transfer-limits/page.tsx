"use client";

import {useEffect,useRef,useState} from "react";
import {cms,CmsError,reviewReasonLabels,cmsDate,CmsPage} from "@/lib/cms";
import {CmsState,useCms} from "@/components/cms/CmsShell";
import {faNumber} from "@/lib/fa";

const labels={
  upload_max_bytes:"حداکثر حجم بارگذاری (بایت)",
  research_export_max_records:"حداکثر تعداد رکورد خروجی پژوهشی",
  research_export_max_bytes:"حداکثر حجم درخواست خروجی پژوهشی (بایت)",
  learning_export_max_items:"حداکثر تعداد آیتم خروجی آموزشی",
} as const;
type Key=keyof typeof labels;
type Limits=Record<Key,number>;
type History={version:number;limits:Limits;reason:string;restores_version:number|null;created_at:string};
type Policy={version:number;limits:Limits;ceilings:Limits;reason_codes:string[];history:CmsPage<History>};
type Preview={current_version:number;current:Limits;proposed:Limits;existing_artifacts_affected:false;accepted_jobs_affected:false};
const keys=Object.keys(labels) as Key[];
const endpoint="/settings/transfer-limits/";
const differs=(a:Limits,b:Limits)=>keys.some(k=>a[k]!==b[k]);

function LimitValues({value}:{value:Limits}){
  return <dl className="stack">{keys.map(k=><div key={k}><dt>{labels[k]}</dt><dd>{faNumber(value[k])}</dd></div>)}</dl>;
}

export default function TransferLimitsPage(){
  const {me,can,setDirty,leave}=useCms();
  const allowed=can("cms_owner"),editable=allowed&&can("cms_settings_edit");
  const [base,setBase]=useState<{data:Policy;etag:string|null}>();
  const [limits,setLimits]=useState<Limits>();
  const [reason,setReason]=useState(""),[restore,setRestore]=useState<number>();
  const [method,setMethod]=useState("totp"),[token,setToken]=useState("");
  const [preview,setPreview]=useState<{key:string;data:Preview}>();
  const [busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[dirty,setFormDirty]=useState(false);
  const [error,setError]=useState<unknown>(),[locked,setLocked]=useState(false),[saved,setSaved]=useState(false);
  const [request,setRequest]=useState({page:1,serial:0});
  const busyRef=useRef(false);
  const body={...limits,reason,expected_version:base?.data.version,...(restore===undefined?{}:{restores_version:restore})};
  const key=JSON.stringify([base?.etag,body]);
  const valid=!!base?.etag&&!!limits&&keys.every(k=>Number.isSafeInteger(limits[k])&&limits[k]>=1&&limits[k]<=base.data.ceilings[k])
    &&differs(limits,base.data.limits)&&base.data.reason_codes.includes(reason);
  useEffect(()=>{setDirty(dirty||busy);return()=>setDirty(false);},[dirty,busy,setDirty]);
  useEffect(()=>{
    if(!allowed)return;
    let active=true;setLoading(true);setError(undefined);setPreview(undefined);
    void cms<Policy>(endpoint+"?page="+request.page).then(snapshot=>{
      if(!active)return;
      setBase(snapshot);setLimits(snapshot.data.limits);setReason("");setRestore(undefined);setToken("");setFormDirty(false);setLocked(false);
    }).catch(e=>{if(active)setError(e);}).finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[allowed,request]);
  const edited=()=>{setPreview(undefined);setSaved(false);setFormDirty(true);};
  const reload=(page=1)=>leave(()=>{setSaved(false);setRequest(r=>({page,serial:r.serial+1}));});
  function selectHistory(version:number,value:Limits){
    setLimits({...value});setRestore(version);setReason("");setToken("");edited();
  }
  async function checkImpact(){
    if(!editable||!valid||locked||loading||busyRef.current||!base?.etag)return;
    busyRef.current=true;setBusy(true);setError(undefined);setPreview(undefined);
    try{
      const result=await cms<Preview>(endpoint+"preview/",{method:"POST",headers:{"If-Match":base.etag},body:JSON.stringify(body)},me.user.id);
      if(result.data.current_version===base.data.version)setPreview({key,data:result.data});
    }catch(e){setError(e);if(e instanceof CmsError&&e.status===412)setLocked(true);}
    finally{busyRef.current=false;setBusy(false);}
  }
  async function save(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!editable||!valid||locked||loading||busyRef.current||!base?.etag||preview?.key!==key||!token.trim())return;
    busyRef.current=true;setBusy(true);setError(undefined);setSaved(false);
    let posted=false;
    try{
      await cms("/auth/step-up/",{method:"POST",body:JSON.stringify({method,token,action:"transfer_limits",target_id:1,payload:body})},me.user.id);
      await cms(endpoint,{method:"POST",headers:{"If-Match":base.etag},body:JSON.stringify(body)},me.user.id);
      posted=true;
      const snapshot=await cms<Policy>(endpoint+"?page=1");
      setBase(snapshot);setLimits(snapshot.data.limits);setReason("");setRestore(undefined);setPreview(undefined);setFormDirty(false);setSaved(true);
    }catch(e){
      setError(e);
      if(posted||(e instanceof CmsError&&(e.code==="UNKNOWN_OUTCOME"||[409,412].includes(e.status)||e.status>=500)))setLocked(true);
    }finally{setToken("");busyRef.current=false;setBusy(false);}
  }
  if(!allowed)return <CmsState error={new CmsError(403,"PERMISSION_DENIED","")}/>;
  return <div className="stack" dir="rtl">
    <a className="cms-link" href="/admin-console/settings">بازگشت به تنظیمات</a>
    <div className="cms-title"><h1>محدودیت‌های ورود و خروج داده</h1>
      <p className="muted">این سقف‌ها فقط درخواست‌های جدید را محدود می‌کنند. فایل‌های قبلی، کارهای پذیرفته‌شده و خروجی حقوق حریم خصوصی تغییر نمی‌کنند. سقف‌های سخت امنیتی قابل افزایش نیستند.</p></div>
    <button className="button secondary" type="button" disabled={busy||loading} onClick={()=>reload()}>دریافت دوبارهٔ تنظیمات و تاریخچه</button>
    {error!=null&&<CmsState error={error}/>}
    {locked&&<p role="alert" className="cms-notice">نتیجه یا نسخه تغییر کرده است. قبل از اقدام مجدد، وضعیت و تاریخچه را از سرور دریافت کنید.</p>}
    {saved&&<p role="status" className="cms-success">نسخهٔ جدید محدودیت‌ها ثبت شد.</p>}
    {loading&&<CmsState loading/>}
    {base&&<section className="card stack" aria-label="محدودیت‌های فعلی"><h2>مقادیر فعلی سرور</h2><p>نسخهٔ {faNumber(base.data.version)}</p><LimitValues value={base.data.limits}/></section>}
    {base&&limits&&editable&&<form className="card stack" onSubmit={save} aria-busy={busy}>
      <h2>تغییر نسخه‌دار محدودیت‌ها</h2>
      <fieldset className="cms-fieldset" disabled={busy||loading||locked}>
        {keys.map(k=><label key={k}>{labels[k]}<input type="number" dir="ltr" min={1} max={base.data.ceilings[k]} step={1} required value={Number.isFinite(limits[k])?limits[k]:""} onChange={e=>{setLimits({...limits,[k]:e.target.valueAsNumber});setRestore(undefined);edited();}}/>
          <small>سقف سخت و پیش‌فرض: {faNumber(base.data.ceilings[k])}</small></label>)}
        {restore!==undefined&&<p>بازگردانی نسخهٔ {faNumber(restore)} با ثبت نسخهٔ تازه.</p>}
        <label>دلیل تغییر<select required value={reason} onChange={e=>{setReason(e.target.value);edited();}}><option value="">انتخاب دلیل</option>{base.data.reason_codes.map(r=><option key={r} value={r}>{reviewReasonLabels[r]||r}</option>)}</select></label>
        <button type="button" className="button secondary" disabled={!valid} onClick={()=>void checkImpact()}>پیش‌نمایش محدودیت‌ها</button>
        {preview?.key===key&&<div className="cms-notice stack" aria-label="پیش‌نمایش محدودیت‌ها"><h3>مقادیر فعلی</h3><LimitValues value={preview.data.current}/><h3>مقادیر پیشنهادی</h3><LimitValues value={preview.data.proposed}/><p>فایل‌ها و کارهای پذیرفته‌شده بدون تغییر می‌مانند.</p></div>}
        <label>روش تأیید<select value={method} onChange={e=>{setMethod(e.target.value);setToken("");}}><option value="totp">کد برنامهٔ احراز هویت</option><option value="recovery">کد بازیابی یک‌بارمصرف</option></select></label>
        <label>کد تأیید<input dir="ltr" autoComplete="one-time-code" value={token} onChange={e=>setToken(e.target.value)} required maxLength={128}/></label>
        <button className="button primary" disabled={!valid||preview?.key!==key||!token.trim()}>ثبت نسخهٔ جدید با MFA</button>
      </fieldset>
    </form>}
    {base&&<section className="card stack"><h2>تاریخچهٔ تغییرات محدودیت‌ها</h2>
      {editable&&differs(base.data.limits,base.data.ceilings)&&<button type="button" className="button secondary" disabled={busy||loading||locked} onClick={()=>selectHistory(0,base.data.ceilings)}>بازگردانی مقدار پیش‌فرض</button>}
      {base.data.history.results.length===0?<p>تغییری ثبت نشده است.</p>:<ul className="stack">{base.data.history.results.map(row=><li key={row.version}><p>نسخهٔ {faNumber(row.version)}</p><LimitValues value={row.limits}/><p>{reviewReasonLabels[row.reason]||row.reason} · {cmsDate(row.created_at)}{row.restores_version!==null&&" · بازگردانی نسخهٔ "+faNumber(row.restores_version)}</p>
      {editable&&row.version<base.data.version&&differs(row.limits,base.data.limits)&&<button type="button" className="button secondary" disabled={busy||loading||locked} onClick={()=>selectHistory(row.version,row.limits)}>انتخاب این مقدار برای بازگردانی</button>}</li>)}</ul>}
      <nav className="cms-pagination" aria-label="صفحه‌بندی تاریخچه محدودیت‌ها">
        {base.data.history.page>1&&<button type="button" className="button secondary" disabled={busy||loading} onClick={()=>reload(base.data.history.page-1)}>صفحهٔ قبل</button>}
        <span>صفحهٔ {faNumber(base.data.history.page)}</span>
        {base.data.history.page*base.data.history.page_size<base.data.history.count&&<button type="button" className="button secondary" disabled={busy||loading} onClick={()=>reload(base.data.history.page+1)}>صفحهٔ بعد</button>}
      </nav>
    </section>}
  </div>;
}
