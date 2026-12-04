"use client";

import {useEffect,useState,type FormEvent} from "react";
import {cms,CmsError,cmsDate,type CmsPage} from "@/lib/cms";
import {CmsState,useCms} from "@/components/cms/CmsShell";
import {faNumber} from "@/lib/fa";

type Ceiling={min:number;max:number};
type ConsumerImpact={
  expired_notes:number;
  expired_activities:number;
  held_accounts:number;
  active_suppressions:number;
  next_suppression_until_preview:string;
};
type Revision={
  id:number;
  version:number;
  previous:{
    note_retention_days:number;
    activity_retention_days:number;
    erased_suppression_days:number;
  };
  note_retention_days:number;
  activity_retention_days:number;
  erased_suppression_days:number;
  restores_version:number|null;
  actor_id:number|null;
  actor_username:string;
  created_at:string;
};
type RetentionSnapshot={
  note_retention_days:number;
  activity_retention_days:number;
  erased_suppression_days:number;
  version:number;
  updated_at:string;
  ceilings:{
    note_retention_days:Ceiling;
    activity_retention_days:Ceiling;
    erased_suppression_days:Ceiling;
  };
  consumer_summary:ConsumerImpact;
  history:CmsPage<Revision>;
};
type PreviewResult={
  valid:boolean;
  version:number;
  changed:boolean;
  current:ConsumerImpact;
  proposed:ConsumerImpact;
};

const errMsg=(e:unknown)=>e instanceof CmsError?e.message:"عملیات نگهداری حریم خصوصی انجام نشد.";

export default function PrivacyRetentionSettingsPage(){
  const {me,can,setDirty,leave}=useCms();
  const allowed=can("cms_owner")&&can("cms_settings_edit");
  const [data,setData]=useState<RetentionSnapshot>();
  const [etag,setEtag]=useState("");
  const [loading,setLoading]=useState(false);
  const [busy,setBusy]=useState(false);
  const [reload,setReload]=useState(0);
  const [page,setPage]=useState(1);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  const [noteDays,setNoteDays]=useState("1095");
  const [activityDays,setActivityDays]=useState("1095");
  const [suppressionDays,setSuppressionDays]=useState("1825");
  const [reason,setReason]=useState("");
  const [restoresVersion,setRestoresVersion]=useState<number|null>(null);
  const [method,setMethod]=useState<"totp"|"recovery">("totp");
  const [token,setToken]=useState("");
  const [preview,setPreview]=useState<PreviewResult>();

  useEffect(()=>{
    setDirty(busy||!!reason.trim()||!!token.trim());
    return()=>setDirty(false);
  },[busy,reason,token,setDirty]);

  useEffect(()=>{
    if(!allowed)return;
    let active=true;
    setLoading(true);
    setError("");
    void cms<RetentionSnapshot>(`/settings/privacy-retention/?page=${page}&page_size=10`)
      .then(res=>{
        if(!active)return;
        setData(res.data);
        setEtag(res.etag||`"${res.data.version}"`);
        setNoteDays(String(res.data.note_retention_days));
        setActivityDays(String(res.data.activity_retention_days));
        setSuppressionDays(String(res.data.erased_suppression_days));
        setPreview(undefined);
      })
      .catch(e=>{if(active)setError(errMsg(e));})
      .finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[allowed,page,reload]);

  if(!allowed)return <CmsState empty="مدیریت دورهٔ نگهداری دادهٔ شخصی فقط برای مالک دارای مجوز تنظیمات قابل‌مشاهده است."/>;

  const parseDays=()=>({
    note_retention_days:Number(noteDays),
    activity_retention_days:Number(activityDays),
    erased_suppression_days:Number(suppressionDays),
  });

  const runPreview=async()=>{
    setBusy(true);setError("");setNotice("");
    try{
      const res=await cms<PreviewResult>("/settings/privacy-retention/preview/",{
        method:"POST",
        body:JSON.stringify(parseDays()),
      });
      setPreview(res.data);
    }catch(e){setError(errMsg(e));}
    finally{setBusy(false);}
  };

  const apply=async(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    if(!me||!data)return;
    setBusy(true);setError("");setNotice("");
    try{
      const body:{
        note_retention_days:number;
        activity_retention_days:number;
        erased_suppression_days:number;
        reason:string;
        restores_version?:number|null;
      }={
        ...parseDays(),
        reason:reason.trim(),
        ...(restoresVersion!==null?{restores_version:restoresVersion}:{}),
      };
      await cms("/auth/step-up/",{
        method:"POST",
        body:JSON.stringify({method,token:token.trim(),action:"privacy_retention",target_id:1,payload:body}),
      },me.user.id);
      const res=await cms<RetentionSnapshot>("/settings/privacy-retention/",{
        method:"POST",
        headers:{"If-Match":etag||`"${data.version}"`},
        body:JSON.stringify(body),
      },me.user.id);
      setData(res.data);
      setEtag(res.etag||`"${res.data.version}"`);
      setToken("");setReason("");setRestoresVersion(null);setPreview(undefined);
      setNotice("سیاست نگهداری حریم خصوصی با نسخهٔ تازه و کد تأیید دومرحله‌ای ذخیره شد.");
    }catch(e){setError(errMsg(e));}
    finally{setBusy(false);}
  };

  const prepareRestore=(note:number,activity:number,suppr:number,ver:number)=>{
    leave(()=>{
      setNoteDays(String(note));
      setActivityDays(String(activity));
      setSuppressionDays(String(suppr));
      setRestoresVersion(ver);
      setReason(`بازگشت به سیاست نسخهٔ ${ver}`);
      setPreview(undefined);
      setNotice(`مقادیر نسخهٔ ${ver} برای پیش‌نمایش و ثبت با MFA آماده شد.`);
    });
  };

  return <div className="stack" dir="rtl">
    <a className="cms-link" href="/admin-console/settings">بازگشت به کاتالوگ تنظیمات</a>
    <div className="cms-title">
      <p className="eyebrow">P14 · W14-02 | Privacy Retention &amp; Restore Suppression Policy</p>
      <h1>سیاست نگهداری دادهٔ شخصی و سرکوب بازیابی</h1>
      <p className="muted">این مقادیر بازهٔ نگهداری یادداشت‌ها، فعالیت مطالعه و حداقل پنجرهٔ سرکوب بازگشت حساب‌های پاک‌شده در بازیابی بکاپ را تنظیم می‌کنند و مستقیماً در عملیات پاک‌سازی و پیش‌نمایش مصرف می‌شوند.</p>
    </div>

    <button type="button" className="button secondary" disabled={loading||busy} onClick={()=>setReload(n=>n+1)}>
      {loading?"در حال دریافت…":"بازخوانی وضعیت واقعی"}
    </button>

    {error&&<p role="alert">{error}</p>}
    {notice&&<p role="status" className="cms-notice">{notice}</p>}
    {loading&&!data&&<CmsState loading/>}

    {data&&<>
      <section className="card stack" aria-label="وضعیت فعلی نگهداری دادهٔ شخصی">
        <h2>مقدار جاری (نسخهٔ {faNumber(data.version)})</h2>
        <p>نگهداری یادداشت‌ها: <strong>{faNumber(data.note_retention_days)} روز</strong> (مجاز: {faNumber(data.ceilings.note_retention_days.min)} تا {faNumber(data.ceilings.note_retention_days.max)})</p>
        <p>نگهداری فعالیت مطالعه: <strong>{faNumber(data.activity_retention_days)} روز</strong> (مجاز: {faNumber(data.ceilings.activity_retention_days.min)} تا {faNumber(data.ceilings.activity_retention_days.max)})</p>
        <p>پنجرهٔ سرکوب بازگشت در بازیابی: <strong>{faNumber(data.erased_suppression_days)} روز</strong> (مجاز: {faNumber(data.ceilings.erased_suppression_days.min)} تا {faNumber(data.ceilings.erased_suppression_days.max)})</p>
        <p className="muted">
          یادداشت‌های فراتر از پنجره (خارج از Legal Hold): {faNumber(data.consumer_summary.expired_notes)} |
          فعالیت‌های فراتر از پنجره: {faNumber(data.consumer_summary.expired_activities)} |
          حساب‌های دارای نگه‌داری قانونی فعال: {faNumber(data.consumer_summary.held_accounts)} |
          سرکوب‌های فعال بکاپ/بازیابی: {faNumber(data.consumer_summary.active_suppressions)}
        </p>
      </section>

      <form className="card stack" onSubmit={apply}>
        <h2>ویرایش کنترل‌شده با پیش‌نمایش و MFA</h2>
        {restoresVersion!==null&&<p className="cms-notice">در حال آماده‌سازی بازگشت به نسخهٔ {faNumber(restoresVersion)} <button type="button" className="button secondary" onClick={()=>setRestoresVersion(null)}>لغو بازگشت</button></p>}
        <fieldset className="cms-fieldset stack" disabled={busy}>
          <label>نگهداری یادداشت‌ها (روز)
            <input type="number" dir="ltr" min={data.ceilings.note_retention_days.min} max={data.ceilings.note_retention_days.max} value={noteDays} onChange={e=>setNoteDays(e.target.value)} required/>
          </label>
          <label>نگهداری فعالیت مطالعه (روز)
            <input type="number" dir="ltr" min={data.ceilings.activity_retention_days.min} max={data.ceilings.activity_retention_days.max} value={activityDays} onChange={e=>setActivityDays(e.target.value)} required/>
          </label>
          <label>حداقل پنجرهٔ سرکوب بازیابی پس از پاک‌سازی (روز)
            <input type="number" dir="ltr" min={data.ceilings.erased_suppression_days.min} max={data.ceilings.erased_suppression_days.max} value={suppressionDays} onChange={e=>setSuppressionDays(e.target.value)} required/>
          </label>
          <label>دلیل تغییر (اجباری)
            <input type="text" maxLength={160} value={reason} onChange={e=>setReason(e.target.value)} required placeholder="مثلاً هم‌ترازی با سیاست حقوقی تاییدشده"/>
          </label>
          <label>روش تأیید دومرحله‌ای
            <select value={method} onChange={e=>setMethod(e.target.value as "totp"|"recovery")}>
              <option value="totp">TOTP</option>
              <option value="recovery">کد بازیابی یک‌بارمصرف</option>
            </select>
          </label>
          <label>کد MFA
            <input type="password" autoComplete="one-time-code" maxLength={32} value={token} onChange={e=>setToken(e.target.value)} required/>
          </label>
          <div className="cms-actions">
            <button type="button" className="button secondary" disabled={busy} onClick={()=>void runPreview()}>پیش‌نمایش اثر بدون ذخیره</button>
            <button type="submit" className="button primary" disabled={busy||!reason.trim()||!token.trim()}>ثبت نسخهٔ تازه با MFA</button>
          </div>
        </fieldset>
      </form>

      {preview&&<section className="card stack" aria-label="نتیجهٔ پیش‌نمایش سیاست نگهداری">
        <h3>پیش‌نمایش اثر (بدون تغییر در پایگاه‌داده)</h3>
        <p>{preview.changed?"مقادیر پیشنهادی با نسخهٔ جاری تفاوت دارند.":"مقادیر با نسخهٔ جاری یکسان هستند."}</p>
        <p>یادداشت‌های فراتر از آستانه: فعلی {faNumber(preview.current.expired_notes)} ← پیشنهادی {faNumber(preview.proposed.expired_notes)}</p>
        <p>فعالیت‌های فراتر از آستانه: فعلی {faNumber(preview.current.expired_activities)} ← پیشنهادی {faNumber(preview.proposed.expired_activities)}</p>
        <p>افق سرکوب پیشنهادی از اکنون: <bdi dir="ltr">{cmsDate(preview.proposed.next_suppression_until_preview)}</bdi></p>
      </section>}

      <section className="card stack" aria-label="تاریخچهٔ نسخه‌های سیاست نگهداری">
        <h2>تاریخچهٔ تغییرها ({faNumber(data.history.count)})</h2>
        {data.version>0&&<button type="button" className="button secondary" onClick={()=>prepareRestore(1095,1095,1825,0)}>بازگردانی به مقادیر پایه (نسخهٔ ۰)</button>}
        {data.history.results.length===0?<CmsState empty="هنوز تغییری ثبت نشده است."/>:<ul className="stack">
          {data.history.results.map(rev=><li className="card stack" key={rev.id}>
            <p><strong>نسخهٔ {faNumber(rev.version)}</strong> · ثبت‌شده در {cmsDate(rev.created_at)} توسط <bdi>{rev.actor_username||"—"}</bdi>{rev.restores_version!==null?` (بازگشت از نسخهٔ ${faNumber(rev.restores_version)})`:""}</p>
            <p>یادداشت {faNumber(rev.previous.note_retention_days)} ← {faNumber(rev.note_retention_days)} روز | فعالیت {faNumber(rev.previous.activity_retention_days)} ← {faNumber(rev.activity_retention_days)} روز | سرکوب {faNumber(rev.previous.erased_suppression_days)} ← {faNumber(rev.erased_suppression_days)} روز</p>
            {rev.version!==data.version&&<button type="button" className="button secondary" onClick={()=>prepareRestore(rev.note_retention_days,rev.activity_retention_days,rev.erased_suppression_days,rev.version)}>انتخاب برای بازگشت به نسخهٔ {faNumber(rev.version)}</button>}
          </li>)}
        </ul>}
        {data.history.count>data.history.page_size&&<div className="cms-actions">
          <button type="button" className="button secondary" disabled={page<=1||loading} onClick={()=>setPage(p=>p-1)}>صفحهٔ قبل</button>
          <button type="button" className="button secondary" disabled={page*data.history.page_size>=data.history.count||loading} onClick={()=>setPage(p=>p+1)}>صفحهٔ بعد</button>
        </div>}
      </section>
    </>}
  </div>;
}
