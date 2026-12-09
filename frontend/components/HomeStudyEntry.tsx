"use client";

import Link from "next/link";
import { ArrowUpLeft, BookOpen, RotateCcw, Compass, CalendarDays, ClipboardCheck, Network } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { hasToken } from "@/lib/auth";
import { faNumber } from "@/lib/fa";

type RecentTopic = { slug: string; name_fa?: string; name_en?: string; progress_percent: number };
type HomeDashboard = { continue_learning: RecentTopic[]; continue_concepts: RecentTopic[]; review_due: number; streak: number };

export default function HomeStudyEntry() {
  const [state, setState] = useState<"guest" | "loading" | "ready" | "error">("loading");
  const [data, setData] = useState<HomeDashboard | null>(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    if (!hasToken()) { setState("guest"); return () => controller.abort(); }
    setState("loading");
    api<HomeDashboard>("/dashboard/", { signal: controller.signal }, true).then(value => {
      if (!controller.signal.aborted) { setData(value); setState("ready"); }
    }).catch(reason => {
      if (!controller.signal.aborted) setState(reason instanceof ApiError && reason.status === 401 ? "guest" : "error");
    });
    return () => controller.abort();
  }, [retry]);
  const recentDisorder = data?.continue_learning?.[0];
  const recentConcept = data?.continue_concepts?.[0];
  const topic = recentDisorder || recentConcept;
  const href = recentDisorder ? `/disorders/${recentDisorder.slug}` : recentConcept ? `/concepts/${recentConcept.slug}` : "/study";
  return <section className="home-continue" aria-labelledby="home-continue-title">
    <div className="home-continue-top"><div><span className="eyebrow">{state === "guest" ? "شروع بدون حساب" : "مسیر شخصی"}</span><h2 id="home-continue-title">{state === "guest" ? "امروز چه چیزی می‌خواهی یاد بگیری؟" : "ادامهٔ یادگیری"}</h2></div><BookOpen size={20} aria-hidden="true" /></div>
    {state === "loading" && (
      <div className="pa-skeleton-stack" role="status" aria-label="در حال دریافت مسیر مطالعه">
        <span className="pa-skeleton-line w-85" aria-hidden="true" />
        <span className="pa-skeleton-line w-60" aria-hidden="true" />
        <span className="pa-skeleton-line w-40" aria-hidden="true" />
      </div>
    )}
    {state === "guest" && (
      <div className="home-continue-guest">
        <div className="guest-entry-grid">
          {[
            { href: "/concepts", icon: Compass, label: "کاوش دانش" },
            { href: "/practice", icon: ClipboardCheck, label: "تمرین آموزشی" },
            { href: "/map", icon: Network, label: "نقشهٔ ارتباطات" },
            { href: "/study", icon: CalendarDays, label: "شروع یادگیری" },
          ].map(({ href, icon: Icon, label }) => <Link key={href} href={href} prefetch={false}><Icon size={21} aria-hidden="true" /><strong>{label}</strong></Link>)}
        </div>
        <p className="muted">مرور عمومی بدون حساب در دسترس است. برای ثبت پیشرفت و برنامهٔ شخصی وارد شو.</p>
        <div className="actions"><Link className="button" href="/login">ورود به حساب</Link><Link href="/register" className="button">ساخت حساب</Link></div>
      </div>
    )}
    {state === "error" && <><p role="alert">مسیر شخصی اکنون در دسترس نیست.</p><div className="actions"><button type="button" className="button" onClick={() => setRetry(value => value + 1)}>تلاش دوباره</button><Link href="/study" className="button">رفتن به مرکز مطالعه</Link></div></>}
    {state === "ready" && data && <div className="home-continue-body">
      <div className="home-continue-feature">
        <span className="home-feature-label">{topic ? "موضوعی برای ادامهٔ مطالعه" : "شروع مسیر مطالعه"}</span>
        <h3>{topic ? topic.name_fa || topic.name_en : "یک موضوع را انتخاب و مطالعه را آغاز کن"}</h3>
        <p>{topic ? "به مطالعهٔ این موضوع برگرد یا برای مرورهای امروز به مرکز مطالعه برو." : "از اطلس کاوش کن؛ بعد مرور و تمرین‌ها در مسیر شخصی‌ات ثبت می‌شوند."}</p>
        {topic && <div className="home-topic-progress"><label htmlFor="home-topic-progress">پیشرفت ثبت‌شدهٔ همین موضوع: {faNumber(topic.progress_percent)}٪</label><progress id="home-topic-progress" max={100} value={Math.min(100, Math.max(0, topic.progress_percent))} /></div>}
        <Link href={href} className="button primary">{topic ? "ادامهٔ مطالعه" : "شروع مطالعه"} <ArrowUpLeft size={16} aria-hidden="true" /></Link>
      </div>
      <div className="home-continue-meta"><span><RotateCcw size={17} aria-hidden="true" /><strong>{faNumber(data.review_due)}</strong> فلش‌کارت موعدرسیده</span><Link href="/flashcards">باز کردن صف مرور <ArrowUpLeft size={15} aria-hidden="true" /></Link></div>
      <div className="home-member-actions"><span>{faNumber(data.streak)} روز زنجیرهٔ مطالعه</span><Link href="/study">برنامهٔ امروز</Link><Link href="/dashboard">فضای من</Link></div>
    </div>}
  </section>;
}
