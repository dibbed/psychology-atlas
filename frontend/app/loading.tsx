export default function Loading() {
  return (
    <main className="shell page" style={{ minBlockSize: "calc(100dvh - 160px)" }}>
      <div className="card stack" role="status" aria-label="در حال بارگذاری">
        <div className="meta">در حال بارگذاری</div>
        <div className="pa-skeleton-stack">
          <span className="pa-skeleton-line w-85" aria-hidden="true" />
          <span className="pa-skeleton-line w-60" aria-hidden="true" />
          <span className="pa-skeleton-line w-40" aria-hidden="true" />
        </div>
        <p className="muted" style={{ margin: 0 }}>اطلاعات اطلس در حال آماده‌شدن است…</p>
      </div>
    </main>
  );
}
