"use client";

import {useEffect,useRef,useState} from "react";
import {cms,CmsError,reviewReasonLabels,cmsDate} from "@/lib/cms";
import {CmsState,useCms} from "@/components/cms/CmsShell";
import {Notice,NoticePresentation,noticeLabels} from "@/components/SystemNotice";
import {faNumber} from "@/lib/fa";

type History=Notice&{version:number;reason:string;restores_version:number|null;created_at:string};
type Policy=Notice&{version:number;max_message_length:number;reason_codes:string[];
  history:{count:number;page:number;page_size:number;results:History[]}};
type Preview={current_version:number;current:Notice;proposed:Notice;public_write:false;service_state_changed:false};
const endpoint="/settings/system-notice/";

export default function SystemNoticePage(){
  const {me,can,setDirty,leave}=useCms();
  const allowed=can("cms_owner"),editable=allowed&&can("cms_settings_edit");
  const [base,setBase]=useState<{data:Policy;etag:string|null}>();
  const [kind,setKind]=useState<Notice["kind"]>("none"),[message,setMessage]=useState("");
  const [reason,setReason]=useState(""),[restore,setRestore]=useState<number>();
  const [method,setMethod]=useState("totp"),[token,setToken]=useState("");
  const [preview,setPreview]=useState<{key:string;data:Preview}>();
  const [busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[dirty,setFormDirty]=useState(false);
  const [error,setError]=useState<unknown>(),[locked,setLocked]=useState(false),[saved,setSaved]=useState(false);
  const [request,setRequest]=useState({page:1,serial:0});
  const busyRef=useRef(false);
  const body={kind,message:kind==="none"?"":message,reason,expected_version:base?.data.version,
    ...(restore===undefined?{}:{restores_version:restore})};
  const key=JSON.stringify([base?.etag,body]);
  const valid=!!base?.etag&&(kind==="none"||(message.length>0&&message===message.trim()&&message.length<=base.data.max_message_length))
    &&(kind!==base.data.kind||body.message!==base.data.message)&&base.data.reason_codes.includes(reason);
  useEffect(()=>{setDirty(dirty||busy);return()=>setDirty(false);},[dirty,busy,setDirty]);
  useEffect(()=>{
    if(!allowed)return;
    let active=true;setLoading(true);setError(undefined);setPreview(undefined);
    void cms<Policy>(endpoint+"?page="+request.page).then(snapshot=>{
      if(!active)return;
      setBase(snapshot);setKind(snapshot.data.kind);setMessage(snapshot.data.message);
      setReason("");setRestore(undefined);setToken("");setFormDirty(false);setLocked(false);
    }).catch(e=>{if(active)setError(e);}).finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[allowed,request]);
  const edited=()=>{setPreview(undefined);setSaved(false);setFormDirty(true);};
  const reload=(page=1)=>leave(()=>{setSaved(false);setRequest(r=>({page,serial:r.serial+1}));});
  function selectHistory(version:number,value:Notice){
    setKind(value.kind);setMessage(value.message);setRestore(version);setReason("");setToken("");edited();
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
      await cms("/auth/step-up/",{method:"POST",body:JSON.stringify({method,token,action:"system_notice",target_id:1,payload:body})},me.user.id);
      await cms(endpoint,{method:"POST",headers:{"If-Match":base.etag},body:JSON.stringify(body)},me.user.id);
      posted=true;
      const snapshot=await cms<Policy>(endpoint+"?page=1");
      setBase(snapshot);setKind(snapshot.data.kind);setMessage(snapshot.data.message);
      setReason("");setRestore(undefined);setPreview(undefined);setFormDirty(false);setSaved(true);
    }catch(e){
      setError(e);
      if(posted||(e instanceof CmsError&&(e.code==="UNKNOWN_OUTCOME"||[409,412].includes(e.status)||e.status>=500)))setLocked(true);
    }finally{setToken("");busyRef.current=false;setBusy(false);}
  }
  if(!allowed)return <CmsState error={new CmsError(403,"PERMISSION_DENIED","")}/>;
  return <div className="stack" dir="rtl">
    <a className="cms-link" href="/admin-console/settings">بازگشت به تنظیمات</a>
    <div className="cms-title"><h1>اطلاعیه و پیام نگهداری عمومی</h1>
      <p className="muted">پیام برای همهٔ بازدیدکنندگان قابل مشاهده است. اطلاعات خصوصی یا رمز وارد نکنید. این تنظیم هیچ سرویس یا محتوای مرجعی را متوقف یا منتشر نمی‌کند.</p></div>
    <button className="button secondary" type="button" disabled={busy||loading} onClick={()=>reload()}>دریافت دوبارهٔ اطلاعیه و تاریخچه</button>
    {error!=null&&<CmsState error={error}/>}
    {locked&&<p role="alert" className="cms-notice">نتیجه یا نسخه تغییر کرده است. قبل از اقدام مجدد، وضعیت و تاریخچه را از سرور دریافت کنید.</p>}
    {saved&&<p role="status" className="cms-success">نسخهٔ جدید اطلاعیه ثبت شد.</p>}
    {loading&&<CmsState loading/>}
    {base&&<section className="card stack"><h2>اطلاعیهٔ فعلی سرور</h2>
      <p>{noticeLabels[base.data.kind]}؛ نسخهٔ {faNumber(base.data.version)}</p><NoticePresentation notice={base.data}/>
      <p className="muted">پیش‌فرض: غیرفعال. مصرف‌کننده: پوستهٔ عمومی اطلس در بازخوانی و پیمایش صفحه.</p>
    </section>}
    {base&&editable&&<form className="card stack" onSubmit={save} aria-busy={busy}>
      <h2>تغییر نسخه‌دار اطلاعیه</h2>
      <fieldset className="cms-fieldset" disabled={busy||loading||locked}>
        <label>نوع اطلاعیه<select value={kind} onChange={e=>{setKind(e.target.value as Notice["kind"]);setRestore(undefined);edited();}}>
          {Object.entries(noticeLabels).map(([v,label])=><option key={v} value={v}>{label}</option>)}</select></label>
        {kind!=="none"&&<label>متن عمومی<textarea required maxLength={base.data.max_message_length} value={message}
          onChange={e=>{setMessage(e.target.value);setRestore(undefined);edited();}}/></label>}
        {restore!==undefined&&<p>بازگردانی نسخهٔ {faNumber(restore)} با ثبت نسخهٔ تازه.</p>}
        <label>دلیل تغییر<select required value={reason} onChange={e=>{setReason(e.target.value);edited();}}><option value="">انتخاب دلیل</option>{base.data.reason_codes.map(r=><option key={r} value={r}>{reviewReasonLabels[r]||r}</option>)}</select></label>
        <button type="button" className="button secondary" disabled={!valid} onClick={()=>void checkImpact()}>پیش‌نمایش اطلاعیه</button>
        {preview?.key===key&&<div className="cms-notice stack" aria-label="پیش‌نمایش خصوصی اطلاعیه">
          <h3>نمایش فعلی</h3><p>{noticeLabels[preview.data.current.kind]}</p><NoticePresentation notice={preview.data.current}/>
          <h3>نمایش پیشنهادی</h3><p>{noticeLabels[preview.data.proposed.kind]}</p><NoticePresentation notice={preview.data.proposed}/>
          <p>تا ثبت با MFA، پیام عمومی تغییر نمی‌کند.</p>
        </div>}
        <label>روش تأیید<select value={method} onChange={e=>{setMethod(e.target.value);setToken("");}}><option value="totp">کد برنامهٔ احراز هویت</option><option value="recovery">کد بازیابی یک‌بارمصرف</option></select></label>
        <label>کد تأیید<input dir="ltr" autoComplete="one-time-code" value={token} onChange={e=>setToken(e.target.value)} required maxLength={128}/></label>
        <button className="button primary" disabled={!valid||preview?.key!==key||!token.trim()}>ثبت نسخهٔ جدید با MFA</button>
      </fieldset>
    </form>}
    {base&&<section className="card stack"><h2>تاریخچهٔ تغییرات اطلاعیه</h2>
      {editable&&base.data.kind!=="none"&&<button type="button" className="button secondary" disabled={busy||loading||locked} onClick={()=>selectHistory(0,{kind:"none",message:""})}>بازگردانی مقدار پیش‌فرض</button>}
      {base.data.history.results.length===0?<p>تغییری ثبت نشده است.</p>:<ul className="stack">{base.data.history.results.map(row=><li key={row.version}>
        <p>نسخهٔ {faNumber(row.version)}: {noticeLabels[row.kind]}</p><p style={{overflowWrap:"anywhere"}}>{row.message}</p>
        <p>{reviewReasonLabels[row.reason]||row.reason} · {cmsDate(row.created_at)}{row.restores_version!==null&&" · بازگردانی نسخهٔ "+faNumber(row.restores_version)}</p>
        {editable&&row.version<base.data.version&&(row.kind!==base.data.kind||row.message!==base.data.message)&&<button type="button" className="button secondary" disabled={busy||loading||locked} onClick={()=>selectHistory(row.version,row)}>انتخاب این مقدار برای بازگردانی</button>}
      </li>)}</ul>}
      <nav className="cms-pagination" aria-label="صفحه‌بندی تاریخچه اطلاعیه">
        {base.data.history.page>1&&<button type="button" className="button secondary" disabled={busy||loading} onClick={()=>reload(base.data.history.page-1)}>صفحهٔ قبل</button>}
        <span>صفحهٔ {faNumber(base.data.history.page)}</span>
        {base.data.history.page*base.data.history.page_size<base.data.history.count&&<button type="button" className="button secondary" disabled={busy||loading} onClick={()=>reload(base.data.history.page+1)}>صفحهٔ بعد</button>}
      </nav>
    </section>}
  </div>;
}
