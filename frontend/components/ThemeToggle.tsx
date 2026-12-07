"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

type Theme = "light" | "dark";

export default function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const [theme, setTheme] = useState<Theme>("light");

  useEffect(() => {
    const sync = () => {
      setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    };
    sync();
    window.addEventListener("pa-theme-change", sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("pa-theme-change", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  function toggle() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("pa-theme", next);
    } catch {}
    window.dispatchEvent(new Event("pa-theme-change"));
  }

  const label = theme === "dark" ? "حالت روشن" : "حالت تیره";

  return (
    <button
      type="button"
      className="theme-toggle-btn"
      onClick={toggle}
      aria-label={`تغییر پوسته به ${label}`}
      aria-pressed={theme === "dark"}
      title={`تغییر پوسته به ${label}`}
    >
      {theme === "dark" ? <Sun size={17} aria-hidden="true" /> : <Moon size={17} aria-hidden="true" />}
      {!compact && <span className="theme-toggle-label">{label}</span>}
    </button>
  );
}
