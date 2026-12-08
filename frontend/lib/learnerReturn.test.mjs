import assert from "node:assert/strict";
import { test } from "node:test";
import { safeLearnerReturn, learnerAuthHref, learnerNextFromSearch } from "./learnerReturn.ts";

test("preserves supported learner URLs including queries and fragments", () => {
  for (const route of [
    "/", "/study", "/study/plans/new", "/study/plans/123", "/study/session/42",
    "/disorders/generalized-anxiety", "/concepts/conditioning", "/therapies/cbt",
    "/quizzes/example", "/cases/example", "/case-analytics/example",
    "/saved", "/notes", "/flashcards", "/search?q=CBT", "/map?node=concept%3A1",
    "/dsm?chapter=3#dsm-explorer", "/dsm/DSM-5-TR-001", "/brain/amygdala",
    "/assessments/phq-9", "/practice", "/theories/attachment/",
  ]) assert.equal(safeLearnerReturn(route), route, route);
});

test("rejects external, ambiguous, privileged, malformed and recursive targets", () => {
  for (const route of [
    null, "", "https://evil.invalid/", "//evil.invalid", "/\\evil.invalid",
    "/%2f%2fevil.invalid", "/%5c%5cevil.invalid", "/%252f%252fevil.invalid",
    "/disorders/../admin-console", "/disorders/%2e%2e/admin-console",
    "/disorders/a%2fb", "/disorders/a%5cb", "/disorders/a%00b", "/disorders/%",
    "/admin-console", "/admin-console/content", "/admin/", "/api/private/",
    "/login?next=/study", "/register", "/account-recovery", "/account/two_factor/setup/",
    "/unknown", "/study/session/0", "/study/plans/abc", "/notes\n", "/notes?x=" + "a".repeat(2050),
  ]) assert.equal(safeLearnerReturn(route), null, String(route));
});

test("login and registration retain only validated continuation paths", () => {
  const target = "/search?q=CBT&domain=concept#search-concepts";
  assert.equal(learnerNextFromSearch(new URL(learnerAuthHref("login", target), "https://atlas.invalid").search), target);
  assert.equal(learnerNextFromSearch(new URL(learnerAuthHref("register", target), "https://atlas.invalid").search), target);
  assert.equal(learnerAuthHref("login", "//evil.invalid"), "/login");
  assert.equal(learnerNextFromSearch("?next=%2Fadmin-console"), null);
});
