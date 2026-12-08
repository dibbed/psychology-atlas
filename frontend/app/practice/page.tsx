import Link from "next/link";
import { ArrowUpLeft, BookOpenCheck, Brain, ClipboardList, Layers3 } from "lucide-react";

const practices = [
  { href: "/flashcards", title: "مرور فلش‌کارت‌ها", copy: "مرورهای موعدرسیده و تکرار فاصله‌دار بر اساس فعالیت خودت.", icon: Layers3 },
  { href: "/quizzes", title: "آزمون‌های آموزشی", copy: "آنچه خوانده‌ای را با سؤال و بازخورد آموزشی مرور کن.", icon: ClipboardList },
  { href: "/cases", title: "کیس‌های آموزشی", copy: "تصمیم‌ها را در مسیرهای تمرینی و مرحله‌به‌مرحله بررسی کن.", icon: BookOpenCheck },
  { href: "/cognitive-distortions", title: "تحریف‌های شناختی", copy: "الگوهای استدلال را در نمونه‌های آموزشی تشخیص بده.", icon: Brain },
] as const;

export default function PracticePage() {
  return <main className="shell page practice-page">
    <header className="practice-intro">
      <div className="eyebrow">تمرین فعال</div>
      <h1 className="section-title">دانشت را با تمرین مرور کن.</h1>
      <p className="section-copy">یک روش تمرین انتخاب کن. تمرین‌ها برای یادگیری هستند، نه تشخیص یا سنجش صلاحیت بالینی.</p>
    </header>
    <div className="practice-grid">
      {practices.map(({ href, title, copy, icon: Icon }) => <Link prefetch={false} key={href} href={href} className="practice-card">
        <span className="practice-icon"><Icon size={24} aria-hidden="true" /></span>
        <div className="practice-card-copy"><h2>{title}</h2><p>{copy}</p>
          <span className="practice-action">باز کردن تمرین <ArrowUpLeft size={16} aria-hidden="true" /></span>
        </div>
      </Link>)}
    </div>
    <section className="practice-next"><div><h2>برای تمرین برنامه داری؟</h2><p>مرورهای امروز و جلسه‌های شخصی را در مرکز مطالعه ببین.</p></div><div className="actions"><Link prefetch={false} href="/study" className="button primary">مرکز مطالعه</Link><Link prefetch={false} href="/dashboard" className="button">فضای من</Link></div></section>
  </main>;
}
