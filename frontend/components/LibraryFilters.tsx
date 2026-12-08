"use client";

import Link from "next/link";
import type { LibraryDomain } from "@/lib/libraryFilter";

const labels = { all: "همه", disorders: "اختلالات", concepts: "مفاهیم", therapies: "درمان‌ها" } as const;

export default function LibraryFilters({ page, query, domain, counts, onQuery, onDomain }: {
  page: "saved" | "notes";
  query: string;
  domain: LibraryDomain;
  counts: Record<Exclude<LibraryDomain, "all">, number>;
  onQuery: (value: string) => void;
  onDomain: (value: LibraryDomain) => void;
}) {
  const total = counts.disorders + counts.concepts + counts.therapies;
  return <div className="library-workspace-controls">
    <nav className="library-workspace-links" aria-label="کتابخانه شخصی">
      <Link href="/saved" prefetch={false} aria-current={page === "saved" ? "page" : undefined}>ذخیره‌شده‌ها</Link>
      <Link href="/notes" prefetch={false} aria-current={page === "notes" ? "page" : undefined}>یادداشت‌ها</Link>
    </nav>
    <label htmlFor={page + "-query"}>{page === "saved" ? "جست‌وجو در ذخیره‌شده‌ها" : "جست‌وجو در یادداشت‌ها"}</label>
    <input id={page + "-query"} className="search" type="search" value={query} onChange={event => onQuery(event.target.value)} placeholder={page === "saved" ? "نام موضوع…" : "موضوع یا متن یادداشت…"} />
    <div className="library-domain-buttons" role="group" aria-label="نوع موضوع">
      {(["all", "disorders", "concepts", "therapies"] as const).map(key => <button key={key} type="button" className="chip" aria-pressed={domain === key} onClick={() => onDomain(key)}>{labels[key]} <span>{(key === "all" ? total : counts[key]).toLocaleString("fa-IR")}</span></button>)}
    </div>
    <span className="muted small" role="status">{(domain === "all" ? total : counts[domain]).toLocaleString("fa-IR")} مورد مطابق انتخاب</span>
  </div>;
}
