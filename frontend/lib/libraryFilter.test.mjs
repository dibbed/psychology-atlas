import assert from "node:assert/strict";
import { test } from "node:test";
import { libraryDomainVisible, matchesLibraryText, normalizeLibraryText } from "./libraryFilter.ts";

test("private library search normalizes Persian/Arabic letter variants and whitespace", () => {
  assert.equal(normalizeLibraryText("  روان‌شناسي  كاربردي "), "روان شناسی کاربردی");
  assert.equal(matchesLibraryText("رفتار شناختی CBT", "cbt"), true);
  assert.equal(matchesLibraryText("كتاب روان‌شناسي", "کتاب روان شناسی"), true);
  assert.equal(matchesLibraryText("موضوع دیگر", "اضطراب"), false);
  assert.equal(matchesLibraryText("موضوع دیگر", " "), true);
});

test("domain visibility never changes stored data", () => {
  const keys = ["disorders", "concepts", "therapies"];
  for (const key of keys) {
    assert.equal(libraryDomainVisible("all", key), true);
    for (const domain of keys) assert.equal(libraryDomainVisible(domain, key), domain === key);
  }
});
