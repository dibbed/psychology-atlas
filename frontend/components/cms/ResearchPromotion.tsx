"use client";

import { useState, useRef } from "react";
import { CmsError } from "@/lib/cms";
import { ResearchRecord, versionHeaders } from "@/lib/cmsJobs";
import { PrivateMutationError, usePrivateCms } from "./CmsJobsShared";

const kinds: Record<string, string> = { categories:"category", disorders:"disorder", symptoms:"symptom",
  concepts:"concept", therapies:"therapy", techniques:"technique", psychologists:"psychologist",
  theories:"theory", timeline_events:"timeline-event" };
type Draft = { id:string; kind:string; canonical_pk:number|null; current_revision:number; revision_status:string;
  payload:Record<string,unknown>; payload_digest:string };
type Binding = { id:number; state_id:string; draft_id:number; stage_sequence:number; digest:string; kind:string; recovered:boolean };

export default function ResearchPromotion({ record, etag, disabled }: {record:ResearchRecord; etag:string|null; disabled:boolean}) {
  const { can, request, current } = usePrivateCms();
  const kind = kinds[record.section];
  const [id,setId] = useState("");
  const [draft,setDraft] = useState<Draft>();
  const [binding,setBinding] = useState<Binding>();
  const [error,setError] = useState<unknown>();
  const [busy,setBusy] = useState(false);
  const key = useRef("");
  const lock = useRef(false);
  const mapping = record.decision?.mapping;
  if (!kind || !can("cms_research_promote") || record.staging_state !== "stage") return null;
  const name = kind === "timeline-event" ? "title" : "name";
  const matches = !!draft && draft.kind === kind && draft.canonical_pk === null && draft.revision_status === "draft"
    && mapping?.canonical_key === kind + ":" + draft.payload.slug
    && mapping?.name_en === draft.payload[name+"_en"]
    && (mapping?.name_fa || "") === (draft.payload[name+"_fa"] || "")
    && !!mapping?.source_ids?.length;

  async function load(event:React.FormEvent) {
    event.preventDefault();
    if (lock.current || disabled) return;
    lock.current = true; setBusy(true); setError(undefined); setDraft(undefined); setBinding(undefined); key.current = "";
    try {
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id.trim())) throw new CmsError(400,"INVALID_INPUT","شناسهٔ UUID پیش‌نویس را وارد کنید.");
      const result = await request<Draft>("/content/"+kind+"/"+encodeURIComponent(id.trim())+"/");
      if (current()) { setDraft(result.data); key.current = crypto.randomUUID(); }
    } catch (failure) { if (current()) setError(failure); }
    finally { lock.current = false; if (current()) setBusy(false); }
  }
  async function bind() {
    if (!draft || !matches || !etag || disabled || lock.current || binding) return;
    lock.current = true; setBusy(true); setError(undefined);
    try {
      const result = await request<{binding:Binding}>("/research/records/"+record.id+"/promotion/",{
        method:"POST",headers:versionHeaders(etag),body:JSON.stringify({state_id:draft.id,revision_id:draft.current_revision,request_key:key.current})
      });
      if (current()) setBinding(result.data.binding);
    } catch (failure) { if (current()) setError(failure); }
    finally { lock.current = false; if (current()) setBusy(false); }
  }
  return <section className="card stack" aria-label="اتصال پژوهش به پیش‌نویس">
    <h2>اتصال پژوهش به پیش‌نویس مشخص</h2>
    <p className="cms-notice">فقط یک پیش‌نویس تازه و منطبق با نگاشت ثبت‌شده قابل اتصال است. انتشار و تأیید علمی یا حقوقی در این مرحله انجام نمی‌شود.</p>
    <PrivateMutationError error={error} busy={busy} reload={()=>{setError(undefined);setDraft(undefined);setBinding(undefined);}}/>
    <p><a className="cms-link" href={"/admin-console/content/"+kind}>فهرست پیش‌نویس‌های مقصد</a></p>
    <form className="stack" onSubmit={load}>
      <label>شناسهٔ پیش‌نویس مقصد (UUID)<input dir="ltr" maxLength={36} value={id} disabled={busy||disabled} onChange={event=>{setId(event.target.value);setDraft(undefined);setBinding(undefined);}}/></label>
      <button className="button secondary" disabled={busy||disabled||!id.trim()}>بررسی پیش‌نویس مقصد</button>
    </form>
    {draft && <section className="cms-preview stack">
      <p>نوع: <bdi>{draft.kind}</bdi> · نسخه: <bdi>{draft.current_revision}</bdi></p>
      <p>نام: <bdi>{String(draft.payload[name+"_en"]||"")}</bdi> · <bdi>{String(draft.payload[name+"_fa"]||"")}</bdi></p>
      <p>شناسه: <bdi>{String(draft.payload.slug||"")}</bdi> · <bdi dir="ltr">{draft.payload_digest}</bdi></p>
      {!matches?<p role="status">نگاشت، منبع، وضعیت یا هویت مقصد منطبق نیست؛ اتصال مجاز نیست.</p>:<button className="button primary" disabled={busy||disabled||!!binding||!etag} onClick={bind}>ثبت اتصال خصوصی نسخهٔ دقیق</button>}
      {binding && <p role="status">اتصال خصوصی ثبت شد؛ <a className="cms-link" href={"/admin-console/content/"+binding.kind+"/"+binding.state_id}>باز کردن پیش‌نویس برای بررسی</a></p>}
    </section>}
  </section>;
}
