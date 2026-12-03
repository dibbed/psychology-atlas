"use client";

import {useCallback,useEffect,useRef,useState,type FormEvent} from "react";
import {cms,CmsError,cmsDate} from "@/lib/cms";
import {type AdminJob} from "@/lib/cmsJobs";
import {CmsState} from "./CmsShell";
import {usePrivateCms} from "./CmsJobsShared";
import {faNumber} from "@/lib/fa";

type HoldItem={
  id:string;
  status:"active"|"released";
  hold_scope:string;
  case_ref_digest:string;
  placed_at:string;
  released_at:string|null;
};
type HoldState={
  subject_id:number;
  active_hold:HoldItem|null;
  erased:boolean;
  suppression:{
    receipt_id:string;
    erased_username:string;
    suppress_until:string;
    active:boolean;
    reconcile_count:number;
    last_reconciled_at:string|null;
  }|null;
  history:{count:number;results:HoldItem[]};
};
type ErasePreview={
  enabled:boolean;
  subject_id:number;
  username:string;
  is_active:boolean;
  is_staff:boolean;
  is_superuser:boolean;
  legal_hold_active:boolean;
  active_hold:HoldItem|null;
  erased:boolean;
  suppression:HoldState["suppression"];
  protected_reason:string;
  retention:{note_retention_days:number;activity_retention_days:number;erased_suppression_days:number};
  will_delete:Record<string,number>;
  will_preserve:Record<string,number>;
  deleted_total_estimate:number;
  preserved_total_estimate:number;
};

const holdScopeLabels:Record<string,string>={
  legal_preservation:"نگه‌داری قانونی / پروندهٔ حقوقی",
  security_investigation:"بررسی حادثهٔ امنیتی",
  dispute_resolution:"رسیدگی به اختلاف یا اعتراض رسمی",
};
const protectedLabels:Record<string,string>={
  PRIVACY_ALREADY_ERASED:"این حساب قبلاً پاک‌سازی و سرکوب شده است.",
  PRIVACY_ERASE_FORBIDDEN:"پاک‌سازی حساب شخصی خود اپراتور مجاز نیست.",
  PRIVILEGED_ACCOUNT_PROTECTED:"حساب‌های مدیریتی/پرسنلی فعال تا سلب نقش قابل پاک‌سازی نیستند.",
  PRIVACY_LEGAL_HOLD_ACTIVE:"نگه‌داری قانونی فعال مانع پاک‌سازی است تا پیش از رفع رسمی آن.",
};
const errMsg=(e:unknown)=>e instanceof CmsError?e.message:"درخواست نگه‌داری یا پاک‌سازی انجام نشد.";

export default function PrivacyEraseAction({userId,onDirty}:{userId:number;onDirty:(dirty:boolean)=>void}){
  const {me,can,request,current}=usePrivateCms();
  const allowed=can("cms_user_view")&&can("cms_privacy_erase");

  const [preview,setPreview]=useState<ErasePreview>();
  const [holdState,setHoldState]=useState<HoldState>();
  const [loading,setLoading]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  const [holdScope,setHoldScope]=useState("legal_preservation");
  const [holdCaseRef,setHoldCaseRef]=useState("");
  const [holdMethod,setHoldMethod]=useState("totp");
  const [holdToken,setHoldToken]=useState("");

  const [eraseCaseRef,setEraseCaseRef]=useState("");
  const [eraseAck,setEraseAck]=useState(false);
  const [eraseMethod,setEraseMethod]=useState("totp");
  const [eraseToken,setEraseToken]=useState("");
  const [eraseJob,setEraseJob]=useState<AdminJob>();

  const lock=useRef(false);

  const loadAll=useCallback(async()=>{
    if(!allowed)return;
    setLoading(true);
    setError("");
    try{
      const [pRes,hRes]=await Promise.all([
        request<ErasePreview>(`/users/${userId}/privacy/erase/`),
        request<HoldState>(`/users/${userId}/privacy/legal-hold/`),
      ]);
      if(!current())return;
      setPreview(pRes.data);
      setHoldState(hRes.data);
    }catch(e){
      if(current())setError(errMsg(e));
    }finally{
      if(current())setLoading(false);
    }
  },[allowed,userId,request,current]);

  useEffect(()=>{void loadAll();},[loadAll]);

  useEffect(()=>{
    onDirty(busy||!!holdToken.trim()||!!eraseToken.trim()||eraseAck);
    return()=>onDirty(false);
  },[busy,holdToken,eraseToken,eraseAck,onDirty]);

  if(!allowed)return null;

  const submitHold=async(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    if(lock.current||!me)return;
    lock.current=true;setBusy(true);setError("");setNotice("");
    try{
      const activeHold=holdState?.active_hold;
      const body=activeHold
        ?{action:"release",hold_id:activeHold.id,case_ref:holdCaseRef.trim(),request_key:crypto.randomUUID()}
        :{action:"place",hold_scope:holdScope,case_ref:holdCaseRef.trim(),request_key:crypto.randomUUID()};
      await cms("/auth/step-up/",{
        method:"POST",
        body:JSON.stringify({action:"privacy_legal_hold",target_id:userId,method:holdMethod,token:holdToken.trim(),payload:body}),
      },me.user.id);
      const res=await request<HoldState>(`/users/${userId}/privacy/legal-hold/`,{method:"POST",body:JSON.stringify(body)});
      if(!current())return;
      setHoldState(res.data);
      setHoldToken("");setHoldCaseRef("");
      setNotice(activeHold?"نگه‌داری قانونی با ثبت حسابرسی رفع شد.":"نگه‌داری قانونی با تأیید دومرحله‌ای ثبت شد.");
      await loadAll();
    }catch(e){
      if(current()){setError(errMsg(e));setHoldToken("");}
    }finally{
      lock.current=false;if(current())setBusy(false);
    }
  };

  const submitErase=async(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    if(lock.current||!me||!preview||!preview.enabled||preview.protected_reason)return;
    lock.current=true;setBusy(true);setError("");setNotice("");
    try{
      const body={purpose:"DATA_SUBJECT_ERASURE",case_ref:eraseCaseRef.trim(),request_key:crypto.randomUUID()};
      await cms("/auth/step-up/",{
        method:"POST",
        body:JSON.stringify({action:"privacy_erase",target_id:userId,method:eraseMethod,token:eraseToken.trim(),payload:body}),
      },me.user.id);
      const res=await request<{job:AdminJob}>(`/users/${userId}/privacy/erase/`,{method:"POST",body:JSON.stringify(body)});
      if(!current())return;
      setEraseJob(res.data.job);
      setEraseToken("");setEraseAck(false);setEraseCaseRef("");
      setNotice("درخواست پاک‌سازی در صف کارگر کنترل‌شده ثبت شد.");
      await loadAll();
    }catch(e){
      if(current()){setError(errMsg(e));setEraseToken("");}
    }finally{
      lock.current=false;if(current())setBusy(false);
    }
  };

  return <section className="card stack" aria-label="نگه‌داری قانونی و پاک‌سازی کنترل‌شده">
    <div className="cms-actions">
      <h2>نگه‌داری قانونی (Legal Hold) و پاک‌سازی حساب</h2>
      <button type="button" className="button secondary" disabled={loading||busy} onClick={()=>void loadAll()}>
        {loading?"در حال بررسی…":"بازخوانی وضعیت پاک‌سازی"}
      </button>
    </div>

    {error&&<p role="alert">{error}</p>}
    {notice&&<p role="status" className="cms-notice">{notice}</p>}
    {loading&&!preview&&<CmsState loading/>}

    {holdState&&<div className="card stack" aria-label="وضعیت نگه‌داری قانونی">
      <h3>وضعیت نگه‌داری قانونی</h3>
      {holdState.active_hold?(
        <p className="cms-notice">
          <strong>نگه‌داری قانونی فعال:</strong> {holdScopeLabels[holdState.active_hold.hold_scope]??holdState.active_hold.hold_scope} ·
          ثبت‌شده در {cmsDate(holdState.active_hold.placed_at)} ·
          شناسهٔ هضم پرونده: <code dir="ltr">{holdState.active_hold.case_ref_digest.slice(0,16)}…</code>
        </p>
      ):<p>در حال حاضر نگه‌داری قانونی فعالی برای این کاربر ثبت نشده است.</p>}

      {!holdState.erased&&<form className="stack" onSubmit={submitHold}>
        <fieldset className="cms-fieldset stack" disabled={busy}>
          {!holdState.active_hold&&<label>علت نگه‌داری قانونی
            <select value={holdScope} onChange={e=>setHoldScope(e.target.value)}>
              {Object.entries(holdScopeLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}
            </select>
          </label>}
          <label>شناسهٔ UUID پرونده یا دستور حقوقی
            <input dir="ltr" required maxLength={36} value={holdCaseRef}
              pattern="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
              onChange={e=>setHoldCaseRef(e.target.value)}/>
          </label>
          <label>روش تأیید MFA
            <select value={holdMethod} onChange={e=>setHoldMethod(e.target.value)}>
              <option value="totp">TOTP</option>
              <option value="recovery">کد بازیابی یک‌بارمصرف</option>
            </select>
          </label>
          <label>کد MFA
            <input type="password" autoComplete="one-time-code" maxLength={32} value={holdToken} onChange={e=>setHoldToken(e.target.value)} required/>
          </label>
          <button type="submit" className="button secondary" disabled={busy||!holdCaseRef.trim()||!holdToken.trim()}>
            {holdState.active_hold?"رفع نگه‌داری قانونی با MFA":"ثبت نگه‌داری قانونی با MFA"}
          </button>
        </fieldset>
      </form>}

      {holdState.history.count>0&&<details>
        <summary>سابقهٔ نگه‌داری قانونی ({faNumber(holdState.history.count)})</summary>
        <ul>{holdState.history.results.map(item=><li key={item.id}>
          {item.status==="active"?"فعال":"رفع‌شده"} · {holdScopeLabels[item.hold_scope]??item.hold_scope} · {cmsDate(item.placed_at)}
        </li>)}</ul>
      </details>}
    </div>}

    {preview&&<div className="card stack" aria-label="پیش‌نمایش وابستگی و پاک‌سازی">
      <h3>پیش‌نمایش اثر پاک‌سازی و سرکوب بازیابی</h3>
      <p className="cms-notice">
        {preview.enabled
          ?"پاک‌سازی در تنظیمات سیستم فعال است؛ اجرا همچنان نیازمند عدم وجود Legal Hold و تأیید MFA خواهد بود."
          :"پاک‌سازی دائمی در سطح تنظیمات سیستم غیرفعال (fail-closed؛ در انتظار تأیید G06) است. می‌توانید پیش‌نمایش و Legal Hold را بررسی کنید."}
      </p>
      {preview.protected_reason&&<p role="status"><strong>وضعیت حفاظتی:</strong> {protectedLabels[preview.protected_reason]??preview.protected_reason}</p>}
      {preview.suppression&&<p className="cms-notice">
        نام کاربری گمنام: <code dir="ltr">{preview.suppression.erased_username}</code> ·
        حداقل سرکوب بازیابی تا {cmsDate(preview.suppression.suppress_until)} ·
        تعداد بازنشانی بکاپ: {faNumber(preview.suppression.reconcile_count)}
      </p>}
      <p>پنجرهٔ سیاست نگهداری جاری: یادداشت {faNumber(preview.retention.note_retention_days)} روز · فعالیت {faNumber(preview.retention.activity_retention_days)} روز · سرکوب {faNumber(preview.retention.erased_suppression_days)} روز</p>
      <p>خلاصهٔ اثر واقعی: <strong>{faNumber(preview.deleted_total_estimate)}</strong> رکورد شخصی/نشست حذف و <strong>{faNumber(preview.preserved_total_estimate)}</strong> رکورد علمی/بازبینی/حاکمیت/حسابرسی بر هویت گمنام حفظ می‌شود.</p>
      <details>
        <summary>جزئیات جدول‌به‌جدول حذف در برابر حفظ نسب</summary>
        <div className="stack">
          <p><strong>رکوردهای شخصی و توکن‌های مشمول حذف:</strong> {Object.entries(preview.will_delete).filter(([,n])=>n>0).map(([k,n])=>`${k}: ${faNumber(n)}`).join(" | ")||"۰ مورد"}</p>
          <p><strong>رکوردهای تاریخچه و نسب حفظ‌شده:</strong> {Object.entries(preview.will_preserve).filter(([,n])=>n>0).map(([k,n])=>`${k}: ${faNumber(n)}`).join(" | ")||"۰ مورد"}</p>
        </div>
      </details>

      {!preview.erased&&<form className="stack" onSubmit={submitErase}>
        <fieldset className="cms-fieldset stack" disabled={busy||!preview.enabled||Boolean(preview.protected_reason)}>
          <label>شناسهٔ UUID درخواست پاک‌سازی (Data Subject Erasure)
            <input dir="ltr" required maxLength={36} value={eraseCaseRef}
              pattern="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
              onChange={e=>setEraseCaseRef(e.target.value)}/>
          </label>
          <label><input type="checkbox" checked={eraseAck} onChange={e=>setEraseAck(e.target.checked)}/>
            تأیید می‌کنم داده‌های شخصی حذف، هویت کاربر گمنام و سرکوب بازیابی بکاپ فعال شود و آثار علمی/حاکمیتی حفظ گردد.
          </label>
          <label>روش تأیید دومرحله‌ای
            <select value={eraseMethod} onChange={e=>setEraseMethod(e.target.value)}>
              <option value="totp">TOTP</option>
              <option value="recovery">کد بازیابی یک‌بارمصرف</option>
            </select>
          </label>
          <label>کد MFA پاک‌سازی
            <input type="password" autoComplete="one-time-code" maxLength={32} value={eraseToken} onChange={e=>setEraseToken(e.target.value)} required/>
          </label>
          <button type="submit" className="button primary" disabled={busy||!preview.enabled||Boolean(preview.protected_reason)||!eraseAck||!eraseCaseRef.trim()||!eraseToken.trim()}>
            ارسال درخواست پاک‌سازی کنترل‌شده به صف
          </button>
        </fieldset>
      </form>}

      {eraseJob&&<p role="status">شناسهٔ کار پاک‌سازی: <code dir="ltr">{eraseJob.id}</code> · وضعیت: {eraseJob.status}</p>}
    </div>}
  </section>;
}
