"use client";

import {useEffect,useRef,useState} from "react";
import {cms,CmsError,reviewReasonLabels,cmsDate} from "@/lib/cms";
import {CmsState,useCms} from "@/components/cms/CmsShell";
import {faNumber} from "@/lib/fa";

type History={version:number;previous_days:number|null;days:number|null;reason:string;restores_version:number|null;created_at:string};
type Policy={days:number|null;version:number;min_days:number;max_days:number;warning_hours:number;reason_codes:string[];
  history:{count:number;page:number;page_size:number;results:History[]}};
type Counts={active:number;overdue:number;due_soon:number;on_track:number;unknown:number;disabled:number};
type Preview={current_version:number;as_of:string;current:Counts;proposed:Counts;scientific_policy_changed:false;public_write:false};
const endpoint="/reviews/deadline-policy/";
const labels:Record<keyof Counts,string>={active:"پیشنهادهای در انتظار",overdue:"گذشته از مهلت",due_soon:"نزدیک مهلت",on_track:"در مهلت",unknown:"زمان ارسال نامشخص",disabled:"هشدار غیرفعال"};
const valueLabel=(days:number|null)=>days===null?"غیرفعال":faNumber(days)+" روز";

export default function ReviewDeadlinePolicyPage(){
  const {me,can,setDirty,leave}=useCms();
  const allowed=can("cms_owner"),editable=allowed&&can("cms_settings_edit");
  const [base,setBase]=useState<{data:Policy;etag:string|null}>();
  const [enabled,setEnabled]=useState(false),[days,setDays]=useState("");
  const [reason,setReason]=useState(""),[restore,setRestore]=useState<number>();
  const [method,setMethod]=useState("totp"),[token,setToken]=useState("");
  const [preview,setPreview]=useState<{key:string;data:Preview}>();
  const [busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[dirty,setFormDirty]=useState(false);
  const [error,setError]=useState<unknown>(),[locked,setLocked]=useState(false),[saved,setSaved]=useState(false);
  const [request,setRequest]=useState({page:1,serial:0});
  const busyRef=useRef(false);
  const numeric=/^[0-9]+$/.test(days)?Number(days):NaN;
  const next=enabled?numeric:null;
  const body={days:next,reason,expected_version:base?.data.version,...(restore===undefined?{}:{restores_version:restore})};
  const key=JSON.stringify([base?.etag,body]);
  const valid=!!base?.etag&&(!enabled||(Number.isInteger(numeric)&&numeric>=base.data.min_days&&numeric<=base.data.max_days))
    &&next!==base.data.days&&base.data.reason_codes.includes(reason);
  useEffect(()=>{setDirty(dirty||busy);return()=>setDirty(false);},[dirty,busy,setDirty]);
  useEffect(()=>{
    if(!allowed)return;
    let active=true;setLoading(true);setError(undefined);setPreview(undefined);
    void cms<Policy>(endpoint+"?page="+request.page).then(snapshot=>{
      if(!active)return;
      setBase(snapshot);setEnabled(snapshot.data.days!==null);setDays(snapshot.data.days===null?"":String(snapshot.data.days));
      setReason("");setRestore(undefined);setToken("");setMethod("totp");setFormDirty(false);setLocked(false);
    }).catch(e=>{if(active)setError(e);}).finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[allowed,request]);
  const edited=()=>{setPreview(undefined);setSaved(false);setFormDirty(true);};
  const reload=(page=1)=>leave(()=>{setSaved(false);setRequest(r=>({page,serial:r.serial+1}));});
  function selectHistory(version:number,value:number|null){
    setEnabled(value!==null);setDays(value===null?"":String(value));setRestore(version);
    setReason("");setToken("");edited();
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
      await cms("/auth/step-up/",{method:"POST",body:JSON.stringify({method,token,action:"review_deadline_policy",target_id:1,payload:body})},me.user.id);
      await cms(endpoint,{method:"POST",headers:{"If-Match":base.etag},body:JSON.stringify(body)},me.user.id);
      posted=true;
      const snapshot=await cms<Policy>(endpoint+"?page=1");
      setBase(snapshot);setEnabled(snapshot.data.days!==null);setDays(snapshot.data.days===null?"":String(snapshot.data.days));
      setReason("");setRestore(undefined);setPreview(undefined);setFormDirty(false);setSaved(true);
    }catch(e){
      setError(e);
      if(posted||(e instanceof CmsError&&(e.code==="UNKNOWN_OUTCOME"||[409,412].includes(e.status)||e.status>=500)))setLocked(true);
    }finally{setToken("");busyRef.current=false;setBusy(false);}
  }
  if(!allowed)return <CmsState error={new CmsError(403,"PERMISSION_DENIED","")}/>;
  return <div className="stack" dir="rtl">
    <a className="cms-link" href="/admin-console/settings">بازگشت به تنظیمات</a>
    <div className="cms-title"><h1>مهلت و هشدار بررسی پیشنهادها</h1>
      <p className="muted">فقط زمان‌بندی اداری صف بررسی. زمان ارسال واقعی پیشنهاد مبدأ مهلت است؛ پایان مهلت باعث تأیید، رد یا انتشار علمی نمی‌شود.</p></div>
    <button className="button secondary" type="button" disabled={busy||loading} onClick={()=>reload()}>دریافت دوبارهٔ سیاست و تاریخچه</button>
    {error!=null&&<CmsState error={error}/>}
    {locked&&<p role="alert" className="cms-notice">نتیجه یا نسخه تغییر کرده است. قبل از اقدام مجدد، وضعیت و تاریخچه را از سرور دریافت کنید.</p>}
    {saved&&<p role="status" className="cms-success">نسخهٔ جدید سیاست ثبت شد.</p>}
    {loading&&<CmsState loading/>}
    {base&&<section className="card stack"><h2>سیاست فعلی سرور</h2>
      <p>مهلت: <strong>{valueLabel(base.data.days)}</strong>؛ نسخهٔ {faNumber(base.data.version)}</p>
      <p>مقدار پیش‌فرض: غیرفعال. هشدار نزدیک مهلت: {faNumber(base.data.warning_hours)} ساعت مانده به پایان.</p>
      <p className="muted">هر تغییر فوراً روی هشدارهای پیشنهادهای در انتظار اعمال می‌شود، اما نسخهٔ سیاست بازبینی علمی ثابت می‌ماند.</p>
    </section>}
    {base&&editable&&<form className="card stack" onSubmit={save} aria-busy={busy}>
      <h2>تغییر نسخه‌دار مهلت</h2>
      <fieldset className="cms-fieldset" disabled={busy||loading||locked}>
        <label>وضعیت هشدار<select value={enabled?"enabled":"disabled"} onChange={e=>{setEnabled(e.target.value==="enabled");setRestore(undefined);edited();}}><option value="disabled">غیرفعال</option><option value="enabled">فعال</option></select></label>
        {enabled&&<label>مهلت (روز)<input type="number" dir="ltr" min={base.data.min_days} max={base.data.max_days} step={1} required value={days}
          onChange={e=>{setDays(e.target.value);setRestore(undefined);edited();}}/></label>}
        {restore!==undefined&&<p>بازگردانی مقدار نسخهٔ {faNumber(restore)} با ثبت نسخهٔ تازه.</p>}
        <label>دلیل تغییر<select required value={reason} onChange={e=>{setReason(e.target.value);edited();}}><option value="">انتخاب دلیل</option>{base.data.reason_codes.map(r=><option key={r} value={r}>{reviewReasonLabels[r]||r}</option>)}</select></label>
        <button type="button" className="button secondary" disabled={!valid} onClick={()=>void checkImpact()}>پیش‌نمایش اثر روی صف</button>
        {preview?.key===key&&<div className="cms-notice stack" aria-label="پیش‌نمایش اثر مهلت">
          <p>زمان محاسبه: <time dateTime={preview.data.as_of}>{cmsDate(preview.data.as_of)}</time></p>
          <div className="cms-table-wrap" role="region" aria-label="مقایسه اثر مهلت" tabIndex={0}><table className="cms-table"><thead><tr><th>شاخص</th><th>فعلی</th><th>پیشنهادی</th></tr></thead><tbody>
            {(Object.keys(labels) as (keyof Counts)[]).map(k=><tr key={k}><th scope="row">{labels[k]}</th><td>{faNumber(preview.data.current[k])}</td><td>{faNumber(preview.data.proposed[k])}</td></tr>)}
          </tbody></table></div><p>هیچ تصمیم علمی یا محتوای عمومی تغییر نمی‌کند.</p>
        </div>}
        <label>روش تأیید<select value={method} onChange={e=>{setMethod(e.target.value);setToken("");}}><option value="totp">کد برنامهٔ احراز هویت</option><option value="recovery">کد بازیابی یک‌بارمصرف</option></select></label>
        <label>کد تأیید<input dir="ltr" autoComplete="one-time-code" value={token} onChange={e=>setToken(e.target.value)} required maxLength={128}/></label>
        <button className="button primary" disabled={!valid||preview?.key!==key||!token.trim()}>ثبت نسخهٔ جدید با MFA</button>
      </fieldset>
    </form>}
    {base&&<section className="card stack"><h2>تاریخچهٔ تغییرات مهلت</h2>
      {editable&&base.data.days!==null&&<button type="button" className="button secondary" disabled={busy||loading||locked} onClick={()=>selectHistory(0,null)}>بازگردانی مقدار پیش‌فرض</button>}
      {base.data.history.results.length===0?<p>تغییری ثبت نشده است.</p>:<ul className="stack">{base.data.history.results.map(row=><li key={row.version}>
        <p>نسخهٔ {faNumber(row.version)}: {valueLabel(row.previous_days)} ← {valueLabel(row.days)}</p>
        <p>{reviewReasonLabels[row.reason]||row.reason} · {cmsDate(row.created_at)}{row.restores_version!==null&&" · بازگردانی نسخهٔ "+faNumber(row.restores_version)}</p>
        {editable&&row.version<base.data.version&&row.days!==base.data.days&&<button type="button" className="button secondary" disabled={busy||loading||locked} onClick={()=>selectHistory(row.version,row.days)}>انتخاب این مقدار برای بازگردانی</button>}
      </li>)}</ul>}
      <nav className="cms-pagination" aria-label="صفحه‌بندی تاریخچه مهلت">
        {base.data.history.page>1&&<button type="button" className="button secondary" disabled={busy||loading} onClick={()=>reload(base.data.history.page-1)}>صفحهٔ قبل</button>}
        <span>صفحهٔ {faNumber(base.data.history.page)}</span>
        {base.data.history.page*base.data.history.page_size<base.data.history.count&&<button type="button" className="button secondary" disabled={busy||loading} onClick={()=>reload(base.data.history.page+1)}>صفحهٔ بعد</button>}
      </nav>
    </section>}
  </div>;
}
