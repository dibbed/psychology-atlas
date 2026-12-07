"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { faNumber } from "@/lib/fa";

type PaginationBarProps = {
  page: number;
  totalItems: number;
  pageSize: number;
  itemLabel?: string;
  onPageChange: (nextPage: number) => void;
};

export default function PaginationBar({
  page,
  totalItems,
  pageSize,
  itemLabel = "مورد",
  onPageChange,
}: PaginationBarProps) {
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  if (totalItems <= pageSize) return null;

  const safePage = Math.min(Math.max(1, page), totalPages);
  const start = (safePage - 1) * pageSize + 1;
  const end = Math.min(totalItems, safePage * pageSize);

  return (
    <nav className="pa-pagination" aria-label={`صفحه‌بندی ${itemLabel}`}>
      <p className="muted" style={{ margin: 0, fontSize: "var(--font-size-sm)" }}>
        نمایش <strong>{faNumber(start)}</strong> تا <strong>{faNumber(end)}</strong> از{" "}
        <strong>{faNumber(totalItems)}</strong> {itemLabel}
      </p>
      <div className="pa-pagination-controls">
        <button
          type="button"
          className="pa-page-btn"
          disabled={safePage <= 1}
          onClick={() => onPageChange(safePage - 1)}
        >
          <ChevronRight size={16} aria-hidden="true" />
          صفحهٔ قبل
        </button>
        <span className="muted" style={{ fontSize: "var(--font-size-sm)", paddingInline: 6 }}>
          صفحهٔ {faNumber(safePage)} از {faNumber(totalPages)}
        </span>
        <button
          type="button"
          className="pa-page-btn"
          disabled={safePage >= totalPages}
          onClick={() => onPageChange(safePage + 1)}
        >
          صفحهٔ بعد
          <ChevronLeft size={16} aria-hidden="true" />
        </button>
      </div>
    </nav>
  );
}
