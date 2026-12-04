"use client";
import {useRef,useState,type FormEvent} from "react";
import Link from "next/link";
import {cms,CmsError} from "@/lib/cms";

export default function AccountRecoveryPage(){
  const [id,setId]=useState(""),[code,setCode]=useState(""),[nextPassword,setNextPassword]=useState(""),[confirmation,setConfirmation]=useState("");
  const [busy,setBusy]=useState(false),[done,setDone]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(lock.current||done)return;
    if(nextPassword!==confirmation){setError("تکرار گذرواژه یکسان نیست.");return;}
    lock.current=true;setBusy(true);setError("");
    try{
      const result=await cms<{status:string}>("/auth/account-recovery/redeem/",{method:"POST",
        body:JSON.stringify({challenge_id:id.trim(),token:code.trim(),password:nextPassword})});
      if(result.data.status!=="RECOVERY_COMPLETED")throw new Error();
      setDone(true);setId("");setCode("");setNextPassword("");setConfirmation("");
    }catch(failure){
      setError(failure instanceof CmsError&&failure.code==="PASSWORD_REJECTED"?"گذرواژهٔ تازه شرایط امنیتی لازم را ندارد.":
        failure instanceof CmsError&&failure.status===429?"تعداد تلاش‌ها بیش از حد مجاز است.":
        failure instanceof CmsError&&failure.status===400?"درخواست بازیابی معتبر نیست یا منقضی شده است.":
        "بازیابی تأیید نشد. در صورت نامشخص بودن نتیجه، ابتدا ورود با گذرواژهٔ تازه را بررسی کنید.");
    }finally{lock.current=false;setBusy(false);}
  }
  return <main className="container" dir="rtl"><section className="card stack"><h1>بازیابی حساب</h1>
    <p>شناسه و رمز یک‌بارمصرف دریافت‌شده از کانال تأییدشدهٔ خودتان را وارد کنید. این فرم MFA حساب را حذف نمی‌کند.</p>
    {done?<><p role="status">گذرواژه تغییر کرد و نشست‌ها و توکن‌های قبلی باطل شدند.</p><Link href="/login">ورود دوباره</Link></>:<form className="stack" onSubmit={submit}>
      <label>شناسهٔ بازیابی<input dir="ltr" value={id} onChange={event=>setId(event.target.value)} required maxLength={36} autoComplete="off" disabled={busy}/></label>
      <label>رمز یک‌بارمصرف بازیابی<input dir="ltr" type="password" value={code} onChange={event=>setCode(event.target.value)} required maxLength={43} autoComplete="one-time-code" disabled={busy}/></label>
      <label>گذرواژهٔ تازه<input type="password" value={nextPassword} onChange={event=>setNextPassword(event.target.value)} required maxLength={1024} autoComplete="new-password" disabled={busy}/></label>
      <label>تکرار گذرواژهٔ تازه<input type="password" value={confirmation} onChange={event=>setConfirmation(event.target.value)} required maxLength={1024} autoComplete="new-password" disabled={busy}/></label>
      {error&&<p role="alert">{error}</p>}
      <button className="button primary" disabled={busy} type="submit">{busy?"در حال بررسی":"تغییر گذرواژه"}</button>
    </form>}
  </section></main>;
}
