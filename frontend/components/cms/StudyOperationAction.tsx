"use client";
import {useEffect,useRef,useState,type FormEvent} from "react";
import {CmsError} from "@/lib/cms";
import {mutationBlocked} from "@/lib/cmsJobs";
import {CmsState} from "./CmsShell";
import {usePrivateCms} from "./CmsJobsShared";

type Settings={study_timezone:string;default_daily_minutes:number;default_session_minutes:number;week_starts_on:number};
type Availability={weekday:number;available_minutes:number};
type Scope={target_type:string;target_slug:string;priority:number;include_practice:boolean;sort_order:number};
type Configuration=Settings|{availability:Availability[];scopes:Scope[]}|{progress_percent:number};
export type StudyOperation={kind:"plan"|"block"|"session"|"settings"|"disorder_progress"|"concept_progress"|"flashcard_srs"|"activity"|"quiz_attempt"|"case_attempt"|"feedback"|"disorder_bookmark"|"concept_bookmark"|"therapy_bookmark";eligible?:boolean;etag:string;actions:string[];configuration?:Configuration};
type Intent={kind:StudyOperation["kind"];target_id:number;action:string;etag:string;purpose:"SUPPORT_REQUEST";
  case_ref:string;reason:"STUDY_SUPPORT";request_key:string;scheduled_date?:string;configuration?:Settings|{availability:Availability[]}|{scopes:Scope[]}|{progress_percent:number}};
type Receipt={receipt_id:number;before_state?:Record<string,unknown>;after_state?:Record<string,unknown>};
const labels:Record<string,string>={pause:"توقف برنامه",resume:"ادامهٔ برنامهٔ متوقف",archive:"بایگانی برنامه",settings_update:"اصلاح تنظیمات مطالعه",availability:"اصلاح ظرفیت هفتگی",scopes:"اصلاح دامنهٔ برنامه",generate:"ساخت یا بازسازی زمان‌بندی برنامه",reschedule:"جابه‌جایی بلوک",skip:"ردکردن بلوک",unlock:"آزادکردن زمان بلوک",repair_stuck:"رفع وضعیت گیرکردهٔ بلوک",abandon:"رهاکردن نشست",reduce_progress:"کاهش پیشرفت ثبت‌شده",reset_srs:"بازنشانی مرور فاصله‌دار",invalidate:"بی‌اعتبارسازی جبرانی رکورد",remove_orphan:"حذف نشانک محتوای غیرفعال",repair_cursor:"ترمیم مرحلهٔ جاری پرونده"};

const receiptFields:Record<string,string>={
  status:"وضعیت",generation_version:"نسخهٔ زمان‌بندی",availability:"ظرفیت هفتگی",
  scope_count:"تعداد موضوع‌ها",scope_digest:"اثرانگشت دامنه",study_timezone:"منطقهٔ زمانی",
  default_daily_minutes:"دقیقهٔ روزانه",default_session_minutes:"دقیقهٔ نشست",week_starts_on:"آغاز هفته",
  scheduled_date:"روز بلوک",locked_by_user:"قفل کاربر",started_at:"زمان شروع",
  completed_at:"زمان تکمیل",abandoned_at:"زمان رهاسازی",progress_percent:"درصد پیشرفت",
  state:"وضعیت مرور",due_at:"زمان مرور بعدی",interval_days:"فاصلهٔ مرور",ease_factor:"ضریب سهولت",
  repetitions:"تکرارها",lapses:"لغزش‌ها",last_rating:"ارزیابی اخیر",last_reviewed_at:"آخرین مرور",
  eligible:"اعتبار شواهد",score:"امتیاز",max_score:"حداکثر امتیاز",revision_id:"شناسهٔ نسخه",
  state_version:"نسخهٔ وضعیت",current_step_id:"شناسهٔ مرحلهٔ جاری",quiz_id:"شناسهٔ آزمون",
  case_id:"شناسهٔ پرونده",disorder_id:"شناسهٔ اختلال",concept_id:"شناسهٔ مفهوم",therapy_id:"شناسهٔ درمان",
  created_at:"زمان ایجاد",removed:"حذف نشانک",
};
const receiptStatuses:Record<string,string>={active:"فعال",paused:"متوقف",archived:"بایگانی",draft:"پیش‌نویس",pending:"در انتظار",in_progress:"در حال انجام",skipped:"ردشده",completed:"تکمیل‌شده",abandoned:"رهاشده",new:"جدید",learning:"در حال یادگیری",review:"مرور",relearning:"یادگیری مجدد"};
function ReceiptValue({field,value}:{field:string;value:unknown}){
  if(value===null)return <>ثبت نشده</>;
  if(typeof value==="boolean")return <>{value?"بله":"خیر"}</>;
  if(typeof value==="number")return <>{value.toLocaleString("fa-IR")}</>;
  if(field==="availability"&&Array.isArray(value)){
    const days=["دوشنبه","سه‌شنبه","چهارشنبه","پنج‌شنبه","جمعه","شنبه","یکشنبه"];
    return <ul>{value.slice(0,7).map((row,i)=>typeof row==="object"&&row!==null&&Number.isInteger(row.weekday)&&row.weekday>=0&&row.weekday<7&&Number.isInteger(row.available_minutes)?<li key={i}>{days[row.weekday]}: {row.available_minutes.toLocaleString("fa-IR")} دقیقه</li>:null)}</ul>;
  }
  if(typeof value==="string")return <bdi style={{overflowWrap:"anywhere"}}>{receiptStatuses[value]??value.slice(0,128)}</bdi>;
  return <>نامشخص</>;
}
function ReceiptChanges({receipt}:{receipt:Receipt}){
  if(!receipt.before_state||!receipt.after_state)return null;
  const before=receipt.before_state,after=receipt.after_state;
  const keys=Object.keys(receiptFields).filter(key=>Object.hasOwn(before,key)||Object.hasOwn(after,key));
  if(!keys.length)return null;
  return <section className="card stack" aria-label="تغییر ثبت‌شده در رسید">
    <h4>وضعیت قبل و بعد در رسید</h4>
    <p className="muted">این مقادیر نتیجهٔ ثبت‌شدهٔ همین عملیات هستند، نه وضعیت لحظه‌ای حساب. برای بررسی تازه، اطلاعات کاربر را دوباره بخوانید.</p>
    <div className="cms-table-wrap" role="region" aria-label="جدول تغییرات رسید؛ پیمایش افقی" tabIndex={0}>
      <table className="cms-table"><thead><tr><th scope="col">مقدار</th><th scope="col">قبل</th><th scope="col">بعد</th></tr></thead>
      <tbody>{keys.map(key=><tr key={key}><th scope="row">{receiptFields[key]}</th>
        <td><ReceiptValue field={key} value={before[key]??null}/></td>
        <td><ReceiptValue field={key} value={after[key]??null}/></td></tr>)}</tbody></table>
    </div>
  </section>;
}

export default function StudyOperationAction({userId,targetId,operation,caseRef,onDirty}:{userId:number;targetId:number;
  operation:StudyOperation;caseRef:string;onDirty:(id:string,value:boolean)=>void}){
  const {can,request,current}=usePrivateCms();
  const [action,setAction]=useState(operation.actions[0]??""),[date,setDate]=useState("");
  const initial=operation.configuration;
  const previousPercent=initial&&"progress_percent" in initial?initial.progress_percent:0;
  const [percent,setPercent]=useState(0);
  const [settings,setSettings]=useState<Settings|undefined>(initial&&"study_timezone" in initial?initial:undefined);
  const [availability,setAvailability]=useState<Availability[]>(initial&&"availability" in initial?initial.availability:[]);
  const [scopes,setScopes]=useState<Scope[]>(initial&&"scopes" in initial?initial.scopes:[]);
  const [method,setMethod]=useState("totp"),[token,setToken]=useState(""),[ack,setAck]=useState(false);
  const [intent,setIntent]=useState<Intent>(),[receipt,setReceipt]=useState<Receipt>(),[error,setError]=useState<unknown>(),[busy,setBusy]=useState(false);
  const lock=useRef(false),id=operation.kind+"-"+targetId;
  const allowed=can("cms_user_view")&&can("cms_study_view")&&can("cms_study_correct");
  const replay=!!intent&&error instanceof CmsError&&error.code==="UNKNOWN_OUTCOME";
  const blocked=mutationBlocked(error)&&!replay;
  const configuration=action==="settings_update"?settings:action==="availability"?{availability}:action==="scopes"?{scopes}:action==="reduce_progress"?{progress_percent:percent}:undefined;
  // Reserve envelope space; only plan scopes have the larger bounded server budget.
  const configurationBudget=action==="scopes"?127*1024:6500;
  const oversized=configuration!==undefined&&new TextEncoder().encode(JSON.stringify(configuration)).length>configurationBudget;
  const configValid=action==="settings_update"?!!settings:action==="availability"?availability.length===7:action==="reduce_progress"?Number.isInteger(percent)&&percent>=0&&percent<previousPercent:true;
  const targetKinds:Record<string,string>={disorder:"اختلال",concept:"مفهوم",therapy:"درمان",theory:"نظریه",psychologist:"روان‌شناس",timeline_event:"رویداد تاریخی",quiz:"آزمون",clinical_case:"پرونده"};
  function updateScope(index:number,change:Partial<Scope>){setScopes(rows=>rows.map((row,i)=>i===index?{...row,...change}:row));}
  useEffect(()=>{onDirty(id,busy||!!token||!!intent&&!receipt);return()=>onDirty(id,false);},[id,busy,token,intent,receipt,onDirty]);
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(!allowed||busy||lock.current||receipt||blocked||!ack||!action||!configValid||oversized||!replay&&!token.trim())return;
    const body=intent??{kind:operation.kind,target_id:targetId,action,etag:operation.etag,purpose:"SUPPORT_REQUEST" as const,
      case_ref:caseRef,reason:"STUDY_SUPPORT" as const,request_key:crypto.randomUUID(),...(action==="reschedule"?{scheduled_date:date}:{}),...(configuration?{configuration}:{})};
    lock.current=true;setBusy(true);setError(undefined);setIntent(body);let submitted=false;
    try{
      if(!replay)await request("/auth/step-up/",{method:"POST",body:JSON.stringify({action:"study_correct",target_id:userId,payload:body,method,token:token.trim()})});
      if(!current())return;setToken("");submitted=true;
      const response=await request<Receipt>(`/users/${userId}/study/operate/`,{method:"POST",headers:{"If-Match":body.etag},body:JSON.stringify(body)});
      if(current())setReceipt(response.data);
    }catch(failure){if(current()){setError(failure);setToken("");if(!submitted)setIntent(undefined);}}
    finally{lock.current=false;if(current())setBusy(false);}
  }
  if(!allowed)return null;
  if(operation.eligible===false)return <p role="status">این رکورد تاریخی حفظ شده اما از شواهد مؤثر آموزشی کنار گذاشته شده است.</p>;
  if(!operation.actions.length)return null;
  return <section className="stack" aria-label={"اقدام پشتیبانی مطالعه "+targetId}><h3>اقدام کنترل‌شدهٔ مطالعه</h3>
    <p className="muted">فقط طبق درخواست ثبت‌شدهٔ همین کاربر اقدام کنید. این عمل امتیاز، تسلط یا تکمیل آموزشی ایجاد نمی‌کند. وضعیت نمایش‌داده‌شده متعلق به زمان خواندن است؛ بررسی نتیجه به خواندن تازه نیاز دارد.</p>
    {error!=null&&<CmsState error={error}/>}
    {blocked&&<p role="alert">پیش از اقدام تازه، نتیجه را پاک کرده و وضعیت جاری را با تأیید تازه بخوانید.</p>}
    {receipt?<><p role="status">اقدام ثبت شد؛ رسید {receipt.receipt_id.toLocaleString("fa-IR")}. برای عمل بعدی وضعیت جاری را دوباره بخوانید.</p><ReceiptChanges receipt={receipt}/></>:
      <form className="stack" onSubmit={submit}><fieldset className="cms-fieldset stack" disabled={busy||blocked}>
        <label>عملیات پشتیبانی مطالعه<select value={action} disabled={!!intent} onChange={event=>setAction(event.target.value)}>
          {operation.actions.map(value=><option key={value} value={value}>{labels[value]??value}</option>)}
        </select></label>
        {action==="archive"&&<p>برنامه از چرخهٔ فعال خارج می‌شود؛ سابقه و شواهد آموزشی حفظ می‌شوند.</p>}
        {action==="generate"&&<p>زمان‌بندی از تنظیمات جاری کاربر ساخته می‌شود؛ بلوک‌های قفل‌شده و سابقه حفظ می‌شوند.</p>}
        {action==="settings_update"&&settings&&<fieldset className="cms-fieldset stack" disabled={!!intent}><legend>تنظیمات همین حساب</legend>
          <label>منطقهٔ زمانی IANA<input dir="ltr" required value={settings.study_timezone} onChange={event=>setSettings({...settings,study_timezone:event.target.value})}/></label>
          <label>دقیقهٔ روزانه<input type="number" min={5} max={720} required value={settings.default_daily_minutes} onChange={event=>setSettings({...settings,default_daily_minutes:Number(event.target.value)})}/></label>
          <label>دقیقهٔ نشست<input type="number" min={5} max={240} required value={settings.default_session_minutes} onChange={event=>setSettings({...settings,default_session_minutes:Number(event.target.value)})}/></label>
          <label>آغاز هفته<select value={settings.week_starts_on} onChange={event=>setSettings({...settings,week_starts_on:Number(event.target.value)})}>{["دوشنبه","سه‌شنبه","چهارشنبه","پنج‌شنبه","جمعه","شنبه","یکشنبه"].map((day,index)=><option key={index} value={index}>{day}</option>)}</select></label>
        </fieldset>}
        {action==="availability"&&<fieldset className="cms-fieldset stack" disabled={!!intent}><legend>ظرفیت هفت روز (دقیقه)</legend>
          {availability.map((row,index)=><label key={row.weekday}>{["دوشنبه","سه‌شنبه","چهارشنبه","پنج‌شنبه","جمعه","شنبه","یکشنبه"][row.weekday]}<input type="number" min={0} max={1440} required value={row.available_minutes} onChange={event=>setAvailability(rows=>rows.map((item,i)=>i===index?{...item,available_minutes:Number(event.target.value)}:item))}/></label>)}
          <p>این تغییر برنامه را خودکار بازسازی نمی‌کند؛ بازسازی اقدام جداگانه است.</p>
        </fieldset>}
        {action==="scopes"&&<fieldset className="cms-fieldset stack" disabled={!!intent}><legend>موضوع‌های برنامه</legend>
          <p>شناسهٔ محتوای موجود (slug) را وارد کنید. حذف موضوع دارای سابقهٔ بلوک رد می‌شود.</p>
          {scopes.map((row,index)=><fieldset className="cms-fieldset stack" key={index}><legend>موضوع {(index+1).toLocaleString("fa-IR")}</legend>
            <label>نوع موضوع<select value={row.target_type} onChange={event=>updateScope(index,{target_type:event.target.value})}>{Object.entries(targetKinds).map(([key,title])=><option key={key} value={key}>{title}</option>)}</select></label>
            <label>شناسهٔ محتوا<input dir="ltr" required value={row.target_slug} maxLength={255} onChange={event=>updateScope(index,{target_slug:event.target.value})}/></label>
            <label>اولویت<input type="number" min={1} max={5} required value={row.priority} onChange={event=>updateScope(index,{priority:Number(event.target.value)})}/></label>
            <label>ترتیب<input type="number" min={0} max={1000000} required value={row.sort_order} onChange={event=>updateScope(index,{sort_order:Number(event.target.value)})}/></label>
            <label><input type="checkbox" checked={row.include_practice} onChange={event=>updateScope(index,{include_practice:event.target.checked})}/>شامل تمرین</label>
            <button type="button" className="button secondary" onClick={()=>setScopes(rows=>rows.filter((_,i)=>i!==index))}>حذف موضوع از درخواست</button>
          </fieldset>)}
          <button type="button" className="button secondary" disabled={scopes.length>=200} onClick={()=>setScopes(rows=>[...rows,{target_type:"disorder",target_slug:"",priority:3,include_practice:true,sort_order:rows.length}])}>افزودن موضوع</button>
        </fieldset>}
        {oversized&&<p role="alert">اندازهٔ درخواست از سقف امن پشتیبانی بیشتر است.</p>}
        {action==="reduce_progress"&&<label>درصد اصلاح‌شده (کمتر از {previousPercent.toLocaleString("fa-IR")})<input type="number" min={0} max={Math.max(0,previousPercent-1)} required value={percent} disabled={!!intent} onChange={event=>setPercent(Number(event.target.value))}/><span>تلاش‌ها و زمان‌های مشاهده حفظ می‌شوند؛ این عملیات پیشرفت جدید ثبت نمی‌کند.</span></label>}
        {action==="invalidate"&&<p>اعتبار این رکورد در محاسبات مربوط برداشته می‌شود؛ پاسخ‌ها، رویدادها، بازخورد اصلی و شواهد مستقل تاریخی تغییر نمی‌کنند.</p>}
        {action==="repair_cursor"&&<p>فقط اشاره‌گر مرحلهٔ جاری از تاریخچهٔ قطعی همین نسخه ترمیم می‌شود؛ امتیاز، پاسخ، رویداد و شمارهٔ نسخه تغییر نمی‌کنند.</p>}
        {action==="remove_orphan"&&<p>فقط نشانک هدف با محتوای صریحاً غیرفعال حذف می‌شود. شناسه و زمان ایجاد آن در رسید ثبت می‌شوند.</p>}
        {action==="reset_srs"&&<p>فقط زمان‌بندی و وضعیت مرور همین کارت به حالت آغاز بازمی‌گردد؛ سابقهٔ فعالیت و تلاش‌های آموزشی حذف نمی‌شود.</p>}
        {action==="repair_stuck"&&<p>فقط بلوک ناتمام بدون نشست فعال یا مدرک واقعی یادگیری به حالت در انتظار بازمی‌گردد؛ زمان شروع قبلی در رسید حفظ می‌شود.</p>}
        {action==="reschedule"&&<label>روز جدید بلوک<input type="date" required value={date} disabled={!!intent} onChange={event=>setDate(event.target.value)}/></label>}
        <label><input type="checkbox" checked={ack} onChange={event=>setAck(event.target.checked)}/>درخواست پشتیبانی و اثر همین عمل را بررسی کرده‌ام.</label>
        {!replay&&<><label>روش تأیید اقدام مطالعه<select value={method} onChange={event=>setMethod(event.target.value)}><option value="totp">TOTP</option><option value="recovery">کد بازیابی یک‌بارمصرف</option></select></label>
          <label>کد MFA اقدام مطالعه<input type="password" autoComplete="one-time-code" maxLength={32} value={token} onChange={event=>setToken(event.target.value)}/></label></>}
        <button className="button primary" disabled={!ack||!configValid||oversized||!replay&&!token.trim()}>{replay?"تطبیق همان اقدام مطالعه":"اعمال اقدام مطالعه با تأیید دومرحله‌ای"}</button>
      </fieldset></form>}
  </section>;
}
