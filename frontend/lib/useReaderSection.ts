"use client";

import { useSearchParams } from "next/navigation";

export function useReaderSection<T extends string>(
  tabs: readonly (readonly [T, string])[],
  fallback: T,
): readonly [T, (next: T) => void] {
  const section = useSearchParams().get("section");
  const active = tabs.find(([id]) => id === section)?.[0] ?? fallback;
  function select(next: T) {
    if (!tabs.some(([id]) => id === next)) return;
    const url = new URL(window.location.href);
    if (next === fallback) url.searchParams.delete("section");
    else url.searchParams.set("section", next);
    if (url.href !== window.location.href) window.history.pushState(null, "", url);
  }
  return [active, select] as const;
}
