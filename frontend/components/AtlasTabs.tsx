"use client";

import { useEffect, useState, type KeyboardEvent } from "react";

type Tab<T extends string> = readonly [T, string];

export default function AtlasTabs<T extends string>({ tabs, active, onChange, label, idPrefix, className = "" }: {
  tabs: readonly Tab<T>[];
  active: T;
  onChange: (next: T) => void;
  label: string;
  idPrefix: string;
  className?: string;
}) {
  const [vertical, setVertical] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(min-width: 1120px)");
    const sync = () => setVertical(media.matches);
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const current = tabs.findIndex(([id]) => id === active);
    let next = current;
    if (event.key === "ArrowLeft" || (vertical && event.key === "ArrowDown")) next = (current + 1) % tabs.length;
    else if (event.key === "ArrowRight" || (vertical && event.key === "ArrowUp")) next = (current - 1 + tabs.length) % tabs.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = tabs.length - 1;
    else return;
    event.preventDefault();
    onChange(tabs[next][0]);
    const tab = event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]')[next];
    tab?.focus({ preventScroll: true });
    tab?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  return <div className={`tabs ${className}`} role="tablist" aria-orientation={vertical ? "vertical" : "horizontal"} aria-label={label} onKeyDown={onKeyDown}>
    {tabs.map(([id, text]) => <button className={`tab ${active === id ? "active" : ""}`} key={id} id={`${idPrefix}-${id}`} type="button" onClick={() => onChange(id)} role="tab" tabIndex={active === id ? 0 : -1} aria-controls={`${idPrefix}-panel`} aria-selected={active === id}>{text}</button>)}
  </div>;
}
