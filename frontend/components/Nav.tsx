"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookOpenText, ChevronDown, ChevronLeft, GraduationCap, LayoutDashboard, Menu, Search, UserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import ThemeToggle from "@/components/ThemeToggle";
import { api } from "@/lib/api";
import { clearTokens, getRefreshToken, hasToken } from "@/lib/auth";
import { currentLearnerLoginHref, learnerAuthHref } from "@/lib/learnerReturn";

function BrandMark() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" stroke="currentColor" strokeWidth="1.75" />
      <ellipse cx="12" cy="12" rx="8.5" ry="3.8" transform="rotate(-32 12 12)" stroke="currentColor" strokeWidth="1.5" opacity="0.82" />
      <circle cx="12" cy="12" r="2.2" fill="currentColor" />
    </svg>
  );
}

type NavItem = { href: string; label: string };
const atlasGroups: { title: string; items: NavItem[] }[] = [
  { title: "محتوای اطلس", items: [
    { href: "/disorders", label: "اختلالات" }, { href: "/concepts", label: "مفاهیم" },
    { href: "/therapies", label: "درمان‌ها" }, { href: "/dsm", label: "مرجع DSM" },
    { href: "/brain", label: "اطلس مغز" },
    { href: "/assessments", label: "ابزارهای ارزیابی" },
  ] },
  { title: "ارتباط‌ها و تاریخ", items: [
    { href: "/map", label: "نقشه دانش" }, { href: "/psychologists", label: "روان‌شناسان" },
    { href: "/theories", label: "نظریه‌ها" }, { href: "/timeline", label: "خط زمانی" },
    { href: "/compare", label: "مقایسه" },
  ] },
];
const studyItems: NavItem[] = [
  { href: "/study", label: "مرکز مطالعه" }, { href: "/study/plans", label: "برنامه‌ها" },
];
const practiceItems: NavItem[] = [
  { href: "/practice", label: "مرکز تمرین" },
  { href: "/flashcards", label: "فلش‌کارت‌ها" }, { href: "/quizzes", label: "آزمون‌ها" },
  { href: "/cases", label: "کیس‌های بالینی" }, { href: "/cognitive-distortions", label: "تحریف‌های شناختی" },
];
const personalItems: NavItem[] = [
  { href: "/dashboard", label: "داشبورد" }, { href: "/saved", label: "ذخیره‌شده‌ها" },
  { href: "/notes", label: "یادداشت‌ها" }, { href: "/case-analytics", label: "تحلیل کیس‌ها" },
];
const extraRouteLabels: NavItem[] = [
  { href: "/login", label: "ورود به حساب" },
  { href: "/register", label: "ساخت حساب" },
  { href: "/account-recovery", label: "بازیابی حساب" },
  { href: "/search", label: "جست‌وجوی پیشرفته" },
];
const allItems = [...atlasGroups.flatMap(group => group.items), ...studyItems, ...practiceItems, ...personalItems, ...extraRouteLabels];
function active(path: string, href: string) {
  return path === href || path.startsWith(`${href}/`) || (href === "/therapies" && path.startsWith("/techniques/"));
}
function NavList({ items, pathname }: { items: NavItem[]; pathname: string }) {
  const current = [...items].sort((a, b) => b.href.length - a.href.length).find(item => active(pathname, item.href));
  return <>{items.map(item => <Link prefetch={false} key={item.href} href={item.href} aria-current={current?.href === item.href ? (pathname === item.href ? "page" : "location") : undefined} className={current?.href === item.href ? "active" : ""}>{item.label}</Link>)}</>;
}

export default function Nav() {
  const pathname = usePathname();
  const router = useRouter();
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey || event.key.toLowerCase() !== "k" || event.defaultPrevented) return;
      if (document.querySelector("dialog[open]") || (event.target instanceof HTMLElement && (event.target.matches("input, textarea, select") || event.target.isContentEditable))) return;
      event.preventDefault();
      const field = document.querySelector<HTMLInputElement>(".global-search-input");
      if (field) field.focus(); else router.push("/search");
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [router]);
  const [loggedIn, setLoggedIn] = useState(false);
  const atlasRef = useRef<HTMLDetailsElement>(null);
  const mobileRef = useRef<HTMLDetailsElement>(null);
  const accountRef = useRef<HTMLDetailsElement>(null);
  const headerRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = headerRef.current;
    if (!el) return;
    const syncHeight = () => {
      const h = Math.ceil(el.getBoundingClientRect().height);
      if (h > 0) document.documentElement.style.setProperty("--pa-header-h", `${h}px`);
    };
    syncHeight();
    const observer = typeof ResizeObserver === "undefined" ? undefined : new ResizeObserver(syncHeight);
    observer?.observe(el);
    return () => {
      observer?.disconnect();
      document.documentElement.style.removeProperty("--pa-header-h");
    };
  }, [pathname]);
  useEffect(() => {
    const sync = () => setLoggedIn(hasToken());
    sync();
    window.addEventListener("auth-change", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("auth-change", sync); window.removeEventListener("storage", sync); };
  }, []);
  useEffect(() => {
    [atlasRef, mobileRef, accountRef].forEach(ref => { if (ref.current) ref.current.open = false; });
  }, [pathname]);
  useEffect(() => {
    const closeAll = () => [atlasRef, mobileRef, accountRef].forEach(ref => { if (ref.current) ref.current.open = false; });
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      const focusedMenu = [atlasRef, mobileRef, accountRef].find(ref => ref.current?.open && ref.current.contains(document.activeElement));
      closeAll();
      focusedMenu?.current?.querySelector("summary")?.focus();
    };
    const onPointerDown = (event: MouseEvent) => {
      const target = event.target as Node | null;
      if (atlasRef.current?.open && target && !atlasRef.current.contains(target)) atlasRef.current.open = false;
      if (mobileRef.current?.open && target && !mobileRef.current.contains(target)) mobileRef.current.open = false;
      if (accountRef.current?.open && target && !accountRef.current.contains(target)) accountRef.current.open = false;
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, []);

  const current = [...allItems].sort((a, b) => b.href.length - a.href.length).find(item => active(pathname, item.href));
  const inAtlas = atlasGroups.some(group => group.items.some(item => active(pathname, item.href)));
  const inStudy = studyItems.some(item => active(pathname, item.href));
  const inPractice = practiceItems.some(item => active(pathname, item.href));
  const inPersonal = personalItems.some(item => active(pathname, item.href));
  const related = inStudy ? studyItems : inPractice ? practiceItems : inPersonal ? personalItems : [];
  async function signOut() {
    const refresh = getRefreshToken();
    try {
      if (refresh) await api<void>("/auth/logout/", { method: "POST", body: JSON.stringify({ refresh }) }, true);
    } catch {
      // Expired server credentials must not keep the local session visible.
    } finally {
      clearTokens();
      location.href = "/";
    }
  }

  return <header ref={headerRef} className="nav site-nav site-header">
    <a className="skip-link" href="#main-content">رفتن به محتوای اصلی</a>
    <div className="shell site-nav-main">
      <Link prefetch={false} href="/" className="brand site-brand" aria-label="اطلس روان‌شناسی، خانه"><span className="site-brand-symbol" aria-hidden="true"><BrandMark /></span><span>اطلس <em>روان‌شناسی</em></span></Link>
      <nav className="site-primary" aria-label="ناوبری اصلی">
        <details ref={atlasRef} className={`site-menu ${inAtlas ? "active" : ""}`}>
          <summary>کاوش <ChevronDown size={15} aria-hidden="true" /></summary>
          <div className="site-menu-panel site-atlas-menu">{atlasGroups.map(group => <div key={group.title}><span className="site-menu-label">{group.title}</span><NavList items={group.items} pathname={pathname} /></div>)}</div>
        </details>
        <Link prefetch={false} href="/study" className={inStudy ? "active" : ""} aria-current={pathname === "/study" ? "page" : undefined}>مطالعه</Link>
        <Link prefetch={false} href="/practice" className={inPractice ? "active" : ""} aria-current={pathname === "/practice" ? "page" : undefined}>تمرین</Link>
        <Link prefetch={false} href="/dashboard" className={inPersonal ? "active" : ""} aria-current={pathname === "/dashboard" ? "page" : undefined}>فضای من</Link>
      </nav>
      <Link prefetch={false} href="/search" className="site-search-link" aria-keyshortcuts="Control+K Meta+K" aria-label="جست‌وجو در اطلس"><Search size={17} aria-hidden="true" /><span>جست‌وجو در اطلس</span></Link>
      <div className="site-nav-actions">
        <ThemeToggle />
        {loggedIn ? <details ref={accountRef} className="site-account-menu">
          <summary><UserRound size={17} aria-hidden="true" /><span>حساب من</span><ChevronDown size={14} aria-hidden="true" /></summary>
          <div className="site-account-panel"><nav aria-label="حساب و کتابخانهٔ من"><NavList items={personalItems} pathname={pathname} /></nav><button className="site-account-signout" type="button" onClick={signOut}>خروج</button></div>
        </details> : <Link prefetch={false} className="button primary" href={learnerAuthHref("login", pathname)} onClick={event => { if (!event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) { event.preventDefault(); location.href = currentLearnerLoginHref(); } }}>ورود</Link>}
      </div>
      <details ref={mobileRef} className="site-mobile-menu">
        <summary aria-label="باز کردن فهرست بخش‌ها"><Menu size={23} aria-hidden="true" /></summary>
        <nav className="site-mobile-panel" aria-label="ناوبری موبایل">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 10 }}>
            <span className="eyebrow">ناوبری و ظاهر</span>
            <ThemeToggle />
          </div>
          <div className="site-mobile-quick"><Link prefetch={false} href="/">خانه</Link><Link prefetch={false} href="/practice">تمرین</Link><Link prefetch={false} href="/study">مطالعه</Link><Link prefetch={false} href="/dashboard">فضای من</Link></div>
          {atlasGroups.map(group => <section key={group.title}><h2>{group.title}</h2><NavList items={group.items} pathname={pathname} /></section>)}
          <section><h2>مطالعه و برنامه‌ریزی</h2><NavList items={studyItems} pathname={pathname} /></section>
          <section><h2>تمرین فعال</h2><NavList items={practiceItems} pathname={pathname} /></section>
          <section><h2>کتابخانهٔ من</h2><NavList items={personalItems} pathname={pathname} /></section>
          <section><h2>حساب کاربری</h2>{loggedIn ? <button className="site-mobile-signout" type="button" onClick={signOut}>خروج از حساب</button> : <Link prefetch={false} href={learnerAuthHref("login", pathname)} onClick={event => { if (!event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) { event.preventDefault(); location.href = currentLearnerLoginHref(); } }}>ورود به حساب</Link>}</section>
        </nav>
      </details>
    </div>
    {pathname !== "/" && <div className="pa-breadcrumbs-bar"><div className="shell site-subnav-inner">
      <nav className="pa-breadcrumbs" aria-label="مسیر صفحه">
        <Link prefetch={false} href="/">خانه</Link>
        <ChevronLeft size={14} aria-hidden="true" />
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          {inAtlas ? <BookOpenText size={14} aria-hidden="true" /> : inStudy ? <GraduationCap size={14} aria-hidden="true" /> : <LayoutDashboard size={14} aria-hidden="true" />}
          {inAtlas ? "اطلس دانش" : inStudy ? "فضای مطالعه" : inPractice ? "تمرین فعال" : inPersonal ? "فضای شخصی" : "بخش‌ها"}
        </span>
        {current && <><ChevronLeft size={14} aria-hidden="true" /><span aria-current="page">{current.label}</span></>}
      </nav>
      {related.length > 0 && <nav className="site-related" aria-label="بخش‌های مرتبط"><NavList items={related} pathname={pathname} /></nav>}
    </div></div>}
  </header>;
}
