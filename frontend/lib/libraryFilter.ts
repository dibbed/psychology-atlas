export const libraryDomains = ["all", "disorders", "concepts", "therapies"] as const;
export type LibraryDomain = typeof libraryDomains[number];
export function normalizeLibraryText(value: string) {
  return value.normalize("NFKC").replace(/[يى]/g, "ی").replace(/ك/g, "ک").replace(/[\u200c\u200d]/g, " ").replace(/\s+/g, " ").trim().toLocaleLowerCase("fa");
}
export function matchesLibraryText(value: string, query: string) {
  return normalizeLibraryText(value).includes(normalizeLibraryText(query));
}
export function libraryDomainVisible(selected: LibraryDomain, domain: Exclude<LibraryDomain, "all">) {
  return selected === "all" || selected === domain;
}
