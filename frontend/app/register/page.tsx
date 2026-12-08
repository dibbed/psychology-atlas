"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { BookOpenCheck, CheckCircle2, Eye, EyeOff, UserPlus } from "lucide-react";
import { API_URL } from "@/lib/api";
import { setTokens } from "@/lib/auth";
import { learnerAuthHref, learnerNextFromSearch } from "@/lib/learnerReturn";

export default function RegisterPage() {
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
      const response = await fetch(`${API_URL}/auth/register/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim().toLowerCase(), password })
      });
      if (!response.ok) {
        setError("ثبت‌نام انجام نشد. ایمیل و رمز عبور را بررسی کن. رمز عبور باید حداقل ۸ کاراکتر و به‌اندازه کافی امن باشد.");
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
      <section className="pa-auth-aside" aria-label="امکانات حساب کاربری">
        <div className="eyebrow"><BookOpenCheck size={16} aria-hidden="true" /> حساب یادگیری رایگان</div>
        <h2 style={{ margin: 0, fontSize: "var(--font-size-h2)" }}>پیشرفت مطالعه‌ات را ماندگار کن</h2>
        <p className="muted" style={{ margin: 0 }}>
          با ساخت حساب کاربری می‌توانی برنامه‌های مطالعه بسازی، فلش‌کارت‌ها را طبق الگوریتم مرور فاصله‌دار تمرین کنی و کیس‌های بالینی را گام‌به‌گام ثبت کنی.
        </p>
        <ul className="pa-auth-points">
          <li><CheckCircle2 size={18} aria-hidden="true" style={{ color: "var(--accent)", flexShrink: 0, marginTop: 2 }} /><span>رمز عبور باید حداقل ۸ کاراکتر و به‌دور از عبارات ساده‌شونده باشد.</span></li>
          <li><CheckCircle2 size={18} aria-hidden="true" style={{ color: "var(--accent)", flexShrink: 0, marginTop: 2 }} /><span>مسیر مطالعه تنها از پیشرفت واقعی شما محاسبه می‌شود.</span></li>
        </ul>
      </section>

      <form className="form card pa-auth-card" aria-busy={!ready || busy} onSubmit={submit}>
        <div><div className="meta"><UserPlus size={14} aria-hidden="true" style={{ display: "inline", verticalAlign: "-2px", marginInlineEnd: 6 }} />ساخت حساب</div><h1>اطلس خودت را شروع کن</h1></div>
        <div className="field"><label htmlFor="register-email">ایمیل</label><input id="register-email" type="email" dir="ltr" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} disabled={!ready || busy} /></div>
        <div className="field">
          <label htmlFor="register-password">رمز عبور</label>
          <div className="pa-password-wrap" dir="ltr">
            <input id="register-password" type={showPassword ? "text" : "password"} dir="ltr" autoComplete="new-password" minLength={8} required value={password} onChange={e => setPassword(e.target.value)} disabled={!ready || busy} />
            <button type="button" className="pa-password-toggle" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? "پنهان کردن گذرواژه" : "نمایش گذرواژه"}>
              {showPassword ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button primary" disabled={!ready || busy}>{busy ? "در حال ساخت حساب..." : "ساخت حساب"}</button>
        <p className="muted" style={{ fontSize: "var(--font-size-sm)", margin: 0 }}>قبلاً ثبت‌نام کرده‌ای؟ <Link href={learnerAuthHref("login", next)}>وارد شو</Link></p>
      </form>
    </main>
  );
}
