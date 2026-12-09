"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Compass, GraduationCap, ClipboardCheck, UserRound } from "lucide-react";

const areas = [
  { href: "/", label: "کاوش", icon: Compass, routes: ["/", "/disorders", "/concepts", "/therapies", "/techniques", "/dsm", "/brain", "/assessments", "/psychologists", "/theories", "/timeline", "/map", "/search", "/compare"] },
  { href: "/study", label: "مطالعه", icon: GraduationCap, routes: ["/study"] },
  { href: "/practice", label: "تمرین", icon: ClipboardCheck, routes: ["/practice", "/flashcards", "/quizzes", "/cases", "/cognitive-distortions"] },
  { href: "/dashboard", label: "فضای من", icon: UserRound, routes: ["/dashboard", "/notes", "/saved", "/case-analytics"] },
];

export default function WorkspaceNavigation() {
  const path = usePathname();
  if (["/login", "/register", "/account-recovery"].includes(path) || path.startsWith("/account/") || path.startsWith("/study/session/")) return null;
  return <nav className="mobile-workspaces" aria-label="فضاهای اصلی موبایل">
    {areas.map(({ href, label, icon: Icon, routes }) => {
      const current = routes.some(route => path === route || (route !== "/" && path.startsWith(route + "/")));
      return <Link key={href} href={href} prefetch={false} aria-current={current ? (path === href ? "page" : "location") : undefined}>
        <Icon size={20} aria-hidden="true" /><span>{label}</span>
      </Link>;
    })}
  </nav>;
}
