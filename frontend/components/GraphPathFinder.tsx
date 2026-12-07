"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { GraphPathResult, KnowledgeGraphNode } from "@/lib/types";
import { verificationStatusLabel } from "./ScientificMeta";

const edgeLabels: Record<string, string> = {
  brain_part_of: "جزء از کل آناتومی · ساختاری",
  related: "مرتبط",
  part_of: "جزئی از",
  subtype_of: "زیرنوع",
  prerequisite: "پیش‌نیاز",
  maintains: "حفظ‌کننده",
  influences: "اثرگذار",
  mechanism: "سازوکار",
  contrasts: "مقایسه/تفاوت",
  commonly_confused_with: "اغلب اشتباه می‌شود با",
  associated_with: "همراه/مرتبط با",
  applied_in: "کاربرد",
  core: "مفهوم محوری",
  associated: "مفهوم مرتبط",
  maintaining: "عامل حفظ‌کننده",
  assessment: "ارزیابی",
  treatment: "درمان/مداخله",
  differential: "افتراقی",
  symptom_core: "نشانه محوری",
  symptom_common: "نشانه رایج",
  symptom_possible: "نشانه ممکن",
  symptom_contextual: "نشانه زمینه‌ای",
  concept_symptom_associated: "مفهوم ↔ نشانه",
  concept_symptom_manifestation: "بازنمایی در نشانه",
  concept_symptom_overlaps_with: "همپوشانی با نشانه",
  concept_symptom_contrasts: "افتراق از نشانه",
  dsm_nearby: "عنوان نزدیک DSM",
  therapy_disorder_guideline_recommended: "درمان ↔ اختلال · توصیه راهنما",
  therapy_disorder_context_dependent: "درمان ↔ اختلال · وابسته به زمینه",
  therapy_disorder_commonly_used: "درمان ↔ اختلال · کاربرد رایج",
  therapy_disorder_adjunctive: "درمان ↔ اختلال · کمکی",
  therapy_disorder_alternative: "درمان ↔ اختلال · جایگزین",
  therapy_disorder_not_first_line: "درمان ↔ اختلال · نه خط اول",
  therapy_disorder_research_context: "درمان ↔ اختلال · پژوهشی",
  therapy_concept_targets: "درمان → مفهوم · هدف",
  therapy_concept_uses: "درمان → مفهوم · استفاده",
  therapy_concept_addresses: "درمان → مفهوم · پرداختن",
  therapy_concept_teaches: "درمان → مفهوم · آموزش",
  therapy_concept_mechanism: "درمان → مفهوم · سازوکار",
  therapy_concept_applied_to: "درمان → مفهوم · کاربرد",
  therapy_technique_core: "درمان → تکنیک · محوری",
  therapy_technique_common: "درمان → تکنیک · رایج",
  therapy_technique_optional: "درمان → تکنیک · اختیاری",
  therapy_technique_adapted: "درمان → تکنیک · انطباق‌یافته",
  therapy_technique_component: "درمان → تکنیک · مؤلفه",
  technique_concept_targets: "تکنیک → مفهوم · هدف",
  technique_concept_addresses: "تکنیک → مفهوم · پرداختن",
  technique_concept_teaches: "تکنیک → مفهوم · آموزش",
  technique_concept_mechanism: "تکنیک → مفهوم · سازوکار",
  technique_concept_applied_to: "تکنیک → مفهوم · کاربرد",
};

const v6PathPrefixes: [string, string][] = [
  ["psychologist_theory_", "روان‌شناس → نظریه"],
  ["psychologist_concept_", "روان‌شناس → مفهوم"],
  ["psychologist_therapy_", "روان‌شناس → درمان"],
  ["psychologist_psychologist_", "شخص → شخص"],
  ["theory_concept_", "نظریه → مفهوم"],
  ["theory_therapy_", "نظریه → درمان"],
  ["theory_technique_", "نظریه → تکنیک"],
  ["theory_theory_", "نظریه → نظریه"],
  ["timeline_psychologist_", "رویداد → روان‌شناس"],
  ["timeline_theory_", "رویداد → نظریه"],
  ["timeline_therapy_", "رویداد → درمان"],
  ["timeline_technique_", "رویداد → تکنیک"],
  ["timeline_concept_", "رویداد → مفهوم"],
];

const nodeTypeLabels: Record<string, string> = {
  concept: "مفهوم",
  disorder: "اختلال",
  symptom: "نشانه",
  therapy: "درمان",
  technique: "تکنیک",
  psychologist: "روان‌شناس",
  theory: "نظریه",
  timeline: "رویداد",
  brain_anatomy: "ساختار مغز",
  assessment: "ابزار ارزیابی",
};

function pathEdgeLabel(kind: string) {
  if (edgeLabels[kind]) return edgeLabels[kind];
  for (const [prefix, label] of v6PathPrefixes) {
    if (kind.startsWith(prefix)) return `${label} · ${kind.slice(prefix.length).replaceAll("_", " ")}`;
  }
  return kind.replaceAll("_", " ");
}

function safeSourceUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

export default function GraphPathFinder({ nodes, initialFrom }: { nodes: KnowledgeGraphNode[]; initialFrom?: string }) {
  const options = useMemo(() => [...nodes].sort((a, b) => a.label.localeCompare(b.label, "fa")), [nodes]);
  const [from, setFrom] = useState(initialFrom && nodes.some(node => node.id === initialFrom) ? initialFrom : nodes[0]?.id || "");
  const [to, setTo] = useState(nodes.find(node => node.id !== from)?.id || "");
  const [result, setResult] = useState<GraphPathResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const requestRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (initialFrom && nodes.some(node => node.id === initialFrom)) {
      requestRef.current?.abort();
      setLoading(false);
      setFrom(initialFrom);
      setTo(current => current === initialFrom ? nodes.find(node => node.id !== initialFrom)?.id || "" : current);
      setResult(null);
      setError("");
    }
  }, [initialFrom, nodes]);

  useEffect(() => () => requestRef.current?.abort(), []);

  async function findPath() {
    if (!from || !to || from === to) {
      setError("دو گره متفاوت برای شروع و پایان انتخاب کن.");
      return;
    }
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const data = await api<GraphPathResult>(
        `/concept-map/path/?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,
        { signal: controller.signal },
      );
      if (!controller.signal.aborted) setResult(data);
    } catch (reason: any) {
      if (!controller.signal.aborted && reason?.name !== "AbortError") setError(reason?.message || "محاسبه مسیر انجام نشد.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <section className="card graph-path-finder stack" aria-labelledby="graph-path-heading">
      <div>
        <div className="meta">مسیر میان گره‌ها</div>
        <h3 id="graph-path-heading">دو گره را انتخاب کن و کوتاه‌ترین مسیر واقعی را پیدا کن.</h3>
        <p className="muted">مسیر فقط از رابطه‌های ثبت‌شدهٔ اطلس ساخته می‌شود؛ رابطه و زنجیرهٔ پیوندها، علت یا تشخیص را اثبات نمی‌کنند. پیوندهای ساختاریِ مرجع DSM و جزء از کل آناتومی میان‌بُر مسیر مفهومی نیستند.</p>
      </div>
      <form className="graph-path-controls" onSubmit={event => { event.preventDefault(); void findPath(); }}>
        <label>
          <span id="graph-path-from-label">شروع</span>
          <select aria-labelledby="graph-path-from-label" className="filter-select" value={from} disabled={loading} onChange={event => { setFrom(event.target.value); setResult(null); setError(""); }}>
            {options.map(node => <option value={node.id} key={node.id}>{node.label} · {nodeTypeLabels[node.type] || node.type}</option>)}
          </select>
        </label>
        <label>
          <span id="graph-path-to-label">پایان</span>
          <select aria-labelledby="graph-path-to-label" className="filter-select" value={to} disabled={loading} onChange={event => { setTo(event.target.value); setResult(null); setError(""); }}>
            {options.map(node => <option value={node.id} key={node.id}>{node.label} · {nodeTypeLabels[node.type] || node.type}</option>)}
          </select>
        </label>
        <button className="button primary" type="submit" disabled={loading}>{loading ? "در حال محاسبه..." : "پیدا کردن مسیر"}</button>
      </form>
      <div role="status" className="pa-sr-only">
        {loading ? "در حال محاسبهٔ مسیر…" : result?.found ? `${result.hops?.toLocaleString("fa-IR")} رابطه در مسیر پیدا شد.` : ""}
      </div>
      {error && <div className="error-state" role="alert"><p>{error}</p></div>}
      {result && !result.found && <div className="empty-relation" role="status">بین این دو گره در نقشهٔ فعلی مسیری پیدا نشد.</div>}
      {result?.found && (
        <div className="graph-path-result">
          <div className="graph-path-summary"><strong>{result.hops?.toLocaleString("fa-IR")}</strong><span>رابطه در کوتاه‌ترین مسیر</span></div>
          <ol className="graph-path-chain" aria-label="گره‌ها و رابطه‌های مسیر به‌ترتیب">
            {result.nodes.map((node, index) => {
              const edge = result.edges[index];
              return (
                <li className="graph-path-step" key={node.id}>
                  <Link href={node.href}><span>{node.label}</span><small>{nodeTypeLabels[node.type] || node.type}</small></Link>
                  {edge && (
                    <div className="graph-path-edge">
                      <strong>{edge.traversal_direction === "reverse"
                        ? `حرکت معکوس روی رابطه: ${pathEdgeLabel(edge.kind)}`
                        : pathEdgeLabel(edge.kind)}</strong>
                      {edge.explanation && <p>{edge.explanation}</p>}
                      {!!edge.sources?.length ? (
                        <details className="graph-path-sources">
                          <summary>منابع این رابطه ({edge.sources.length.toLocaleString("fa-IR")})</summary>
                          <ul>
                            {edge.sources.map((source, sourceIndex) => {
                              const url = safeSourceUrl(source.url);
                              const title = source.title || source.organization || "منبع بدون عنوان";
                              return (
                                <li key={source.id ?? sourceIndex}>
                                  {url ? <a href={url} target="_blank" rel="noopener noreferrer">{title}</a> : <span>{title}</span>}
                                  {source.organization && source.organization !== title && <small>{source.organization}</small>}
                                  <small>{verificationStatusLabel(source.verification_status || "")}</small>
                                </li>
                              );
                            })}
                          </ul>
                          {edge.sources_truncated && <small>فهرست منابع در پاسخ عمومی محدود شده است.</small>}
                        </details>
                      ) : <small>در پاسخ عمومی، منبعی برای این پیوند نمایش داده نشده است.</small>}
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      )}
    </section>
  );
}
