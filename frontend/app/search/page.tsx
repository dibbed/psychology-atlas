import GlobalSearch from "@/components/GlobalSearch";
import Link from "next/link";

export default async function SearchPage({ searchParams }: { searchParams: Promise<{ q?: string | string[] }> }) {
  const { q } = await searchParams;
  return (
    <main className="shell page stack">
      <div>
        <div className="meta">جست‌وجوی اطلس</div>
        <h1 className="section-title" >در کل اطلس جست‌وجو کن.</h1>
        <p className="section-copy">یک عبارت را همزمان میان ساختارهای مغز، ابزارهای ارزیابی، اختلالات، مفاهیم، درمان‌ها، تکنیک‌ها، روان‌شناسان، نظریه‌ها، رویدادهای تاریخی، نشانه‌ها و مرجع DSM جست‌وجو کن.</p>
      </div>
      <nav className="search-example-queries" aria-label="عبارت‌های نمونه"><span className="muted">برای شروع:</span>{["اضطراب", "CBT", "افسردگی", "آمیگدال", "BDI"].map(term => <Link className="chip" key={term} prefetch={false} href={"/search?q=" + encodeURIComponent(term)}>{term}</Link>)}</nav>
      <GlobalSearch initialQuery={(Array.isArray(q) ? q[0] : q) ?? ""} />
    </main>
  );
}
