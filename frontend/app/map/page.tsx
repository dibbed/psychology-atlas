import Link from "next/link";
import DSMGraphLoader from "@/components/DSMGraphLoader";
import KnowledgeMapLoader from "@/components/KnowledgeMapLoader";
import { ApiError, publicFetch } from "@/lib/api";
import type { DSMOverview } from "@/lib/types";

type MapPageProps = {
  searchParams: Promise<{ node?: string | string[]; scope?: string | string[] }>;
};

export default async function MapPage({ searchParams }: MapPageProps) {
  const params = await searchParams;
  const first = (value?: string | string[]) => Array.isArray(value) ? value[0] : value;
  const dsmScope = first(params.scope) === "dsm";
  const initialNodeId = first(params.node);

  let dsmOverview: DSMOverview | null = null;
  if (dsmScope) {
    try {
      dsmOverview = await publicFetch<DSMOverview>("/dsm/overview/");
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 404) throw error;
    }
  }
  const nodeCount = dsmOverview?.counts.records ?? 0;

  return (
    <main className="shell page stack graph-page">
      <header className="graph-page-head">
        <div>
          <div className="eyebrow">نقشهٔ دانش</div>
          <h1>{dsmScope ? "ساختار مرجع DSM را دنبال کن." : "رابطه‌ها را ببین، مسیر را دنبال کن."}</h1>
          <p>
            {dsmScope
              ? "این نما فقط پیوندهای ثبت‌شده میان رکوردهای مرجع را نشان می‌دهد. یک گره را انتخاب کن تا رابطه‌هایش را ببینی."
              : "یک گره را انتخاب کن، رابطه‌های مستقیمش را ببین و مسیر کاوشت را ادامه بده. پیوندها از داده‌های ثبت‌شدهٔ اطلس می‌آیند."}
          </p>
          <div className="actions graph-scope-switch">
            <Link className={`button ${!dsmScope ? "primary" : ""}`} href="/map">نقشهٔ اطلس</Link>
            <Link className={`button ${dsmScope ? "primary" : ""}`} href="/map?scope=dsm">نقشهٔ مرجع DSM</Link>
          </div>
        </div>
        <div className="graph-page-note">
          <strong>{dsmScope ? nodeCount.toLocaleString("fa-IR") : "پیوندهای ثبت‌شده"}</strong>
          <span>{dsmScope ? "رکورد مرجع با پیوندهای ثبت‌شده" : "ساختار مغز، ابزار ارزیابی و دامنه‌های بالینی، مفهومی، درمانی و تاریخی"}</span>
        </div>
      </header>
      {dsmScope ? (
        dsmOverview ? <DSMGraphLoader initialNodeId={initialNodeId} /> : (
          <section className="card stack" aria-labelledby="dsm-graph-empty">
            <h2 id="dsm-graph-empty">نقشهٔ مرجع DSM در دسترس نیست</h2>
            <p>در حال حاضر نسخه‌ای از مرجع DSM برای مرور عمومی منتشر نشده است.</p>
            <div className="actions">
              <Link className="button primary" href="/map">بازگشت به نقشهٔ اطلس</Link>
              <Link className="button" href="/dsm">مرجع آموزشی DSM</Link>
            </div>
          </section>
        )
      ) : (
        <KnowledgeMapLoader initialNodeId={initialNodeId} />
      )}
    </main>
  );
}
