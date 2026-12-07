"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { DSM_TYPE_LABELS, dsmTypeLabel, faNumber } from "@/lib/dsm";
import type { DSMDisplayType, DSMOverview, DSMPaginatedRecords } from "@/lib/types";

const DSM_PAGE_SIZE = 24;

const FILTER_TYPES: DSMDisplayType[] = [
  "diagnosis",
  "clinical_attention",
  "research",
  "alternative_model",
  "specifier",
  "reference",
  "structural",
  "code",
  "other",
];

function updateExplorerUrl(values: Record<string, string>, replace = false) {
  const url = new URL(window.location.href);
  if (!("page" in values)) url.searchParams.delete("page");
  for (const [key, value] of Object.entries(values)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  if (url.href === window.location.href) return;
  if (replace) window.history.replaceState(null, "", url);
  else window.history.pushState(null, "", url);
}

export default function DSMExplorer({ overview }: { overview: DSMOverview }) {
  const urlParams = useSearchParams();
  const urlQuery = urlParams.get("q") || "";
  const [query, setQuery] = useState(urlQuery);
  const displayType = FILTER_TYPES.find(type => type === urlParams.get("type")) ?? "all";
  const urlChapter = urlParams.get("chapter");
  const chapter = urlChapter && overview.chapters.some(item => String(item.chapter_number) === urlChapter)
    ? urlChapter : "all";
  const urlPage = urlParams.get("page") || "";
  const pageNumber = Number(urlPage);
  const page = /^[1-9]\d*$/.test(urlPage) && Number.isSafeInteger(pageNumber) ? pageNumber : 1;
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{
    key: string;
    data?: DSMPaginatedRecords;
    error?: string;
  } | null>(null);

  const filters = new URLSearchParams({ page: String(page), page_size: String(DSM_PAGE_SIZE) });
  const trimmed = urlQuery.trim();
  if (trimmed) filters.set("q", trimmed);
  if (displayType !== "all") filters.set("type", displayType);
  if (chapter !== "all") filters.set("chapter", chapter);
  const searchPath = `/dsm/records/?${filters}`;
  const requestKey = `${searchPath}#${retry}`;
  const current = query === urlQuery && result?.key === requestKey ? result : null;
  const loading = current === null;
  const data = current?.data;
  const error = current?.error;
  const canGoBack = page > 1 && !!data?.previous;
  const canGoForward = !!data?.next;

  useEffect(() => setQuery(urlQuery), [urlQuery]);
  useEffect(() => {
    if (query === urlQuery) return;
    const timer = setTimeout(() => updateExplorerUrl({ q: query }, true), 180);
    return () => clearTimeout(timer);
  }, [query, urlQuery]);

  useEffect(() => {
    const controller = new AbortController();
    api<DSMPaginatedRecords>(searchPath, { signal: controller.signal })
      .then(data => {
        if (!controller.signal.aborted) setResult({ key: requestKey, data });
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (page > 1 && reason instanceof ApiError && reason.status === 404) {
          updateExplorerUrl({ page: "" }, true);
          return;
        }
        setResult({ key: requestKey, error: "دریافت داده‌های DSM انجام نشد." });
      });
    return () => controller.abort();
  }, [page, requestKey, searchPath]);

  return (
    <section className="dsm-explorer stack">
      <div className="dsm-controls card">
        <div className="dsm-search-row">
          <div>
            <div className="meta">جست‌وجوی MASTER</div>
            <h2>{faNumber(overview.counts.records)} گره را بر اساس نام، خلاصه، ارزیابی، افتراق و کلیدواژه جست‌وجو کن.</h2>
          </div>
          <input
            className="search dsm-search"
            value={query}
            onChange={event => setQuery(event.target.value)}
            maxLength={255}
            placeholder="مثلاً اضطراب اجتماعی، delirium، افتراق، خواب..."
            aria-label="جست‌وجوی DSM MASTER"
          />
        </div>

        <div className="dsm-filter-grid">
          <div className="dsm-type-filter">
            <button className={`chip ${displayType === "all" ? "active" : ""}`} aria-pressed={displayType === "all"} onClick={() => updateExplorerUrl({ type: "", q: query })}>همه · {faNumber(overview.counts.records)}</button>
            {FILTER_TYPES.map(type => {
              const count = overview.counts.types[type] || 0;
              if (!count) return null;
              return (
                <button className={`chip ${displayType === type ? "active" : ""}`} aria-pressed={displayType === type} onClick={() => updateExplorerUrl({ type, q: query })} key={type}>
                  {DSM_TYPE_LABELS[type]} · {faNumber(count)}
                </button>
              );
            })}
          </div>
          <select className="filter-select dsm-chapter-select" value={chapter} onChange={event => updateExplorerUrl({ chapter: event.target.value === "all" ? "" : event.target.value, q: query })} aria-label="فیلتر فصل DSM">
            <option value="all">همه فصل‌ها</option>
            {overview.chapters.map(item => (
              <option value={item.chapter_number} key={item.chapter_number}>
                فصل {faNumber(item.chapter_number)} · {item.chapter_name_fa} ({faNumber(item.record_count)})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="dsm-results-head">
        <div role="status">
          <strong>{data ? faNumber(data.count) : "..."}</strong>
          <span> نتیجه با حفظ وضعیت طبقه‌بندی</span>
        </div>
        <span className="muted small">تشخیص رسمی، مشخص‌کننده، شرط پژوهشی و کانون توجه بالینی عمداً یکی نشده‌اند.</span>
      </div>

      {loading && <div className="card" role="status"><p>در حال خواندن نمایه DSM MASTER...</p></div>}
      {error && <div className="card error-state"><p role="alert">{error}</p><button className="button" onClick={() => setRetry(value => value + 1)}>تلاش دوباره</button></div>}

      {!loading && data && (
        <>
          <div className="dsm-record-list">
            {data.results.map(record => (
              <Link className={`dsm-record-row dsm-type-${record.display_type}`} href={`/dsm/${encodeURIComponent(record.master_id)}`} key={record.master_id}>
                <div className="dsm-record-index">{record.master_id.replace("DSM5TR-FA-", "")}</div>
                <div className="dsm-record-main">
                  <div className="dsm-record-topline">
                    <span className="dsm-type-label">{dsmTypeLabel(record.display_type)}</span>
                    {record.chapter_number && <span>فصل {faNumber(record.chapter_number)}</span>}
                    {record.group_name && <span>{record.group_name}</span>}
                  </div>
                  <h3>{record.name_fa || record.name_en}</h3>
                  {record.name_en && <div className="latin-label">{record.name_en}</div>}
                  <p>{record.summary}</p>
                </div>
                <div className="dsm-record-aside">
                  {record.linked_disorder && <span className="dsm-atlas-link">متصل به Atlas</span>}
                  <span>{record.specialization_level}</span>
                  <b>←</b>
                </div>
              </Link>
            ))}
            {!data.results.length && <div className="card"><p>برای این ترکیب فیلتر نتیجه‌ای پیدا نشد.</p></div>}
          </div>

        </>
      )}
      <nav className="dsm-pagination" aria-label="صفحه‌بندی DSM">
        <button className="button" aria-disabled={!canGoBack} onClick={() => { if (canGoBack) updateExplorerUrl({ page: page === 2 ? "" : String(page - 1) }); }}>صفحه قبل</button>
        <span role="status">{data && `صفحه ${faNumber(page)} از ${faNumber(Math.max(1, Math.ceil(data.count / DSM_PAGE_SIZE)))}`}</span>
        <button className="button" aria-disabled={!canGoForward} onClick={() => { if (canGoForward) updateExplorerUrl({ page: String(page + 1) }); }}>صفحه بعد</button>
      </nav>
    </section>
  );
}
