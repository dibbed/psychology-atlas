"use client";

import {useEffect,useRef,useState} from "react";
import {cms,CmsError} from "@/lib/cms";
import {CmsState,useCms} from "./CmsShell";

type ListKey="reviews"|"sources";
type Columns=Record<string,boolean>;
type Preference={list:ListKey;version:number;filters:Record<string,string|boolean>;columns:Columns;stored_scope_available:boolean};
const labels:Record<ListKey,Record<string,string>>={
  reviews:{tasks:"وظیفه‌های بررسی",public_eligibility:"صلاحیت نمایش عمومی"},
  sources:{verification:"راستی‌آزمایی",usage:"مصرف‌کنندگان"}
};

function appliedFilters(list:ListKey,query:URLSearchParams){
  return list==="reviews" ? {kind:query.get("kind")||"",status:query.get("status")||"",mine:query.get("mine")==="1"}
    : {archived:query.get("archived")==="1"};
}
function hrefFor(preference:Preference){
  const params=new URLSearchParams();
  for(const [key,value] of Object.entries(preference.filters)){
    if(typeof value==="string"&&value)params.set(key,value);
    if(value===true)params.set(key,"1");
    if(key==="archived"&&value===false)params.set(key,"0");
  }
  return "/admin-console/"+preference.list+"?"+params.toString();
}

export default function ListPreferences({list,query,columns,onColumns}:{list:ListKey;query:URLSearchParams;
  columns:Columns;onColumns:(value:Columns)=>void}){
  const {me,leave}=useCms();
  const [base,setBase]=useState<{data:Preference;etag:string|null}>();
  const [error,setError]=useState<unknown>();
  const [busy,setBusy]=useState(false);
  const [reload,setReload]=useState(0);
  const lock=useRef(false);
  const path="/me/preferences/?list="+list;
  useEffect(()=>{
    let active=true;setBase(undefined);setError(undefined);
    void cms<Preference>(path).then(result=>{
      if(active){setBase(result);onColumns(result.data.columns)}
    }).catch(e=>{if(active)setError(e)});
    return()=>{active=false};
  },[path,reload,onColumns]);

  async function save(){
    if(lock.current||!base?.etag)return;
    lock.current=true;setBusy(true);setError(undefined);
    try{
      const result=await cms<Preference>(path,{method:"POST",headers:{"If-Match":base.etag},
        body:JSON.stringify({filters:appliedFilters(list,query),columns})},me.user.id);
      setBase(result);onColumns(result.data.columns);
    }catch(e){setError(e);if(e instanceof CmsError&&(e.status===412||e.code==="UNKNOWN_OUTCOME"))setBase(undefined)}
    finally{lock.current=false;setBusy(false)}
  }
  return <section className="card stack" aria-label="نمای شخصی ذخیره‌شده">
    <h2>نمای شخصی فهرست</h2>
    <p className="muted">فقط فیلترهای مشخص و ستون‌های اختیاری برای حساب خودتان ذخیره می‌شوند. عبارت جست‌وجو، URL خصوصی و مجوز دسترسی ذخیره نمی‌شوند.</p>
    {error!==undefined&&<CmsState error={error}/>}
    {!base?<button type="button" className="button secondary" disabled={busy} onClick={()=>setReload(n=>n+1)}>بازخوانی نمای شخصی</button>:<>
      <fieldset className="cms-fieldset" disabled={busy}><legend>ستون‌های اختیاری</legend>
        {Object.entries(labels[list]).map(([key,label])=><label key={key}><input type="checkbox" checked={columns[key]!==false}
          onChange={event=>onColumns({...columns,[key]:event.target.checked})}/>{label}</label>)}
      </fieldset>
      <button type="button" className="button secondary" disabled={busy||!base.etag} onClick={()=>void save()}>ذخیرهٔ فیلتر اعمال‌شده و ستون‌ها</button>
      {base.data.version>0&&base.data.stored_scope_available&&<button type="button" className="button secondary"
        disabled={busy} onClick={()=>leave(()=>location.assign(hrefFor(base.data)))}>اعمال نمای ذخیره‌شده</button>}
      {!base.data.stored_scope_available&&<p role="status">دامنهٔ ذخیره‌شده دیگر مجاز نیست؛ یک نمای تازه انتخاب کنید.</p>}
      <p role="status">نسخهٔ نمای ذخیره‌شده: {base.data.version.toLocaleString("fa-IR")}</p>
    </>}
  </section>
}
