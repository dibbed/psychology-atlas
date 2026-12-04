"use client";
import {useId, useMemo, useState} from "react";
import type {Draft} from "./CaseGraphForm";

type Props = {
  draft: Draft;
  disabled: boolean;
  onEdit: (update: (draft: Draft) => Draft) => void;
  onRemoveStep: (index: number) => void;
};

const W = 160, H = 76, DX = 208, DY = 124, COMPLETE = "$complete";
const kinds:Record<string,string> = {information:"اطلاعاتی",decision:"تصمیم",terminal:"پایان"};

function arrange(draft:Draft){
  const valid=new Set(draft.steps.map(s=>s.key));
  const outgoing=new Map<string,string[]>();
  for(const t of draft.transitions){
    if(t.outcome==="continue"&&t.target_key&&valid.has(t.target_key)){
      outgoing.set(t.source_key,[...(outgoing.get(t.source_key)??[]),t.target_key]);
    }
  }
  const depth=new Map<string,number>(), queue:string[]=[];
  if(draft.entry_step_key&&valid.has(draft.entry_step_key)){
    depth.set(draft.entry_step_key,0);queue.push(draft.entry_step_key);
  }
  for(let i=0;i<queue.length;i++){
    const source=queue[i];
    for(const target of outgoing.get(source)??[]){
      if(!depth.has(target)){depth.set(target,depth.get(source)!+1);queue.push(target);}
    }
  }
  const unreachable=1+Math.max(-1,...depth.values());
  const columns=new Map<number,number>();
  const points=new Map<string,{x:number;y:number}>();
  for(const s of draft.steps){
    const row=depth.get(s.key)??unreachable;
    const column=columns.get(row)??0;
    points.set(s.key,{x:20+column*DX,y:16+row*DY});
    columns.set(row,column+1);
  }
  if(draft.transitions.some(t=>t.outcome==="complete")){
    const row=1+Math.max(-1,...columns.keys());
    points.set(COMPLETE,{x:20,y:16+row*DY});columns.set(row,1);
  }
  return {points,width:Math.max(200,40+DX*Math.max(1,...columns.values())),
    height:Math.max(120,32+DY*(1+Math.max(-1,...columns.keys())))};
}

export function CaseGraphCanvas({draft,disabled,onEdit,onRemoveStep}:Props){
  const marker=useId();
  const [picked,setPicked]=useState<string|null>(draft.entry_step_key);
  const [target,setTarget]=useState(COMPLETE);
  const [choice,setChoice]=useState("");
  const layout=useMemo(()=>arrange(draft),[draft]);
  const selected=draft.steps.find(s=>s.key===picked)??draft.steps[0];
  const steps=new Map(draft.steps.map(s=>[s.key,s]));
  const questionIds=new Set(draft.questions.filter(q=>q.step_key===selected?.key&&q.is_active).map(q=>q.key));
  const availableChoices=draft.choices.filter(c=>c.is_active&&questionIds.has(c.question_key));
  const outgoing=draft.transitions.map((edge,index)=>({edge,index})).filter(({edge})=>edge.source_key===selected?.key);
  const used=new Set(outgoing.map(({edge})=>edge.choice_key));
  const unused=availableChoices.filter(c=>!used.has(c.key));
  const chosen=unused.find(c=>c.key===choice)?.key??unused[0]?.key??null;
  const destination=target===COMPLETE||steps.has(target)?target:COMPLETE;
  const canConnect=!!selected&&selected.kind!=="terminal"&&selected.is_active&&
    (selected.kind==="decision"?!!chosen:!outgoing.some(({edge})=>!edge.choice_key&&edge.is_active));
  const title=(key:string|null)=>key===COMPLETE?"پایان مسیر":key?(steps.get(key)?.title||key):"بدون مقصد";
  function addStep(){
    let i=1;while(steps.has("step"+i))i++;
    const key="step"+i;
    onEdit(old=>({...old,entry_step_key:old.entry_step_key??key,
      steps:[...old.steps,{key,kind:"information",title:"",narrative:"",is_active:true}]}));
    setPicked(key);
  }
  function connect(){
    if(!selected||!canConnect)return;
    onEdit(old=>({...old,transitions:[...old.transitions,{
      source_key:selected.key,choice_key:selected.kind==="decision"?chosen:null,
      target_key:destination===COMPLETE?null:destination,
      outcome:destination===COMPLETE?"complete":"continue",is_active:true,
    }]}));
  }
  function retarget(index:number,value:string){
    onEdit(old=>({...old,transitions:old.transitions.map((edge,i)=>i===index?{...edge,
      target_key:value===COMPLETE?null:value,outcome:value===COMPLETE?"complete":"continue"}:edge)}));
  }
  return <section className="card stack" aria-labelledby="visual-case-title">
    <h3 id="visual-case-title">ویرایشگر بصری گراف پیش‌نویس</h3>
    <p className="muted">مرحله‌ها را با کلیک یا Tab و Enter انتخاب کنید؛ اتصال‌ها و نقطهٔ شروع را ویرایش کنید. تغییرها با فرم زیر مشترک‌اند و تنها با ذخیرهٔ Draft ثبت می‌شوند.</p>
    <div role="region" aria-label="نقشهٔ شاخه‌ای مراحل" tabIndex={0} style={{overflow:"auto",minWidth:0,maxWidth:"100%",maxHeight:420,border:"1px solid currentColor",borderRadius:12}}>
      <div dir="ltr" style={{position:"relative",width:layout.width,height:layout.height,minWidth:"100%"}}>
        <svg aria-hidden="true" width={layout.width} height={layout.height} style={{position:"absolute",inset:0,pointerEvents:"none"}}>
          <defs><marker id={marker} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10Z" fill="currentColor"/></marker></defs>
          {draft.transitions.map((edge,i)=>{
            const a=layout.points.get(edge.source_key),b=layout.points.get(edge.outcome==="complete"?COMPLETE:edge.target_key??"");
            if(!a||!b)return null;
            const highlighted=selected?.key===edge.source_key||selected?.key===edge.target_key;
            const x1=a.x+W/2,y1=a.y+H,x2=b.x+W/2,y2=b.y;
            const bend=Math.max(24,Math.abs(y2-y1)/2);
            return <path key={i} d={a===b?"M "+(a.x+W)+" "+(a.y+H/2)+" c 45 -45 45 45 0 12":"M "+x1+" "+y1+" C "+x1+" "+(y1+bend)+", "+x2+" "+(y2-bend)+", "+x2+" "+y2}
              fill="none" stroke="currentColor" strokeWidth={highlighted?2.5:1.5} opacity={highlighted?1:.35}
              strokeDasharray={edge.is_active?undefined:"5 4"} markerEnd={"url(#"+marker+")"}/>;
          })}
        </svg>
        {draft.steps.map(s=>{
          const point=layout.points.get(s.key)!;
          return <button key={s.key} type="button" className={"button "+(selected?.key===s.key?"":"secondary")}
            aria-pressed={selected?.key===s.key} aria-label={"مرحلهٔ بصری "+(s.title||s.key)}
            onClick={()=>{setPicked(s.key);setChoice("");}}
            dir="rtl" style={{position:"absolute",left:point.x,top:point.y,width:W,height:H,
              display:"flex",flexDirection:"column",gap:3,justifyContent:"center",padding:8,whiteSpace:"normal",overflow:"hidden",
              borderStyle:s.is_active?"solid":"dashed",opacity:s.is_active?1:.65}}>
            <span style={{fontWeight:600,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap",maxWidth:"100%"}}>{s.title||s.key}</span>
            <small>{kinds[s.kind]??s.kind}{draft.entry_step_key===s.key?" · شروع":""}{!s.is_active?" · غیرفعال":""}</small>
          </button>;
        })}
        {layout.points.has(COMPLETE)&&<div dir="rtl" style={{position:"absolute",left:layout.points.get(COMPLETE)!.x,top:layout.points.get(COMPLETE)!.y,width:W,height:H,display:"grid",placeItems:"center",border:"1px dashed currentColor",borderRadius:10}}>پایان مسیر</div>}
      </div>
    </div>
    <div className="cms-filters">
      <button type="button" className="button secondary" onClick={addStep} disabled={disabled||draft.steps.length>=200}>افزودن مرحله در نقشه</button>
      {selected&&<button type="button" className="button secondary" disabled={disabled||!selected.is_active||draft.entry_step_key===selected.key}
        onClick={()=>onEdit(old=>({...old,entry_step_key:selected.key}))}>انتخاب این مرحله به‌عنوان شروع</button>}
    </div>
    {selected&&<div className="stack" aria-label="ویرایش مرحلهٔ انتخاب‌شده">
      <label>عنوان مرحلهٔ بصری<input value={selected.title} disabled={disabled} maxLength={255} onChange={e=>{
        const value=e.target.value;onEdit(old=>({...old,steps:old.steps.map(s=>s.key===selected.key?{...s,title:value}:s)}));
      }}/></label>
      <label>نوع مرحلهٔ بصری<select value={selected.kind} disabled={disabled} onChange={e=>{
        const value=e.target.value;onEdit(old=>({...old,steps:old.steps.map(s=>s.key===selected.key?{...s,kind:value}:s)}));
      }}>{Object.entries(kinds).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
      <p className="muted">اتصال‌های ورودی: {draft.transitions.filter(t=>t.target_key===selected.key).map(t=>title(t.source_key)).join("، ")||"ندارد"}</p>
      <h4>اتصال‌های خروجی ({outgoing.length})</h4>
      {outgoing.map(({edge,index})=><div key={index} className="card stack">
        <label>مقصد اتصال {index+1} ({draft.choices.find(c=>c.key===edge.choice_key)?.text||"خودکار"})
          <select disabled={disabled} value={edge.outcome==="complete"?COMPLETE:edge.target_key??""}
            onChange={e=>retarget(index,e.target.value)}>
            <option value={COMPLETE}>پایان مسیر</option>
            {draft.steps.map(s=><option key={s.key} value={s.key}>{s.title||s.key}</option>)}
          </select>
        </label>
        <button type="button" className="button secondary" disabled={disabled}
          onClick={()=>onEdit(old=>({...old,transitions:old.transitions.filter((_,i)=>i!==index)}))}>حذف اتصال {index+1}</button>
      </div>)}
      {selected.kind!=="terminal"&&<>
        {selected.kind==="decision"&&<label>شرط اتصال تازه<select disabled={disabled||!unused.length} value={chosen??""} onChange={e=>setChoice(e.target.value)}>
          {!unused.length&&<option value="">گزینهٔ بدون اتصال وجود ندارد؛ از فرم گزینه‌ها استفاده کنید.</option>}
          {unused.map(c=><option key={c.key} value={c.key}>{c.text||c.key}</option>)}
        </select></label>}
        <label>مقصد اتصال تازه<select disabled={disabled||!canConnect} value={destination} onChange={e=>setTarget(e.target.value)}>
          <option value={COMPLETE}>پایان مسیر</option>
          {draft.steps.map(s=><option key={s.key} value={s.key}>{s.title||s.key}</option>)}
        </select></label>
        <button type="button" className="button secondary" disabled={disabled||!canConnect||draft.transitions.length>=2000} onClick={connect}>ایجاد اتصال در نقشه</button>
      </>}
      <button type="button" className="button secondary" disabled={disabled} onClick={()=>onRemoveStep(draft.steps.findIndex(s=>s.key===selected.key))}>حذف مرحلهٔ انتخاب‌شده از پیش‌نویس</button>
    </div>}
  </section>;
}
