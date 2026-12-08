"use client";

import Link from "next/link";
import { BookOpenCheck, CheckCircle2, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { setTokens } from "@/lib/auth";
import { learnerAuthHref, learnerNextFromSearch } from "@/lib/learnerReturn";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [next, setNext] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setNext(learnerNextFromSearch(window.location.search));
    setReady(true);
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready || busy) return;
    setError("");
    setBusy(true);
    try {
      const response = await fetch(`${API_URL}/auth/login/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: email.trim().toLowerCase(), password })
      });
      if (!response.ok) {
        setError("ایمیل یا رمز عبور نادرست است.");
        return;
      }
      const data = await response.json();
      setTokens(data.access, data.refresh);
      location.href = learnerNextFromSearch(window.location.search) || "/dashboard";
    } catch {
      setError("ارتباط با سرور برقرار نشد. دوباره تلاش کن.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell page pa-auth-shell">
      <section className="pa-auth-aside" aria-label="معرفی فضای کار یادگیری">
        <div className="eyebrow"><BookOpenCheck size={16} aria-hidden="true" /> اطلس روان‌شناسی</div>
        <h2 style={{ margin: 0, fontSize: "var(--font-size-h2)" }}>فضای یادگیری علمی و مرور مستمر</h2>
        <p className="muted" style={{ margin: 0 }}>
          با ورود به حساب، مسیر مطالعهٔ خودکار، فلش‌کارت‌های مرور فاصله‌دار، یادداشت‌های خصوصی و تاریخچهٔ تمرین‌های بالینی خود را در یک محیط یکپارچه دنبال کن.
        </p>
        <ul className="pa-auth-points">
          <li><CheckCircle2 size={18} aria-hidden="true" style={{ color: "var(--accent)", flexShrink: 0, marginTop: 2 }} /><span>یادداشت‌ها و ذخیره‌شده‌ها تنها در حساب کاربری شما نگهداری می‌شوند.</span></li>
          <li><CheckCircle2 size={18} aria-hidden="true" style={{ color: "var(--accent)", flexShrink: 0, marginTop: 2 }} /><span>امکان کاوش بدون حساب برای تمام اختلالات، مفاهیم و منابع علمی برقرار است.</span></li>
          <li><CheckCircle2 size={18} aria-hidden="true" style={{ color: "var(--accent)", flexShrink: 0, marginTop: 2 }} /><span>محتوای آموزشی است و جایگزین ارزیابی یا درمان بالینی نیست.</span></li>
        </ul>
        <div className="actions">
          <Link className="button secondary" href="/disorders">مرور اختلالات بدون ورود</Link>
          <Link className="button ghost" href="/map">نقشه دانش</Link>
        </div>
      </section>

      <form className="form card pa-auth-card" aria-busy={!ready || busy} onSubmit={submit}>
        <div><div className="meta"><LockKeyhole size={14} aria-hidden="true" style={{ display: "inline", verticalAlign: "-2px", marginInlineEnd: 6 }} />حساب کاربری</div><h1>ورود</h1></div>
        <div className="field"><label htmlFor="login-email">ایمیل</label><input id="login-email" type="email" dir="ltr" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} disabled={!ready || busy} /></div>
        <div className="field">
          <label htmlFor="login-password">رمز عبور</label>
          <div className="pa-password-wrap" dir="ltr">
            <input id="login-password" type={showPassword ? "text" : "password"} dir="ltr" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} disabled={!ready || busy} />
            <button type="button" className="pa-password-toggle" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? "پنهان کردن گذرواژه" : "نمایش گذرواژه"}>
              {showPassword ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>
        <Link className="text-link" href={next ? "/account-recovery?next=" + encodeURIComponent(next) : "/account-recovery"}>بازیابی حساب</Link>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button primary" disabled={!ready || busy}>{busy ? "در حال ورود..." : "ورود به حساب"}</button>
        <p className="muted" style={{ fontSize: "var(--font-size-sm)", margin: 0 }}>حساب نداری؟ <Link href={learnerAuthHref("register", next)}>ثبت‌نام کن</Link></p>
      </form>
    </main>
  );
}
