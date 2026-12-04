"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { CmsError, cmsDate } from "@/lib/cms";
import { AdminArtifact, AdminJob, LearningKind, Snapshot, learningKindLabels, mutationBlocked, versionHeaders } from "@/lib/cmsJobs";
import { faNumber } from "@/lib/fa";
import ArtifactCard from "./ArtifactCard";
import { PrivateMutationError, usePrivateCms } from "./CmsJobsShared";
import { CmsState } from "./CmsShell";

type V2SelectionEntry = {
  kind: LearningKind;
  resource_id: number;
  label: string;
  etag: string;
  has_evidence?: boolean;
  redistribution_ready?: boolean;
  blockers?: string[];
};

type Candidate = {
  source_id: number;
  title: string | null;
  doi: string | null;
  pmid: string | null;
  canonical_url: string | null;
  publication_year: number | null;
  impact_allowed: boolean;
  archived_or_deleted: boolean;
  rights_permitted: boolean;
  rights_status: string;
  advisory_only: boolean;
};

type ManifestSource = {
  source_key: string;
  title: string;
  normalized_doi: string;
  pmid: string;
  canonical_url: string;
  publication_year: number | null;
  match_state: string;
  candidates: Candidate[];
};

type TransferV2Stage = {
  id: string;
  artifact_id: string;
  status: "pending_mapping" | "resolved" | "rejected" | "imported";
  version: number;
  origin_environment: string;
  export_policy_version: string;
  manifest_summary: ManifestSource[];
  claim_bindings_count: number;
  items_count: number;
  resolution: Record<string, { target_source_id: number; source_version: string }>;
  import_job_id: string | null;
  created_at: string;
};

const matchStateLabels: Record<string, string> = {
  exact_doi: "تطابق یکتای DOI",
  exact_pmid: "تطابق یکتای PMID",
  ambiguous_doi: "چند منبع با DOI یکسان؛ انتخاب دستی لازم است",
  ambiguous_pmid: "چند منبع با PMID یکسان؛ انتخاب دستی لازم است",
  identity_conflict: "تعارض شناسهٔ پایدار (DOI/PMID)",
  bibliographic_conflict: "تعارض فرادادهٔ کتاب‌شناختی با DOI یکسان",
  advisory_only: "تشابه عنوان/نشانی فقط مشورتی؛ تطابق خودکار ممنوع",
  unmatched: "منبع متناظر در پایگاه داده یافت نشد",
};

const stageStatusLabels: Record<TransferV2Stage["status"], string> = {
  pending_mapping: "در انتظار نگاشت منبع و بررسی حقوق",
  resolved: "نگاشت و حقوق مقصد تأیید شد؛ آمادهٔ ورود",
  rejected: "رد شده در ایستگاه بررسی",
  imported: "واردشده به پیش‌نویس‌های خصوصی",
};

export default function LearningTransferV2Panel({ onDirty }: { onDirty?: (dirty: boolean) => void }) {
  const { can, request, current } = usePrivateCms();
  const canStage = can("cms_learning_view") && can("cms_learning_create") && can("cms_learning_edit") && can("cms_source_view");
  const canUploadV2 = canStage && can("cms_artifact_upload");
  const canExportV2 = can("cms_learning_view") && can("cms_learning_export") && can("cms_source_view");

  const [file, setFile] = useState<File>();
  const [artifactId, setArtifactId] = useState("");
  const [stageSnap, setStageSnap] = useState<Snapshot<{ stage: TransferV2Stage }>>();
  const [stages, setStages] = useState<TransferV2Stage[]>();
  const [mappings, setMappings] = useState<Record<string, string>>({});
  const [method, setMethod] = useState("totp");
  const [token, setToken] = useState("");
  const [importJobId, setImportJobId] = useState<string>();

  const [kind, setKind] = useState<LearningKind>("quiz");
  const [selection, setSelection] = useState<{ results: V2SelectionEntry[]; count: number }>();
  const [selected, setSelected] = useState<V2SelectionEntry[]>([]);
  const [exportJobId, setExportJobId] = useState<string>();

  const [busy, setBusy] = useState(false);
  const [cardBusy, setCardBusy] = useState(false);
  const [readError, setReadError] = useState<unknown>();
  const [writeError, setWriteError] = useState<unknown>();
  const [reload, setReload] = useState(0);

  const lock = useRef(false);
  const stageKey = useRef<string | undefined>(undefined);
  const importKey = useRef<string | undefined>(undefined);
  const exportPending = useRef<{ key: string; items: { kind: LearningKind; resource_id: number; etag: string }[] } | null>(null);
  const blocked = mutationBlocked(writeError);
  const uncertain = writeError instanceof CmsError && writeError.code === "UNKNOWN_OUTCOME";

  useEffect(() => {
    onDirty?.(Boolean(file || token || selected.length || busy || cardBusy));
    return () => onDirty?.(false);
  }, [file, token, selected.length, busy, cardBusy, onDirty]);

  const loadLists = useCallback(async (signal?: AbortSignal, isActive: () => boolean = () => true) => {
    if (!canStage && !canExportV2) return;
    setReadError(undefined);
    try {
      const [sel, stList] = await Promise.all([
        canExportV2
          ? request<{ results: V2SelectionEntry[]; count: number }>(`/learning/transfer/selection/?kind=${kind}&transfer_format=v2`, { signal })
          : Promise.resolve(undefined),
        canStage
          ? request<{ results: TransferV2Stage[] }>("/learning/transfer/v2/stages/", { signal })
          : Promise.resolve(undefined),
      ]);
      if (!isActive() || !current()) return;
      if (sel) setSelection(sel.data);
      if (stList) setStages(stList.data.results);
    } catch (err) {
      if (isActive() && current()) setReadError(err);
    }
  }, [canExportV2, canStage, kind, request, current]);

  const refreshAll = useCallback(() => setReload(v => v + 1), []);

  useEffect(() => {
    if (!canStage && !canExportV2) return;
    let active = true;
    const abort = new AbortController();
    const signal = AbortSignal.any([abort.signal, AbortSignal.timeout(15000)]);
    void loadLists(signal, () => active);
    return () => { active = false; abort.abort(); };
  }, [canExportV2, canStage, loadLists, reload]);

  async function loadStage(id: string) {
    const snap = await request<{ stage: TransferV2Stage }>(`/learning/transfer/v2/stages/${encodeURIComponent(id)}/`);
    if (!current()) return;
    setStageSnap(snap);
    const initial: Record<string, string> = {};
    for (const item of snap.data.stage.manifest_summary) {
      const existingId = snap.data.stage.resolution?.[item.source_key]?.target_source_id;
      if (existingId) {
        initial[item.source_key] = String(existingId);
      } else {
        const eligible = item.candidates.filter(c => c.rights_permitted && c.impact_allowed && !c.advisory_only && !c.archived_or_deleted);
        initial[item.source_key] = item.match_state === "exact_doi" && eligible.length === 1 ? String(eligible[0].source_id) : "";
      }
    }
    setMappings(initial);
  }

  async function uploadV2(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !canUploadV2 || busy || cardBusy || lock.current || blocked) return;
    const body = new FormData();
    body.set("kind", "learning_json");
    body.set("file", file);
    lock.current = true; setBusy(true); setWriteError(undefined); setArtifactId(""); setStageSnap(undefined); setImportJobId(undefined);
    try {
      const res = await request<{ artifact: AdminArtifact }>("/artifacts/", { method: "POST", body });
      if (current()) { setArtifactId(res.data.artifact.id); setFile(undefined); }
    } catch (err) {
      if (current()) setWriteError(err);
    } finally { lock.current = false; if (current()) setBusy(false); }
  }

  async function createStage() {
    if (!canStage || !artifactId.trim() || busy || cardBusy || lock.current || (blocked && !uncertain)) return;
    stageKey.current ??= crypto.randomUUID();
    lock.current = true; setBusy(true); setWriteError(undefined);
    try {
      const res = await request<{ stage: TransferV2Stage }>("/learning/transfer/v2/stages/", {
        method: "POST",
        body: JSON.stringify({ artifact_id: artifactId.trim(), request_key: stageKey.current }),
      });
      if (current()) {
        stageKey.current = undefined;
        await loadStage(res.data.stage.id);
        await loadLists(AbortSignal.timeout(15000));
      }
    } catch (err) {
      if (current()) setWriteError(err);
    } finally { lock.current = false; if (current()) setBusy(false); }
  }

  async function submitDecision(decision: "resolve" | "reject") {
    const stage = stageSnap?.data.stage;
    if (!stage || !stageSnap.etag || !token.trim() || busy || lock.current || blocked) return;
    let builtMappings: { source_key: string; target_source_id: number }[] = [];
    if (decision === "resolve") {
      try {
        builtMappings = stage.manifest_summary.map(src => {
          const raw = (mappings[src.source_key] || "").trim();
          const num = Number(raw);
          if (!/^[1-9]\d*$/.test(raw) || !Number.isSafeInteger(num)) {
            throw new CmsError(400, "SOURCE_MAPPING_INCOMPLETE", `شناسهٔ منبع عددی معتبر برای ${src.source_key} وارد کنید.`);
          }
          return { source_key: src.source_key, target_source_id: num };
        });
      } catch (err) {
        setWriteError(err);
        return;
      }
    }
    const resolveBody = { decision, mappings: builtMappings, reason: "LEARNING_TRANSFER" };
    lock.current = true; setBusy(true); setWriteError(undefined);
    try {
      await request("/auth/step-up/", {
        method: "POST",
        body: JSON.stringify({ action: "learning_transfer_v2_resolve", target_id: stage.id, payload: resolveBody, method, token: token.trim() }),
      });
      if (!current()) return;
      setToken("");
      const res = await request<{ stage: TransferV2Stage }>(`/learning/transfer/v2/stages/${stage.id}/resolve/`, {
        method: "POST",
        headers: versionHeaders(stageSnap.etag),
        body: JSON.stringify(resolveBody),
      });
      if (current()) {
        setStageSnap(res);
        await loadLists(AbortSignal.timeout(15000));
      }
    } catch (err) {
      if (current()) { setWriteError(err); setToken(""); }
    } finally { lock.current = false; if (current()) setBusy(false); }
  }

  async function runStagedImport() {
    const stage = stageSnap?.data.stage;
    if (!stage || stage.status !== "resolved" || busy || lock.current || (blocked && !uncertain)) return;
    importKey.current ??= crypto.randomUUID();
    lock.current = true; setBusy(true); setWriteError(undefined);
    try {
      const res = await request<{ job: AdminJob }>("/learning/transfer/import/", {
        method: "POST",
        body: JSON.stringify({ artifact_id: stage.artifact_id, stage_id: stage.id, request_key: importKey.current }),
      });
      if (current()) {
        setImportJobId(res.data.job.id);
        importKey.current = undefined;
        await loadStage(stage.id);
        await loadLists(AbortSignal.timeout(15000));
      }
    } catch (err) {
      if (current()) setWriteError(err);
    } finally { lock.current = false; if (current()) setBusy(false); }
  }

  function toggleExport(row: V2SelectionEntry) {
    if (busy || uncertain) return;
    exportPending.current = null;
    setSelected(prev =>
      prev.some(item => item.kind === row.kind && item.resource_id === row.resource_id)
        ? prev.filter(item => item.kind !== row.kind || item.resource_id !== row.resource_id)
        : prev.length < 20 ? [...prev, row] : prev,
    );
  }

  async function enqueueExportV2() {
    if (!canExportV2 || busy || lock.current || (blocked && !uncertain) || (!selected.length && !exportPending.current)) return;
    exportPending.current ??= { key: crypto.randomUUID(), items: selected.map(({ kind, resource_id, etag }) => ({ kind, resource_id, etag })) };
    lock.current = true; setBusy(true); setWriteError(undefined); setExportJobId(undefined);
    try {
      const res = await request<{ job: AdminJob }>("/learning/transfer/export/", {
        method: "POST",
        body: JSON.stringify({ format: "v2", items: exportPending.current.items, request_key: exportPending.current.key }),
      });
      if (current()) {
        setExportJobId(res.data.job.id);
        exportPending.current = null;
        setSelected([]);
      }
    } catch (err) {
      if (current()) setWriteError(err);
    } finally { lock.current = false; if (current()) setBusy(false); }
  }

  if (!canStage && !canExportV2) return null;

  const activeStage = stageSnap?.data.stage;

  return (
    <section className="card stack" aria-label="انتقال قابل حمل شواهد علمی نسخهٔ ۲">
      <h2>انتقال شواهد علمی قابل حمل (نسخهٔ ۲)</h2>
      <p className="muted">نسخهٔ دوم شواهد علمی، فرادادهٔ منابع (DOI/PMID/نشانی، بدون شناسهٔ محلی DB) و حقوق بازنشر (redistribution) را منتقل می‌کند. در مقصد، پیش از ساخت Draft و اتصال شواهد با <code>claim-context-v2</code>، نگاشت انسانی و تأیید دومرحله‌ای (MFA) اجباری است و وضعیت بازبینی علمی همیشه نیازمند بررسی می‌ماند.</p>
      <PrivateMutationError error={writeError} prefix="transfer-v2" busy={busy || cardBusy} reload={() => { setWriteError(undefined); refreshAll(); }} />

      {canStage && (
        <div className="stack">
          <h3>۱. ایستگاه نگاشت و حقوق مقصد برای ورود بستهٔ نسخهٔ ۲</h3>
          {canUploadV2 && (
            <form className="stack" onSubmit={uploadV2}>
              <label>فایل بستهٔ نسخهٔ ۲ (<code>psychology-atlas-learning-authoring-v2</code>)
                <input type="file" accept=".json,application/json" disabled={busy || cardBusy || blocked} onChange={e => setFile(e.target.files?.[0])} />
              </label>
              <button className="button secondary" type="submit" disabled={!file || busy || cardBusy || blocked}>بارگذاری بستهٔ v2 در قرنطینه</button>
            </form>
          )}
          {artifactId && <ArtifactCard id={artifactId} allowImport={false} onBusy={setCardBusy} onChange={refreshAll} />}
          <div className="cms-actions">
            <label>شناسهٔ فایل تأییدشدهٔ v2
              <input value={artifactId} dir="ltr" onChange={e => setArtifactId(e.target.value)} placeholder="UUID فایل learning_json معتبر" />
            </label>
            <button type="button" className="button primary" disabled={!artifactId.trim() || busy || cardBusy || (blocked && !uncertain)} onClick={createStage}>
              ایجاد ایستگاه بررسی v2
            </button>
          </div>

          {stages && stages.length > 0 && (
            <div className="stack">
              <h4>ایستگاه‌های ثبت‌شده</h4>
              <ul>
                {stages.map(st => (
                  <li key={st.id} className="cms-actions">
                    <span><bdi>{st.id.slice(0, 8)}</bdi> · {stageStatusLabels[st.status]} · {faNumber(st.items_count)} آیتم · {cmsDate(st.created_at)}</span>
                    <button type="button" className="button secondary" onClick={() => loadStage(st.id)}>باز کردن ایستگاه</button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {activeStage && (
            <section className="cms-conflict stack" aria-label="جزئیات ایستگاه بررسی نسخهٔ ۲">
              <h4>ایستگاه <bdi>{activeStage.id}</bdi> · {stageStatusLabels[activeStage.status]}</h4>
              <p className="muted">محیط مبدأ: <bdi>{activeStage.origin_environment}</bdi> · سیاست: <bdi>{activeStage.export_policy_version}</bdi> · ادعاهای مستند: {faNumber(activeStage.claim_bindings_count)}</p>
              {activeStage.manifest_summary.map(src => (
                <div key={src.source_key} className="card stack">
                  <p><strong>{src.title}</strong> (<bdi>{src.source_key}</bdi>)</p>
                  <p className="muted">DOI: <bdi>{src.normalized_doi || "—"}</bdi> · PMID: <bdi>{src.pmid || "—"}</bdi> · وضعیت تطبیق: {matchStateLabels[src.match_state] || src.match_state}</p>
                  {src.candidates.length > 0 && (
                    <ul>
                      {src.candidates.map(cand => (
                        <li key={cand.source_id}>
                          منبع #{faNumber(cand.source_id)}: {cand.impact_allowed ? (cand.title || "بدون عنوان") : "خارج از دامنهٔ دسترسی"} · حقوق بازنشر: {cand.rights_permitted ? "مجاز" : `مسدود (${cand.rights_status})`}{cand.advisory_only ? " · مشورتی" : ""}
                        </li>
                      ))}
                    </ul>
                  )}
                  <label>شناسهٔ منبع مقصد برای <bdi>{src.source_key}</bdi>
                    <input
                      dir="ltr"
                      disabled={activeStage.status === "imported" || activeStage.status === "rejected" || busy}
                      value={mappings[src.source_key] ?? ""}
                      onChange={e => setMappings(prev => ({ ...prev, [src.source_key]: e.target.value }))}
                      placeholder="شناسهٔ عددی SourceReference در مقصد"
                    />
                  </label>
                </div>
              ))}

              {["pending_mapping", "resolved"].includes(activeStage.status) && (
                <div className="stack">
                  <label>روش تأیید MFA برای ثبت نگاشت v2
                    <select value={method} onChange={e => setMethod(e.target.value)} disabled={busy}>
                      <option value="totp">رمز یک‌بارمصرف (TOTP)</option>
                      <option value="recovery">کد پشتیبان یک‌بارمصرف</option>
                    </select>
                  </label>
                  <label>کد تأیید MFA
                    <input value={token} dir="ltr" autoComplete="one-time-code" disabled={busy} onChange={e => setToken(e.target.value)} />
                  </label>
                  <div className="cms-actions">
                    <button type="button" className="button primary" disabled={!token.trim() || busy || blocked} onClick={() => submitDecision("resolve")}>تأیید نگاشت و حقوق مقصد با MFA</button>
                    <button type="button" className="button secondary" disabled={!token.trim() || busy || blocked} onClick={() => submitDecision("reject")}>رد بسته در ایستگاه</button>
                  </div>
                </div>
              )}

              {activeStage.status === "resolved" && (
                <div className="cms-actions">
                  <button type="button" className="button primary" disabled={busy || (blocked && !uncertain)} onClick={runStagedImport}>اجرای کار ورود v2 به Draft تازه</button>
                </div>
              )}

              {(importJobId || activeStage.import_job_id) && (
                <a className="cms-link" href={`/admin-console/jobs/${importJobId || activeStage.import_job_id}`}>پیگیری کار ورود v2 ←</a>
              )}
            </section>
          )}
        </div>
      )}

      {canExportV2 && (
        <div className="stack">
          <h3>۲. خروجی خصوصی نسخهٔ ۲ با شواهد و حقوق بازنشر</h3>
          {readError != null ? <CmsState error={readError} retry={refreshAll} /> : null}
          <div className="cms-actions">
            <label>نوع محتوا برای خروجی v2
              <select value={kind} onChange={e => setKind(e.target.value as LearningKind)} disabled={busy}>
                {(Object.keys(learningKindLabels) as LearningKind[]).map(item => (
                  <option key={item} value={item}>{learningKindLabels[item]}</option>
                ))}
              </select>
            </label>
          </div>
          {!selection ? <CmsState loading /> : !selection.results.length ? (
            <CmsState empty="آیتمی برای خروجی نسخهٔ ۲ یافت نشد." />
          ) : (
            <ul>
              {selection.results.map(row => {
                const checked = selected.some(item => item.kind === row.kind && item.resource_id === row.resource_id);
                return (
                  <li key={`${row.kind}-${row.resource_id}`}>
                    <label>
                      <input type="checkbox" checked={checked} disabled={(!checked && selected.length >= 20) || row.redistribution_ready === false} onChange={() => toggleExport(row)} />
                      <bdi>{row.label}</bdi> · #{faNumber(row.resource_id)} · {row.has_evidence ? "دارای شواهد" : "بدون شواهد"} · {row.redistribution_ready ? "آمادهٔ بازنشر" : `حقوق ناکافی (${(row.blockers || []).join(", ")})`}
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
          <div className="cms-actions">
            <button type="button" className="button primary" disabled={busy || (!selected.length && !exportPending.current) || (blocked && !uncertain)} onClick={enqueueExportV2}>
              ثبت کار خروجی نسخهٔ ۲
            </button>
            {exportJobId && <a className="cms-link" href={`/admin-console/jobs/${exportJobId}`}>پیگیری کار خروجی نسخهٔ ۲ ←</a>}
          </div>
        </div>
      )}
    </section>
  );
}
