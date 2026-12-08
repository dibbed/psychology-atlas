"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { faNumber } from "@/lib/fa";
import { normalizePersianSearch } from "@/lib/text";
import type { DSMRecordDetail, Disorder, DisorderDetail } from "@/lib/types";
import PaginationBar from "./ui/PaginationBar";

export default function CompareClient({ initialSlug }: { initialSlug?: string }) {
  const [all, setAll] = useState<Disorder[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [items, setItems] = useState<DisorderDetail[]>([]);
  const [dsmItems, setDsmItems] = useState<Record<string, DSMRecordDetail | null>>({});
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [page, setPage] = useState(1);
  const compareRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api<{ results: Disorder[] }>("/disorders/?page_size=300", { signal: controller.signal })
      .then(x => { if (!controller.signal.aborted) setAll(x.results); })
      .catch((e: any) => { if (e?.name !== "AbortError") setError(e.message || "دریافت اختلالات انجام نشد."); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, []);

  useEffect(() => () => compareRef.current?.abort(), []);

  useEffect(() => {
    if (initialSlug && all.some(d => d.slug === initialSlug)) {
      setSelected(s => s.includes(initialSlug) ? s : [initialSlug, ...s].slice(0, 4));
    }
  }, [initialSlug, all]);

  const filtered = useMemo(() => {
    const q = normalizePersianSearch(query.trim());
    if (!q) return all;
    return all.filter(d => normalizePersianSearch(`${d.name_fa} ${d.name_en} ${d.category}`).includes(q));
  }, [all, query]);

  useEffect(() => {
    setPage(1);
  }, [query]);

  const pageSize = 12;
  const paged = useMemo(() => filtered.slice((page - 1) * pageSize, page * pageSize), [filtered, page]);

  function toggle(slug: string) {
    setSelected(current => {
      const next = current.includes(slug)
        ? current.filter(value => value !== slug)
        : current.length < 4 ? [...current, slug] : current;
      if (next !== current) {
        compareRef.current?.abort();
        setComparing(false);
        setItems([]);
        setDsmItems({});
        setError("");
      }
      return next;
    });
  }

  async function compare() {
    if (selected.length < 2 || comparing) return;
    compareRef.current?.abort();
    const controller = new AbortController();
    compareRef.current = controller;
    try {
      setComparing(true);
      setError("");
      const [comparison, dsmRows] = await Promise.all([
        api<DisorderDetail[]>(`/disorders/compare/?slugs=${selected.join(",")}`, { signal: controller.signal }),
        Promise.all(selected.map(async slug => {
          try {
            const record = await api<DSMRecordDetail>(`/dsm/records/by-disorder/${slug}/?detail=true`, { signal: controller.signal });
            return [slug, record] as const;
          } catch (reason: any) {
            if (reason?.name === "AbortError") throw reason;
            return [slug, null] as const;
          }
        })),
      ]);
      if (!controller.signal.aborted) {
        setItems(comparison);
        setDsmItems(Object.fromEntries(dsmRows));
      }
    } catch (e: any) {
      if (e?.name !== "AbortError") {
        setItems([]);
        setDsmItems({});
        setError(e.message || "مقایسه انجام نشد.");
      }
    } finally {
      if (!controller.signal.aborted) setComparing(false);
    }
  }

  return (
    <div className="stack">
      <div className="card stack" style={{ gap: 14 }}>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <div>
            <h3 style={{ margin: 0 }}>۲ تا ۴ اختلال انتخاب کن</h3>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: "var(--font-size-sm)" }}>{faNumber(selected.length)} اختلال انتخاب شده است.</p>
          </div>
          <div className="actions">
            <button className="button primary" disabled={selected.length < 2 || comparing} onClick={compare}>{comparing ? "در حال مقایسه..." : "ساخت جدول مقایسه"}</button>
            {selected.length > 0 && <button className="button" onClick={() => { compareRef.current?.abort(); setSelected([]); setItems([]); setDsmItems({}); setError(""); setComparing(false); }}>پاک‌کردن انتخاب‌ها</button>}
          </div>
        </div>
        <input className="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="جست‌وجو برای افزودن به مقایسه..." aria-label="جست‌وجو برای افزودن به مقایسه" />
        {loading ? <p className="muted">در حال دریافت اختلالات...</p> : (
          <>
            <div className="compare-picker" style={{ maxHeight: "none", overflow: "visible" }}>
              {paged.map(d => (
                <button
                  key={d.slug}
                  type="button"
                  aria-pressed={selected.includes(d.slug)}
                  className={`compare-option pa-compare-option ${selected.includes(d.slug) ? "selected" : ""}`}
                  onClick={() => toggle(d.slug)}
                >
                  <strong>{d.name_fa || d.name_en}</strong>
                  <div className="pa-compare-meta">
                    {d.name_en && d.name_en !== d.name_fa && <bdi dir="ltr">{d.name_en}</bdi>}
                    <span className="pa-compare-cat">{d.category}</span>
                  </div>
                </button>
              ))}
            </div>
            <PaginationBar page={page} totalItems={filtered.length} pageSize={pageSize} itemLabel="اختلال" onPageChange={setPage} />
          </>
        )}
        {error && <p className="error">{error}</p>}
      </div>

      {items.length > 0 && (
        <div className="compare-table" role="region" aria-label="جدول مقایسه، قابل پیمایش افقی" tabIndex={0}>
          <table>
              <caption className="pa-sr-only">مقایسه داده‌های ثبت‌شده، بدون رتبه‌بندی یا نتیجه‌گیری بالینی</caption>
            <thead>
              <tr>
                <th scope="col">بعد مقایسه</th>
                {items.map(x => <th scope="col" key={x.slug}><span>{x.name_fa || x.name_en}</span>{x.name_en && x.name_en !== x.name_fa && <small className="latin-label compare-head-en">{x.name_en}</small>}</th>)}
              </tr>
            </thead>
            <tbody>
              <tr><th scope="row">دسته{new Set(items.map(x => x.category)).size > 1 && <small className="compare-difference">مقدارهای ثبت‌شده متفاوت</small>}</th>{items.map(x => <td key={x.slug}>{x.category}</td>)}</tr>
              <tr><th scope="row">خلاصه</th>{items.map(x => <td key={x.slug}>{x.short_description}</td>)}</tr>
              <tr><th scope="row">شروع معمول{new Set(items.map(x => x.typical_onset || "متغیر")).size > 1 && <small className="compare-difference">مقدارهای ثبت‌شده متفاوت</small>}</th>{items.map(x => <td key={x.slug}>{x.typical_onset || "متغیر"}</td>)}</tr>
              <tr><th scope="row">ویژگی‌های بالینی</th>{items.map(x => <td key={x.slug}>{x.clinical_features}</td>)}</tr>
              <tr><th scope="row">تمرکز ارزیابی</th>{items.map(x => <td key={x.slug}>{x.assessment_overview}</td>)}</tr>
              <tr><th scope="row">نشانه‌های ثبت‌شده</th>{items.map(x => <td key={x.slug}>{x.symptoms.map(s => s.name_fa || s.name_en).join("، ") || "ثبت نشده"}</td>)}</tr>
              <tr><th scope="row">سیر</th>{items.map(x => <td key={x.slug}>{x.course_note}</td>)}</tr>
              <tr className="compare-dsm-row"><th scope="row">وضعیت DSM MASTER</th>{items.map(x => <td key={x.slug}>{dsmItems[x.slug]?.classification_status || "رکورد متصل ندارد"}</td>)}</tr>
              <tr className="compare-dsm-row"><th scope="row">خلاصه MASTER</th>{items.map(x => <td key={x.slug}>{dsmItems[x.slug]?.summary || "ثبت نشده"}</td>)}</tr>
              <tr className="compare-dsm-row"><th scope="row">ارزیابی هدفمند MASTER</th>{items.map(x => <td key={x.slug}>{dsmItems[x.slug]?.assessment.filter(item => typeof item === "string").slice(0, 6).join("، ") || "ثبت نشده"}</td>)}</tr>
              <tr className="compare-dsm-row"><th scope="row">افتراق‌های MASTER</th>{items.map(x => <td key={x.slug}>{dsmItems[x.slug]?.differential.slice(0, 6).map(item => typeof item === "string" ? item : typeof item === "object" && item && "عنوان" in item ? String((item as Record<string, unknown>)["عنوان"]) : "").filter(Boolean).join("، ") || "ثبت نشده"}</td>)}</tr>
              <tr className="compare-dsm-row"><th scope="row">زمینه فرهنگی/رشدی</th>{items.map(x => <td key={x.slug}>{dsmItems[x.slug]?.context_considerations || "ثبت نشده"}</td>)}</tr>
              <tr className="compare-dsm-row"><th scope="row">نکته امتحانی MASTER</th>{items.map(x => <td key={x.slug}>{dsmItems[x.slug]?.exam_tip || "ثبت نشده"}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
