// Only existing learner routes may be used for post-authentication navigation.
// Do not use this helper for CMS authentication or external redirects.
const origin = "https://atlas.invalid";
const simpleRoutes = new Set([
  "/", "/dashboard", "/saved", "/notes", "/search", "/map", "/compare",
  "/practice", "/study", "/study/plans", "/study/plans/new", "/flashcards",
  "/quizzes", "/cases", "/case-analytics", "/cognitive-distortions",
  "/disorders", "/concepts", "/therapies", "/dsm", "/brain", "/assessments",
  "/psychologists", "/theories", "/timeline",
]);
const detailRoute = /^\/(?:disorders|concepts|therapies|techniques|dsm|brain|assessments|psychologists|theories|timeline|cases|quizzes|case-analytics)\/[\p{L}\p{N}_.~-]+$/u;
const studyRoute = /^\/study\/(?:plans|session)\/[1-9]\d*$/;

export function safeLearnerReturn(value: string | null | undefined): string | null {
  if (!value || value.length > 2048 || !value.startsWith("/") || value.startsWith("//") || /[\u0000-\u0020\u007f\\]/.test(value)) return null;
  try {
    const rawPath = value.split(/[?#]/, 1)[0];
    const parts = rawPath.split("/").map(part => decodeURIComponent(part));
    if (parts.some(part => part === "." || part === ".." || /[/\\%?#\u0000-\u001f\u007f]/.test(part))) return null;
    const pathname = parts.join("/").replace(/\/$/, "") || "/";
    if (!simpleRoutes.has(pathname) && !detailRoute.test(pathname) && !studyRoute.test(pathname)) return null;
    const url = new URL(value, origin);
    if (url.origin !== origin || url.username || url.password) return null;
    return url.pathname + url.search + url.hash;
  } catch {
    return null;
  }
}

export function learnerAuthHref(kind: "login" | "register", target?: string | null): string {
  const next = safeLearnerReturn(target);
  return next ? "/" + kind + "?next=" + encodeURIComponent(next) : "/" + kind;
}

export function currentLearnerLoginHref(): string {
  if (typeof window === "undefined") return "/login";
  return learnerAuthHref("login", window.location.pathname + window.location.search + window.location.hash);
}

export function learnerNextFromSearch(search: string): string | null {
  return safeLearnerReturn(new URLSearchParams(search).get("next"));
}
