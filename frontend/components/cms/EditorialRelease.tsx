"use client";

import {useEffect,useId,useState,type FormEvent} from "react";
import {CmsError} from "@/lib/cms";
import {usePrivateCms} from "./CmsJobsShared";

type Operation="approve"|"apply"|"revoke"|"withdraw"|"emergency_withdraw";
type Status={
  target:string;
  domain:"core"|"dsm"|"therapy"|"history"|"brain"|"assessment"|"learning";
  manifest_digest:string;
  actions:{kind:string;resource_id:string|number;revision_id:number|null;action:string;changed_public_fields:string[]}[];
  approval:{outcome:"approved"|"revoked";request_key:string;supersedes_receipt_id:number|null;withdrawal_reason:string;emergency:boolean}|null;
  receipt:{id:number;request_key:string;effects:{kind:string;canonical_id:number;action:string}[]}|null;
};

const labels:Record<Operation,string>={
  approve:"تأیید نهایی انتشار",apply:"اعمال انتشار",revoke:"لغو تأیید انتشار",
  withdraw:"توقف نمایش عمومی",emergency_withdraw:"توقف اضطراری نمایش عمومی",
};
const issues:Record<string,string>={
  LEARNING_ATTESTATIONS_REQUIRED:"گواهی مستقل منبع، علمی و حقوقی همراه با دامنهٔ آیتم لازم است.",
  LEARNING_CLAIM_EVIDENCE_REQUIRED:"همهٔ ادعاهای فعال باید استناد جاری و قابل بازبینی داشته باشند.",
  LEARNING_HISTORY_OR_PUBLIC:"برای حفظ تاریخچه، انتشار فقط برای هویت تازهٔ بدون سابقه مجاز است.",
  PUBLICATION_RIGHTS_REQUIRED:"مجوز معتبر نمایش عمومی برای مواد این نسخه را در بخش حقوق تکمیل کنید.",
  SCIENTIFIC_APPROVAL_REQUIRED:"بازبینی علمی و منبعِ همین نسخه باید تکمیل شود.",
  PUBLICATION_MANIFEST_STALE:"داده‌ها یا تصمیم‌های بازبینی تغییر کرده‌اند. پرونده و مانیفست تازه لازم است.",
  PUBLICATION_APPROVAL_STALE:"شواهد انتشار تغییر کرده‌اند. تأیید تازه لازم است.",
  TWO_PERSON_REQUIRED:"این عملیات به حساب مستقلی طبق سیاست بازبینی نیاز دارد.",
  DSM_SOURCE_MAPPING_REQUIRED:"برای هر کلید منبع DSM، بازبینی منبع باید ارجاع dsm-source:KEY را ثبت کند.",
  DSM_PUBLISHED_VERSION_IMMUTABLE:"برای اصلاح رکوردِ نسخهٔ منتشرشده، corpus جایگزین را آماده و بازبینی کنید.",
};

export default function EditorialRelease({planId,digest}:{planId:string;digest?:string}){
  const {request,current,can}=usePrivateCms();
  const methodId=useId();
  const path="/publication/plans/"+encodeURIComponent(planId)+"/release/";
  const [status,setStatus]=useState<Status>();
  const [operation,setOperation]=useState<Operation>();
  const [key,setKey]=useState("");
  const [reason,setReason]=useState("PUBLICATION_SAFETY");
  const [method,setMethod]=useState("totp");
  const [token,setToken]=useState("");
  const [retry,setRetry]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const canApprove=!!status&&can("cms_publication_approve_"+status.domain);
  const canApply=!!status&&can("cms_publication_apply_"+status.domain);
  const approved=status?.approval?.outcome==="approved";
  const canWithdraw=!!status&&can("cms_publication_withdraw_"+status.domain);
  const canEmergency=canWithdraw&&can("cms_owner")&&can("cms_emergency_withdraw");

  useEffect(()=>{
    let active=true;
    request<Status>(path).then(({data})=>{
      if(active&&current()&&(!digest||data.manifest_digest===digest))setStatus(data);
    }).catch(e=>{if(active&&current())setError(e instanceof CmsError?e.message:"خواندن وضعیت انتشار ممکن نشد.");});
    return ()=>{active=false;};
  },[path,digest,request,current]);

  async function submit(event:FormEvent){
    event.preventDefault();
    if(!status?.target||!operation||busy||(!retry&&!token.trim()))return;
    const action=operation;
    const isWithdrawal=action==="withdraw"||action==="emergency_withdraw";
    if(isWithdrawal&&!status.receipt)return;
    const body={request_key:key,manifest_digest:status.manifest_digest,target:status.target,
      ...(isWithdrawal?{receipt_id:status.receipt!.id,reason}: {})};
    setBusy(true);
    setError("");
    let sent=false;
    try{
      if(!retry)await request("/auth/step-up/",{method:"POST",body:JSON.stringify({
        action:"publication_"+action,target_id:planId,method,token:token.trim(),payload:body,
      })});
      if(!current())return;
      sent=true;
      await request(path+action+"/",{method:"POST",body:JSON.stringify(body)});
      if(!current())return;
      const {data}=await request<Status>(path);
      if(current()){setStatus(data);setOperation(undefined);setRetry(false);}
    }catch(e){
      if(!current())return;
      setRetry(sent&&(!(e instanceof CmsError)||e.code==="UNKNOWN_OUTCOME"||e.code==="NETWORK_ERROR"));
      setError(e instanceof CmsError?issues[e.code]??e.message:"وضعیت عملیات را با همین درخواست پیگیری کنید.");
    }finally{
      if(current()){setToken("");setBusy(false);}
    }
  }

  function select(action:Operation){
    setOperation(action);setKey(crypto.randomUUID());setRetry(false);setError("");setToken("");setReason("PUBLICATION_SAFETY");
  }

  return <section className="card stack" aria-label="انتشار نهایی محتوای نسخه‌مند">
    <h4>انتشار نهایی</h4>
    {status&&!status.target&&<p className="muted">مقصد انتشار برای این محیط تنظیم نشده است.</p>}
    {status?.target&&<>
      <p>مقصد <bdi>{status.target}</bdi></p>
      {!digest&&<>
        <p>اثرانگشت مانیفست <code dir="ltr" style={{overflowWrap:"anywhere"}}>{status.manifest_digest}</code></p>
        <ul>{status.actions.map(item=><li key={item.kind+':'+item.resource_id}>
          {status.domain==="learning"?<bdi>{item.kind} #{item.resource_id}</bdi>:<a href={`/admin-console/content/${item.kind}/${item.resource_id}`}><bdi>{item.kind}</bdi></a>}
          {item.revision_id!==null&&<>{" · "}نسخهٔ <bdi>{item.revision_id}</bdi></>}{" · "}
          <bdi>{item.action}</bdi>{" · "}<bdi>{item.changed_public_fields.join("، ")}</bdi>
        </li>)}</ul>
      </>}
      <p role="status">{status.approval?.outcome==="revoked"?"تأیید لغو شده":approved?"تأیید ثبت شده":"در انتظار تأیید"}</p>
      {status.receipt&&<p>رسید اعمال <bdi>{status.receipt.id}</bdi>، {status.receipt.effects.length.toLocaleString("fa-IR")} تغییر ثبت شده</p>}
      {status.approval?.supersedes_receipt_id!=null&&<p role="status">رسید جایگزین توقف نمایش عمومی: <bdi>{status.approval.request_key}</bdi> · دلیل <bdi>{status.approval.withdrawal_reason}</bdi></p>}
      <div className="cms-filters">
        {canApprove&&!status.receipt&&<button type="button" className="button secondary" disabled={busy||retry} onClick={()=>select("approve")}>{labels.approve}</button>}
        {canApply&&approved&&!status.receipt&&<button type="button" className="button secondary" disabled={busy||retry} onClick={()=>select("apply")}>{labels.apply}</button>}
        {canApprove&&approved&&<button type="button" className="button secondary" disabled={busy||retry} onClick={()=>select("revoke")}>{labels.revoke}</button>}
        {canWithdraw&&approved&&status.receipt&&<button type="button" className="button secondary" disabled={busy||retry} onClick={()=>select("withdraw")}>{labels.withdraw}</button>}
        {canEmergency&&approved&&status.receipt&&<button type="button" className="button secondary" disabled={busy||retry} onClick={()=>select("emergency_withdraw")}>{labels.emergency_withdraw}</button>}
      </div>
      {operation&&<form className="stack" onSubmit={submit}>
        <p>{labels[operation]} برای مقصد <bdi>{status.target}</bdi></p>
        {(operation==="withdraw"||operation==="emergency_withdraw")&&<><p>فقط انتشار همین رسید متوقف می‌شود؛ داده و تاریخچه حذف نمی‌شوند. بازگردانی نیازمند تصمیم و انتشار جدید است.</p><label>دلیل توقف نمایش<select disabled={busy||retry} value={reason} onChange={e=>setReason(e.target.value)}><option value="PUBLICATION_SAFETY">ریسک علمی یا ایمنی</option><option value="PUBLICATION_RIGHTS">ریسک حقوقی</option><option value="PUBLICATION_INTEGRITY">نقص یکپارچگی</option></select></label></>}
        {!retry&&<>
          <div><label htmlFor={methodId}>روش تأیید</label><select id={methodId} value={method} disabled={busy} onChange={e=>setMethod(e.target.value)}>
            <option value="totp">برنامهٔ رمزساز</option><option value="recovery">کد بازیابی یک‌بارمصرف</option>
          </select></div>
          <label>کد تأیید همین عملیات<input dir="ltr" type="password" autoComplete="one-time-code"
            value={token} disabled={busy} onChange={e=>setToken(e.target.value)} maxLength={32}/></label>
        </>}
        <button className="button primary" disabled={busy||!retry&&!token.trim()}>
          {retry?"پیگیری همان درخواست":"تأیید عملیات با MFA"}
        </button>
        {retry&&<button type="button" className="button secondary" disabled={busy} onClick={()=>void request<Status>(path)
          .then(({data})=>{
            if(!current())return;
            const recorded=operation==="apply"?data.receipt:data.approval;
            if(recorded?.request_key===key){
              setStatus(data);setOperation(undefined);setRetry(false);setError("");
            }else setError("برای این درخواست هنوز رسیدی پیدا نشد. همان درخواست را پیگیری کنید.");
          }).catch(()=>setError("خواندن وضعیت انتشار ممکن نشد."))}>بازخوانی رسید</button>}
      </form>}
    </>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
