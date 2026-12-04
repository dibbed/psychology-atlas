import type { EditorialDeadline } from "@/lib/cms";

const labels: Record<EditorialDeadline["status"], string> = {
  not_applicable: "مهلت بررسی موضوعیت ندارد",
  disabled: "هشدار مهلت غیرفعال است",
  unknown: "زمان ارسال معتبر مشخص نیست",
  overdue: "مهلت بررسی گذشته است",
  due_soon: "مهلت بررسی نزدیک است",
  on_track: "در مهلت بررسی",
};

export default function ReviewDeadlineNotice({ deadline }: { deadline?: EditorialDeadline }) {
  if (!deadline) return null;
  return <div data-testid="editorial-deadline" data-status={deadline.status}>
    <p>{labels[deadline.status]}</p>
    {deadline.due_at && <p className="muted">سررسید: <time dateTime={deadline.due_at}>{new Date(deadline.due_at).toLocaleString("fa-IR")}</time></p>}
  </div>;
}
