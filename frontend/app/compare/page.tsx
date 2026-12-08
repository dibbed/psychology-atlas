import Link from "next/link";
import CompareClient from "@/components/CompareClient";
import TherapyCompareClient from "@/components/TherapyCompareClient";

export default async function ComparePage({
  searchParams,
}: {
  searchParams: Promise<{ add?: string; type?: string }>;
}) {
  const { add, type } = await searchParams;
  const therapyMode = type === "therapy";

  return (
    <main className="shell page stack compare-page-v055">
      <header className="compare-page-head">
        <div>
          <div className="meta">مقایسهٔ ساختاریافته</div>
          <h1 className="section-title">
            {therapyMode ? "رویکردهای درمانی را بدون رتبه‌بندی کنار هم ببین." : "الگوهای اختلال را کنار هم ببین."}
          </h1>
          <p className="section-copy">
            {therapyMode
              ? "مقایسهٔ درمان‌ها تنها از داده‌های ساختاریافته و مستند استفاده می‌کند؛ جایگاه بالینی و سطح شواهد نمایش داده می‌شوند اما هیچ «بهترین درمان» یا توصیهٔ شخصی تولید نمی‌شود."
              : "مقایسهٔ اختلالات تنها از داده‌های ساختاریافتهٔ موجود استفاده می‌کند و درصد شباهت ساختگی نمایش نمی‌دهد."}
          </p>
        </div>
        <nav className="compare-domain-switch" aria-label="نوع مقایسه">
          <Link className={`button ${!therapyMode ? "primary" : ""}`} aria-current={!therapyMode ? "page" : undefined} href="/compare">مقایسه اختلالات</Link>
          <Link className={`button ${therapyMode ? "primary" : ""}`} aria-current={therapyMode ? "page" : undefined} href="/compare?type=therapy">مقایسه درمان‌ها</Link>
        </nav>
      </header>
      <p className="muted small">جدول را در نمایشگر کوچک به‌صورت افقی پیمایش کن. علامت تفاوت فقط مقادیر ثبت‌شده را نشان می‌دهد، نه تفاوت بالینی یا میزان شباهت.</p>
      {therapyMode ? <TherapyCompareClient initialSlug={add} /> : <CompareClient initialSlug={add} />}
    </main>
  );
}
