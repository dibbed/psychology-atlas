import Link from "next/link";
import { Suspense } from "react";
import { ArrowUpLeft, BookOpenText, Brain, CalendarDays, ClipboardList, Cpu, Layers3, Network, Search, Sparkles } from "lucide-react";
import HomeStudyEntry from "@/components/HomeStudyEntry";
import { publicFetch } from "@/lib/api";
import type { AtlasOverview } from "@/lib/types";

const fa = (value: number) => value.toLocaleString("fa-IR");
const pathways = [
  { href: "/disorders", title: "اختلالات", description: "از نشانه و افتراق تا پیوندهای مفهومی", icon: Brain, accent: "sage" },
  { href: "/concepts", title: "مفاهیم", description: "تعریف، مثال و رابطه با دانش بالینی", icon: Layers3, accent: "violet" },
  { href: "/therapies", title: "درمان‌ها", description: "رویکردها، تکنیک‌ها و زمینهٔ شواهد", icon: BookOpenText, accent: "blue" },
  { href: "/dsm", title: "مرجع DSM", description: "ساختار فصل‌ها و ملاک‌های طبقه‌بندی", icon: ClipboardList, accent: "sage" },
  { href: "/brain", title: "اطلس مغز", description: "ناحیه‌های عصبی، کارکردها و پیوندها", icon: Cpu, accent: "violet" },
  { href: "/assessments", title: "ابزارهای ارزیابی", description: "مقیاس‌های معتبر و حدود کاربرد", icon: Network, accent: "blue" },
] as const;

const quickQueries = ["اضطراب", "CBT", "افسردگی", "آمیگدال", "BDI"];

function KnowledgeConstellation() {
  return (
    <svg
      className="home-map-svg"
      viewBox="0 0 320 190"
      width="320"
      height="190"
      role="img"
      aria-hidden="true"
    >
      <g stroke="currentColor" strokeOpacity="0.28" strokeWidth="1.5">
        <line x1="160" y1="95" x2="62" y2="42" />
        <line x1="160" y1="95" x2="258" y2="42" />
        <line x1="160" y1="95" x2="54" y2="146" />
        <line x1="160" y1="95" x2="264" y2="146" />
        <line x1="160" y1="95" x2="160" y2="24" />
        <line x1="62" y1="42" x2="160" y2="24" strokeDasharray="3 4" />
        <line x1="258" y1="42" x2="264" y2="146" strokeDasharray="3 4" />
      </g>
      <g fill="var(--surface)" stroke="var(--accent)" strokeWidth="1.6">
        <rect x="114" y="75" width="92" height="40" rx="12" />
        <rect x="20" y="24" width="78" height="32" rx="9" />
        <rect x="220" y="24" width="80" height="32" rx="9" />
        <rect x="14" y="130" width="80" height="32" rx="9" />
        <rect x="224" y="130" width="82" height="32" rx="9" />
        <rect x="116" y="8" width="88" height="30" rx="9" />
      </g>
      <g fill="var(--text)" fontSize="12" fontWeight="600" textAnchor="middle">
        <text x="160" y="99">شبکهٔ دانش</text>
        <text x="59" y="44">اختلالات</text>
        <text x="260" y="44">مفاهیم</text>
        <text x="54" y="150">درمان‌ها</text>
        <text x="265" y="150">تاریخ</text>
        <text x="160" y="27">اطلس مغز</text>
      </g>
    </svg>
  );
}

async function AtlasNumbersSection() {
  const overview = await publicFetch<AtlasOverview>("/atlas-overview/").catch(() => null);
  if (!overview) return null;
  return (
    <div>
      <span><strong>{fa(overview.counts.disorders)}</strong> اختلال فعال</span>
      <span><strong>{fa(overview.counts.concepts)}</strong> مفهوم</span>
      <span><strong>{fa(overview.graph.edges)}</strong> رابطهٔ ثبت‌شده</span>
    </div>
  );
}

export default function Home() {
  return <main className="shell atlas-home">
    <section className="home-welcome">
      <div className="home-welcome-copy">
        <div className="eyebrow"><span className="eyebrow-line" /> اطلس یادگیری روان‌شناسی</div>
        <h1>دانش را به هم وصل کن.<br /><span>یادگیری را ادامه بده.</span></h1>
        <p>از یک مفهوم شروع کن، رابطه‌های مستندش را ببین و آنچه آموخته‌ای را با مرور و تمرین دنبال کن.</p>
        <form action="/search" method="get" role="search" className="home-search-form">
          <label className="pa-sr-only" htmlFor="home-quick-search">جست‌وجو در اطلس روان‌شناسی</label>
          <Search size={19} aria-hidden="true" className="home-search-icon" />
          <input
            id="home-quick-search"
            name="q"
            type="search"
            placeholder="جست‌وجو در اختلالات، مفاهیم، درمان‌ها، مغز و تاریخ…"
            maxLength={120}
          />
          <button type="submit" className="button primary">جست‌وجو</button>
        </form>
        <div className="home-quick-chips" aria-label="جست‌وجوهای پیشنهادی">
          <span>نمونه‌ها:</span>
          {quickQueries.map(term => (
            <Link prefetch={false} key={term} href={`/search?q=${encodeURIComponent(term)}`} className="chip">{term}</Link>
          ))}
        </div>
      </div>
      <aside className="home-orientation" aria-label="راه‌های شروع">
        <span className="home-orientation-mark"><Network size={25} aria-hidden="true" /></span>
        <p>هر موضوع، بخشی از یک شبکهٔ دانش است.</p>
        <div><Link prefetch={false} href="/map">دیدن نقشهٔ دانش <ArrowUpLeft size={16} aria-hidden="true" /></Link><Link prefetch={false} href="/timeline">کاوش تاریخ روان‌شناسی <ArrowUpLeft size={16} aria-hidden="true" /></Link></div>
      </aside>
    </section>

    <div className="home-columns">
      <div className="home-primary-column">
        <HomeStudyEntry />
        <section className="home-section" aria-labelledby="atlas-pathways-title">
          <div className="home-section-heading"><div><span className="eyebrow">کاوش اطلس</span><h2 id="atlas-pathways-title">از کجا می‌خواهی شروع کنی؟</h2><p>مسیرهای اصلی برای ساختن تصویری پیوسته از دانش روان‌شناسی.</p></div><Link prefetch={false} href="/map" className="text-link">همهٔ ارتباط‌ها <ArrowUpLeft size={16} aria-hidden="true" /></Link></div>
          <div className="home-pathways home-pathways-grid">{pathways.map(item => <Link prefetch={false} href={item.href} key={item.href} className={`home-pathway home-pathway-${item.accent}`}><span className="home-pathway-icon"><item.icon size={23} aria-hidden="true" /></span><strong>{item.title}</strong><p>{item.description}</p><span className="home-pathway-action">کاوش <ArrowUpLeft size={16} aria-hidden="true" /></span></Link>)}</div>
        </section>
        <section className="home-map-entry" aria-labelledby="home-map-title">
          <div><span className="eyebrow">نقشهٔ دانش</span><h2 id="home-map-title">فراتر از یک فهرست موضوعی</h2><p>ارتباط میان اختلال، مفهوم، درمان و تاریخ را از داده‌های ساختاریافتهٔ اطلس دنبال کن.</p><Link prefetch={false} href="/map" className="button">باز کردن نقشه <ArrowUpLeft size={16} aria-hidden="true" /></Link></div>
          <KnowledgeConstellation />
        </section>
      </div>
      <aside className="home-side-column" aria-label="ابزارهای یادگیری">
        <section className="home-side-section"><div className="home-side-heading"><CalendarDays size={19} aria-hidden="true" /><h2>مسیر مطالعه</h2></div><p>برنامه، مرور فاصله‌دار و پیشنهادهای توضیح‌پذیر را در یک‌جا ببین.</p><Link prefetch={false} href="/study" className="button primary">رفتن به مرکز مطالعه</Link></section>
        <section className="home-side-section"><div className="home-side-heading"><Sparkles size={19} aria-hidden="true" /><h2>تمرین فعال</h2></div><div className="home-side-links"><Link prefetch={false} href="/practice">همهٔ تمرین‌ها <ArrowUpLeft size={15} /></Link><Link prefetch={false} href="/flashcards">فلش‌کارت‌ها <ArrowUpLeft size={15} /></Link><Link prefetch={false} href="/quizzes">آزمون‌ها <ArrowUpLeft size={15} /></Link><Link prefetch={false} href="/cases">کیس‌های بالینی <ArrowUpLeft size={15} /></Link></div></section>
        <section className="home-side-section home-atlas-numbers" style={{ minBlockSize: 185 }}>
          <div className="home-side-heading"><BookOpenText size={19} aria-hidden="true" /><h2>در اطلس</h2></div>
          <Suspense fallback={<div><span><strong aria-hidden="true">—</strong> اختلال فعال</span><span><strong aria-hidden="true">—</strong> مفهوم</span><span><strong aria-hidden="true">—</strong> رابطهٔ ثبت‌شده</span></div>}>
            <AtlasNumbersSection />
          </Suspense>
          <p>این شمارش‌ها از دادهٔ فعلی اطلس می‌آیند.</p>
        </section>
      </aside>
    </div>
  </main>;
}
