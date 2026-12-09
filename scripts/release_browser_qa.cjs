// CI adapter for the existing page-function harnesses; artifacts contain no database.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { spawn } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const output = process.env.BROWSER_QA_OUTPUT;
assert(output && process.env.SQLITE_PATH && process.env.EMPTY_SQLITE_PATH, "CI validation paths required");
fs.mkdirSync(output, { recursive: true });
const origin = "http://127.0.0.1:3015";
const api = "http://127.0.0.1:8015/api";
const services = new Set();
const report = { sha: process.env.GITHUB_SHA, runtime: "Next production / Django / disposable SQLite / Chromium", harnesses: {}, checks: [], diagnostics: [] };
let browser;
let backend;
let page;
let phase = "startup";
let outageExpected = false;
const check = (ok, label) => { assert(ok, label); report.checks.push(label); };
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const canonical = value => { const url = new URL(value); url.searchParams.delete("_rsc"); url.hash = ""; return url.href; };

function start(command, args, cwd, env, name) {
  const log = fs.openSync(path.join(output, name + ".log"), "a");
  const child = spawn(command, args, { cwd, env: { ...process.env, ...env }, detached: true, stdio: ["ignore", log, log] });
  fs.closeSync(log);
  child.on("error", error => { report.diagnostics.push({ phase: name, kind: "service", text: error.message }); });
  services.add(child);
  return child;
}
function signalProcess(child, signal) {
  try { process.kill(-child.pid, signal); } catch (error) { if (error.code !== "ESRCH") throw error; }
}
async function stop(child) {
  if (!child?.pid || child.exitCode !== null || child.signalCode !== null) { services.delete(child); return; }
  const exited = new Promise(resolve => child.once("exit", resolve));
  try {
    signalProcess(child, "SIGCONT");
    signalProcess(child, "SIGTERM");
    await Promise.race([exited, delay(5000)]);
    if (child.exitCode === null && child.signalCode === null) { signalProcess(child, "SIGKILL"); await exited; }
  } finally { services.delete(child); }
}
async function ready(url, child) {
  const deadline = Date.now() + 60000;
  while (Date.now() < deadline) {
    assert(child.exitCode === null && child.signalCode === null, "Server exited before readiness: " + url);
    try { if ((await fetch(url, { signal: AbortSignal.timeout(2000) })).ok) return; } catch {}
    await delay(250);
  }
  throw new Error("Readiness deadline: " + url);
}
async function startBackend(database = process.env.SQLITE_PATH) {
  backend = start("python", ["manage.py", "runserver", "127.0.0.1:8015", "--noreload"], path.join(root, "backend"), { DB_ENGINE: "sqlite", SQLITE_PATH: database }, "backend");
  await ready(api + "/brain-anatomy/", backend);
}
async function newPage() {
  if (page) await page.context().close();
  const context = await browser.newContext();
  page = await context.newPage();
  page.setDefaultTimeout(15000);
  let navigation = 0;
  const requestNavigation = new WeakMap();
  const requestResponses = new WeakMap();
  const committedAttempts = new Set();
  const pageFailures = [];
  const observedPage = page;
  // Chromium cancels old streams before emitting the next document request.
  for (const method of ["goto", "goBack", "reload"]) {
    const navigate = page[method].bind(page);
    page[method] = (...args) => { navigation++; return navigate(...args); };
  }
  page.on("request", request => {
    if (request.isNavigationRequest() && request.frame() === observedPage.mainFrame()) navigation++;
    requestNavigation.set(request, navigation);
  });
  page.on("framenavigated", frame => {
    if (frame === observedPage.mainFrame() && new URL(frame.url()).origin === origin) {
      const route = canonical(frame.url());
      committedAttempts.add(navigation + ":" + route);
      for (const failure of pageFailures) if (failure.attempt === navigation && canonical(failure.url) === route) failure.committedRoute = true;
      navigation++;
    }
  });
  page.on("pageerror", error => report.diagnostics.push({ phase, kind: "pageerror", text: error.message }));
  page.on("console", message => {
    if (["warning", "error"].includes(message.type())) report.diagnostics.push({ phase, kind: "console", text: message.text(), url: message.location().url, expectedOutage: outageExpected });
  });
  page.on("requestfailed", request => {
    const attempt = requestNavigation.get(request);
    const failure = { phase, kind: "requestfailed", url: request.url(), text: request.failure()?.errorText, prefetch: !!request.headers()["next-router-prefetch"], flight: request.headers().rsc === "1", attempt, expectedOutage: outageExpected, response: requestResponses.get(request), observedRoute: canonical(observedPage.url()), committedRoute: committedAttempts.has(attempt + ":" + canonical(request.url())) };
    pageFailures.push(failure);
    report.diagnostics.push(failure);
  });
  page.on("response", response => {
    requestResponses.set(response.request(), { status: response.status(), contentType: response.headers()["content-type"] || "" });
    if (response.status() >= 400) report.diagnostics.push({ phase, kind: "http", url: response.url(), status: response.status() });
  });
  await page.goto(origin + "/brain");
}
async function goto(route, selector = "main:visible h1") {
  await page.goto(origin + route);
  await page.locator(selector).first().waitFor();
}
async function json(route) {
  const response = await page.request.get(api + route);
  assert(response.ok(), route);
  return response.json();
}

async function main() {
  const { chromium } = require("playwright");
  await startBackend();
  const frontend = start(process.execPath, ["node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", "3015"], path.join(root, "frontend"), {}, "frontend");
  await ready(origin + "/brain", frontend);
  browser = await chromium.launch();
  report.browser = browser.version();
  for (const name of ["brain_browser_checks", "atlas_browser_checks", "atlas_browser_resilience_checks"]) {
    phase = name;
    await newPage();
    const harness = vm.runInThisContext(fs.readFileSync(path.join(__dirname, name + ".js"), "utf8"), { filename: name + ".js" });
    const started = Date.now();
    report.harnesses[name] = { ...await harness(page), durationMs: Date.now() - started };
    console.log(name + ": PASS " + JSON.stringify(report.harnesses[name]));
  }

  phase = "accessibility-real-data";
  await newPage();
  const anatomy = await json("/brain-anatomy/?page_size=300");
  const longest = anatomy.results.reduce((a, b) => a.name_en.length > b.name_en.length ? a : b);
  const graph = await json("/concept-map/");
  report.corpus = { anatomy: anatomy.count, assessments: (await json("/assessments/")).count, graphNodes: graph.nodes.length, graphEdges: graph.edges.length };
  check(report.corpus.anatomy === 87 && report.corpus.assessments === 4, "pinned public entity counts");
  const phqNode = graph.nodes.find(node => node.type === "assessment" && node.slug === "patient-health-questionnaire");
  const routes = ["/brain", "/brain/" + longest.slug, "/assessments", "/assessments/patient-health-questionnaire", "/search?q=PHQ-9", "/map?node=" + encodeURIComponent(phqNode.id)];
  for (const width of [1280, 390, 320]) {
    await page.setViewportSize({ width, height: width === 1280 ? 800 : 844 });
    for (const [index, route] of routes.entries()) {
      await goto(route, route.startsWith("/map") ? ".map-stage h2" : route.startsWith("/search") ? ".results-count" : route === "/brain" ? ".brain-card" : route === "/assessments" ? ".assessment-card" : "main:visible h1");
      const scope = width + "px " + route;
      check(await page.locator("main:visible").count() === 1 && await page.locator("main:visible h1").count() === 1, "landmarks/headings " + scope);
      check(await page.locator("html").getAttribute("lang") === "fa" && await page.locator("html").getAttribute("dir") === "rtl", "Persian RTL " + scope);
      if (route.startsWith("/map")) check(await page.locator('.relation-filter-row button[aria-pressed="true"]').count() === 1, "relation selection has explicit state " + scope);
      if (route.startsWith("/search")) {
        check(await page.getByLabel("جست‌وجوی سراسری اطلس").evaluate(element => element === document.activeElement), "Search entry focus " + scope);
        for (let step = 0; step < 20; step++) {
          await page.keyboard.press("Shift+Tab");
          if (await page.evaluate(() => document.activeElement.classList.contains("skip-link"))) break;
        }
      } else await page.keyboard.press("Tab");
      await page.waitForFunction(() => document.activeElement.classList.contains("skip-link") && getComputedStyle(document.activeElement).outlineStyle !== "none" && document.activeElement.getBoundingClientRect().top >= 0);
      check(true, "visible keyboard focus " + scope);
      if (index === 0) await page.screenshot({ path: path.join(output, "focus-" + width + ".png") });
      await page.keyboard.press("Enter");
      check(await page.evaluate(() => document.activeElement.id === "main-content"), "skip link targets content " + scope);
      const defects = await page.locator("main:visible").evaluate(main => {
        const visible = element => element.checkVisibility();
        const named = element => element.getAttribute("aria-label") || element.getAttribute("aria-labelledby") || element.labels?.length;
        return {
          unlabeled: [...main.querySelectorAll("input:not([type=hidden]), select, textarea")].filter(visible).filter(element => !named(element)).length,
          smallControls: [...main.querySelectorAll("input:not([type=hidden]), select, button")].filter(visible).filter(element => { const rect = element.getBoundingClientRect(); return rect.width < 24 || rect.height < 24; }).length,
          unsafeExternal: [...main.querySelectorAll("a[target=_blank]")].filter(element => !/noopener|noreferrer/.test(element.rel)).length,
          unnamedLinks: [...main.querySelectorAll("a[href]")].filter(visible).filter(element => !(element.textContent.trim() || element.getAttribute("aria-label") || element.querySelector("img[alt]")?.alt)).length,
        };
      });
      check(Object.values(defects).every(value => value === 0), "labels, primary touch targets, named/safe links " + scope + " " + JSON.stringify(defects));
      const summary = page.locator("main:visible details > summary:visible").first();
      if (await summary.count()) {
        await summary.focus();
        const before = await summary.evaluate(element => element.parentElement.open);
        await page.keyboard.press("Enter");
        check(await summary.evaluate(element => element.parentElement.open) !== before, "keyboard disclosure " + scope);
      }
      check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "no horizontal overflow " + scope);
      await page.screenshot({ path: path.join(output, "viewport-" + width + "-" + index + ".png"), fullPage: true });
      fs.writeFileSync(path.join(output, "accessibility-" + width + "-" + index + ".txt"), await page.locator("body").ariaSnapshot());
    }
    await goto("/brain", ".brain-card");
    const menu = page.locator(width === 1280 ? ".site-menu > summary" : ".site-mobile-menu > summary");
    await menu.focus();
    await page.keyboard.press("Enter");
    const nav = page.locator(width === 1280 ? ".site-atlas-menu" : ".site-mobile-panel");
    check(await nav.isVisible(), "keyboard header navigation " + width);
    await nav.locator('a[href="/assessments"]').click();
    await page.locator(".assessment-card").first().waitFor();
    check(new URL(page.url()).pathname === "/assessments", "header route navigation " + width);
  }
  await page.emulateMedia({ reducedMotion: "reduce" });
  await goto("/assessments", ".assessment-card");
  check(await page.locator(".assessment-card").first().evaluate(element => parseFloat(getComputedStyle(element).transitionDuration) <= .01), "Assessment reduced motion");
  await goto("/map", ".map-stage h2");
  check(await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches), "Graph reduced-motion preference");
  await page.getByLabel("جست‌وجوی گره‌های نقشه").fill("zzzz-release-no-match");
  await page.getByText("گرهی مطابق این انتخاب پیدا نشد. عبارت یا فیلترها را تغییر دهید.").waitFor();
  check(await page.locator(".map-list-node").count() === 0, "graph no-results recovery state");
  await goto("/search?q=zzzz-release-no-match", ".results-count");
  await page.getByText("نتیجه‌ای مطابق این عبارت پیدا نشد. نام یا اختصار دیگری را امتحان کنید.").waitFor();
  check(await page.locator('main:visible [role="alert"]').count() === 0, "search no-results is not error");
  const relatedBrain = graph.nodes.find(node => node.type === "brain_anatomy" && node.degree > 0);
  await goto("/map?node=" + encodeURIComponent(relatedBrain.id), ".map-stage h2");
  await page.locator(".relation-filter-row button").last().click();
  check(await page.locator(".relation-filter-row button").first().getAttribute("aria-pressed") === "false" && await page.locator(".relation-filter-row button").last().getAttribute("aria-pressed") === "true", "source-backed relation filter exposes changed selection");

  phase = "supplemental-server-states";
  await newPage();
  for (const domain of ["brain", "assessments"]) {
    process.kill(backend.pid, "SIGSTOP");
    try {
      await page.goto(origin + "/" + domain, { waitUntil: "commit" });
      await page.locator("." + (domain === "brain" ? "brain" : "assessment") + "-loading:visible").first().waitFor();
      check(true, domain + " real server loading state");
    } finally { process.kill(backend.pid, "SIGCONT"); }
    await page.locator("." + (domain === "brain" ? "brain" : "assessment") + "-card").first().waitFor();
    outageExpected = true;
    try {
      await stop(backend);
      await goto("/" + domain, 'main:visible [role="alert"]');
      check(await page.getByRole("link", { name: "تلاش دوباره", exact: true }).count() === 1, domain + " server outage has retry");
    } finally {
      outageExpected = false;
    }
    await startBackend();
    await page.getByRole("link", { name: "تلاش دوباره", exact: true }).click();
    await page.locator("." + (domain === "brain" ? "brain" : "assessment") + "-card").first().waitFor();
    check(true, domain + " retry restores actual publication");
  }
  await stop(backend);
  await startBackend(process.env.EMPTY_SQLITE_PATH);
  for (const [route, text] of [["/brain", "هنوز ساختاری منتشر نشده است"], ["/assessments", "هنوز ابزاری در این مجموعه منتشر نشده است"], ["/map", "نقشه هنوز داده‌ای ندارد."], ["/dsm", "در حال حاضر نسخه‌ای از مرجع DSM برای مرور عمومی در دسترس نیست."], ["/map?scope=dsm", "نقشهٔ مرجع DSM در دسترس نیست"]]) {
    await goto(route);
    await page.getByText(text, { exact: true }).waitFor();
    check(await page.locator('main:visible [role="alert"]').count() === 0, "empty migrated database " + route);
  }
  await stop(backend);
  await startBackend();
  phase = "post-qa-real-data-smoke";
  await newPage();
  for (const route of ["/brain-anatomy/", "/brain-anatomy/amygdala/", "/assessments/", "/assessments/patient-health-questionnaire/"]) { await json(route); check(true, "final API smoke " + route); }
  check((await json("/search/?q=Amygdala")).brain_entities.length > 0, "final Brain Search");
  check((await json("/search/?q=PHQ-9")).assessments.length > 0, "final Assessment Search");
  const finalGraph = await json("/concept-map/");
  check(finalGraph.nodes.some(node => node.type === "brain_anatomy") && finalGraph.nodes.some(node => node.type === "assessment"), "final Graph discovery");
  phase = "v140-experience-entry";
  await newPage();
  for (const width of [320, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await goto("/practice", "main:visible h1");
    for (const target of ["/flashcards", "/quizzes", "/cases", "/cognitive-distortions"]) {
      check(await page.locator('main a[href="' + target + '"]').count() === 1, "practice navigation " + width + " " + target);
    }
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "practice hub fits " + width);
    await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
    // Reduced-motion CSS gives otherwise unanimated elements a nonzero duration.
    // Check actual rendered colors after the style update, not in the old paint frame.
    await page.evaluate(() => { localStorage.setItem("pa-theme", "dark"); document.documentElement.dataset.theme = "dark"; window.dispatchEvent(new Event("pa-theme-change")); });
    await page.mouse.move(1, 1);
    await page.waitForFunction(() => document.documentElement.dataset.theme === "dark" &&
      document.querySelector(".theme-toggle-btn")?.getAttribute("aria-pressed") === "true");
    const card = page.locator(".practice-card").first();
    const surface = token => card.evaluate((el, token) => {
      const probe = document.createElement("span"); probe.style.color = "var(" + token + ")"; el.append(probe);
      const expected = getComputedStyle(probe).color; probe.remove();
      const style = getComputedStyle(el);
      return { actual: style.backgroundColor, expected, hovered: el.matches(":hover"), transitionProperty: style.transitionProperty };
    }, token);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const resting = await surface("--surface");
    check(resting.transitionProperty === "border-color", "practice surface never interpolates across themes " + width);
    check(resting.actual === resting.expected && !resting.hovered, "practice card dark resting surface " + width + " " + JSON.stringify(resting));
    await card.hover();
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const hovered = await surface("--surface-hover");
    check(hovered.actual === hovered.expected && hovered.hovered, "practice card dark hover surface " + width + " " + JSON.stringify(hovered));
    await page.mouse.move(1, 1);
    await page.evaluate(() => { localStorage.setItem("pa-theme", "light"); document.documentElement.dataset.theme = "light"; window.dispatchEvent(new Event("pa-theme-change")); });
  }
  await page.waitForFunction(() => !!document.documentElement.style.getPropertyValue("--pa-header-h"));
  await page.keyboard.press("Control+k");
  await page.waitForURL(url => url.pathname === "/search");
  await page.waitForFunction(() => document.activeElement?.classList.contains("global-search-input"));
  check(true, "keyboard shortcut opens and focuses global search");
  await goto("/search?q=PHQ-9", ".results-count");
  await page.getByLabel("فیلتر بر اساس بخش").selectOption("assessments");
  await page.waitForURL(url => url.searchParams.get("domain") === "assessments");
  await page.locator("#search-assessments").waitFor({state:"visible"});
  await page.locator("#search-brain").waitFor({state:"hidden"});
  check(await page.locator("#search-assessments").isVisible() && !await page.locator("#search-brain").isVisible(), "search filter narrows categories");
  await page.goBack();
  await page.waitForFunction(() => document.querySelector("#search-domain")?.value === "all");
  check(true, "search category follows browser Back");
  await goto("/search?q=zzzz-release-no-match&domain=assessments", ".results-count");
  await page.locator("#search-assessments").waitFor({state:"visible"});
  check(await page.locator("#search-assessments .card.muted").isVisible(), "explicit empty category is not hidden");


  const reader = finalGraph.nodes.find(node => node.type === "concept" && typeof node.slug === "string" && node.slug.length > 0);
  check(!!reader, "real fixture concept for reader history");
  await goto("/concepts/" + encodeURIComponent(reader.slug), '[role="tablist"]');
  await page.waitForFunction(() => document.querySelector('[role="tablist"]')?.getAttribute("aria-orientation") === "vertical");
  const firstReaderTab = page.getByRole("tab").first();
  await firstReaderTab.focus();
  await page.keyboard.press("ArrowDown");
  await page.waitForFunction(() => document.querySelectorAll('[role="tab"]')[1]?.getAttribute("aria-selected") === "true");
  check(await page.getByRole("tab").nth(1).evaluate(el => el === document.activeElement), "vertical reader keyboard focus");
  await page.keyboard.press("Home");
  await page.waitForFunction(() => document.querySelector('[role="tab"]')?.getAttribute("aria-selected") === "true");
  const secondTab = page.getByRole("tab").nth(1);
  await secondTab.click();
  await page.waitForURL(url => !!url.searchParams.get("section"));
  await page.waitForFunction(() => document.querySelectorAll('[role="tab"]')[1]?.getAttribute("aria-selected") === "true");
  const sectionURL = page.url();
  // Next can retain hidden reader trees during history navigation. Inspect the
  // active document, not hidden copies, and reject ambiguous visible headings.
  const readerHeadingLocator = page.locator("#main-content main:visible .concept-detail-header > h1:visible");
  async function activeReaderHeading() {
    await page.waitForFunction(() => {
      const headings = [...document.querySelectorAll("#main-content main .concept-detail-header > h1")];
      return headings.filter(heading => heading.checkVisibility({checkVisibilityCSS:true})).length === 1;
    });
    assert.equal(await readerHeadingLocator.count(), 1, "exactly one visible concept heading");
    return readerHeadingLocator.innerText();
  }
  const readerHeading = await activeReaderHeading();
  await page.reload();
  await page.waitForFunction(() => document.querySelectorAll('[role="tab"]')[1]?.getAttribute("aria-selected") === "true");
  check(page.url() === sectionURL, "reader section survives reload");
  // Native same-document Back can restore the tab from history while Next.js
  // cancels a redundant, already answered Flight stream for the restored URL.
  const readerBackURL = new URL(sectionURL);
  readerBackURL.searchParams.delete("section");
  const readerBackRoute = canonical(readerBackURL.href);
  phase = "v140-reader-history-back";
  await page.goBack();
  await page.waitForURL(url => canonical(url.href) === readerBackRoute);
  await page.waitForFunction(() => document.querySelector('[role="tab"]')?.getAttribute("aria-selected") === "true");
  check(await activeReaderHeading() === readerHeading, "reader Back restores the same record identity");
  await page.waitForLoadState("networkidle");
  check(canonical(page.url()) === readerBackRoute && await page.getByRole("tab").first().getAttribute("aria-selected") === "true", "reader section follows browser Back and settles at the verified route");
  // Annotate only this verified history transition. Retain the raw cancellation
  // in the report; a missing/non-200 response, wrong route, or other error fails.
  for (const item of report.diagnostics) {
    if (item.phase === phase && item.kind === "requestfailed" && item.text === "net::ERR_ABORTED" &&
        item.flight && item.response?.status === 200 && item.response.contentType.startsWith("text/x-component") &&
        new URL(item.url).origin === origin && new URL(item.url).searchParams.has("_rsc") &&
        canonical(item.url) === readerBackRoute && item.observedRoute === readerBackRoute) {
      item.verifiedReaderHistory = true;
    }
  }
  phase = "v140-experience-entry";

  const learnerEmail = "v140-qa-" + require("node:crypto").randomUUID() + "@example.invalid";
  const learnerPassword = "Synthetic-Atlas-QA-2026!";
  await goto("/login?next=%2Fsaved", "#login-email");
  await page.getByRole("link", { name: "ثبت‌نام کن", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/register" && url.searchParams.get("next") === "/saved");
  await page.locator("#register-email").fill(learnerEmail);
  await page.locator("#register-password").fill(learnerPassword);
  await page.getByRole("button", { name: "ساخت حساب", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/saved");
  await page.getByRole("heading", { name: "ذخیره‌شده‌ها", exact: true }).waitFor();
  check(true, "synthetic registration returns to requested learner library");
  await page.locator(".site-account-menu > summary").click();
  check(await page.locator(".site-account-panel a[href='/notes']").isVisible(), "learner account menu exposes notes");
  await page.keyboard.press("Escape");
  check(await page.locator(".site-account-menu > summary").evaluate(el => el === document.activeElement), "account disclosure Escape restores focus");
  await page.locator(".site-account-menu > summary").click();
  await page.locator(".site-nav-actions").getByRole("button", { name: "خروج", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/");
  await goto("/login?next=%2Fnotes", "#login-email");
  await page.locator("#login-email").fill(learnerEmail);
  await page.locator("#login-password").fill(learnerPassword);
  check(await page.locator("#login-email").inputValue() === learnerEmail, "sign-in email persists through client initialization");
  check(await page.locator("#login-password").inputValue() === learnerPassword, "sign-in password remains in its field");
  await page.getByRole("button", { name: "ورود به حساب", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/notes");
  await page.getByRole("heading", { name: "یادداشت‌ها", exact: true }).waitFor();
  check(true, "synthetic sign-in returns to requested learner notes");
  await page.evaluate(() => {
    localStorage.setItem("psych_atlas_access", "invalid-expired-test-token");
    localStorage.setItem("psych_atlas_refresh", "invalid-expired-test-token");
    window.dispatchEvent(new Event("auth-change"));
  });
  await goto("/saved", "main:visible h1");
  await page.waitForURL(url => url.pathname === "/login" && url.searchParams.get("next") === "/saved");
  check(true, "expired learner session returns to sign-in with safe destination");
  await page.getByRole("link", { name: "بازیابی حساب", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/account-recovery" && url.searchParams.get("next") === "/saved");
  await page.getByRole("link", { name: "بازگشت به ورود", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/login" && url.searchParams.get("next") === "/saved");
  check(true, "account recovery back preserves safe learner continuation");
  await page.locator("#login-email").fill(learnerEmail);
  await page.locator("#login-password").fill(learnerPassword);
  await page.getByRole("button", { name: "ورود به حساب", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/saved");
  await page.locator(".library-workspace-controls").waitFor();
  await page.getByRole("button", { name: /مفاهیم/ }).click();
  check(await page.locator(".library-domain-buttons button[aria-pressed=true]").count() === 1, "private library domain selection");
  await page.getByLabel("جست‌وجو در ذخیره‌شده‌ها").fill("عبارت آزمایشی");
  check(!new URL(page.url()).search, "private library query stays outside URL");

  await goto("/study/plans/new", "input[maxlength='180']");
  const draftTitle = "Synthetic v1.4 release QA " + require("node:crypto").randomUUID();
  await page.getByLabel("نام برنامه", { exact: true }).fill(draftTitle);
  check(await page.getByLabel("نام برنامه", { exact: true }).inputValue() === draftTitle, "study draft name survives settings initialization");
  check(!!await page.locator('input[type="date"]').first().inputValue(), "study start date uses the learner settings");
  await page.getByRole("button", { name: "ساخت پیش‌نویس", exact: true }).click();
  await page.waitForURL(url => /^\/study\/plans\/[1-9]\d*$/.test(url.pathname));
  await page.locator(".study-plan-contents").waitFor();
  check(await page.locator(".study-next-step a").count() === 3, "three guided next-step links");
  await page.locator(".study-next-step a").first().click();
  await page.waitForURL(url => url.hash === "#study-plan-capacity");
  check(await page.locator("#study-plan-capacity").isVisible(), "guided step reaches capacity without submission");
  for (const section of ["goal", "capacity", "scope", "schedule"]) {
    check(await page.locator('.study-plan-contents a[href="#study-plan-' + section + '"]').count() === 1, "study plan section " + section);
  }
  await page.setViewportSize({ width: 320, height: 900 });
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "study plan fits Persian 320px");
  check(await page.locator(".study-plan-head h1").evaluate(el => el.scrollWidth <= el.clientWidth), "long study plan title wraps without overflow");
  await page.locator('.study-plan-contents a[href="#study-plan-schedule"]').click();
  await page.waitForURL(url => url.hash === "#study-plan-schedule");
  check(true, "study plan quick section navigation");


  const unexpected = report.diagnostics.filter(item => {
    if (item.phase === "atlas_browser_resilience_checks" && /127\.0\.0\.1:8015\/api\/(search|concept-map)\//.test(item.url || "") && (item.kind === "requestfailed" && /ERR_FAILED|ERR_CONNECTION_REFUSED/.test(item.text) || item.kind === "console" && /net::ERR_|Failed to load resource/.test(item.text))) return false;
    if (item.phase === "supplemental-server-states" && item.expectedOutage && /^http:\/\/127\.0\.0\.1:8015\/api\/system-notice\/?$/.test(item.url || "") && ((item.kind === "requestfailed" && /ERR_CONNECTION_REFUSED/.test(item.text)) || (item.kind === "console" && /Failed to load resource: net::ERR_CONNECTION_REFUSED/.test(item.text)))) return false;
    if (item.kind === "requestfailed" && /ERR_ABORTED/.test(item.text) && (item.prefetch || item.flight && (item.committedRoute || item.verifiedReaderHistory) && item.response?.status === 200 && item.response.contentType.startsWith("text/x-component")) && new URL(item.url).origin === origin && new URL(item.url).searchParams.has("_rsc")) return false;
    if (item.kind === "http" && item.status === 404 && /not-an-approved-entity|v095-unknown-slug/.test(item.url)) return false;
    if (item.kind === "console" && /404 \(Not Found\)/.test(item.text) && /not-an-approved-entity|v095-unknown-slug/.test(item.url || "")) return false;
    return true;
  });
  report.unexpectedDiagnostics = unexpected;
  check(unexpected.length === 0, "no unexpected console/network/hydration/runtime diagnostics: " + JSON.stringify(unexpected));
  report.status = "PASS";
}

main().catch(async error => {
  report.status = "FAIL";
  report.failure = { phase, message: error.message, stack: error.stack, url: page?.url(), focus: await page?.evaluate(() => document.activeElement.outerHTML).catch(() => "unavailable") };
  console.error(error);
  process.exitCode = 1;
  if (page) {
    await page.screenshot({ path: path.join(output, "failure.png"), fullPage: true }).catch(() => {});
    fs.writeFileSync(path.join(output, "failure-accessibility.txt"), await page.locator("body").ariaSnapshot().catch(() => "unavailable"));
  }
}).finally(async () => {
  const cleanupFailure = error => { report.status = "FAIL"; process.exitCode = 1; report.diagnostics.push({ phase: "cleanup", kind: "service", text: error.message }); };
  if (browser) await browser.close().catch(cleanupFailure);
  for (const child of services) await stop(child).catch(cleanupFailure);
  fs.writeFileSync(path.join(output, "report.json"), JSON.stringify(report, null, 2));
  console.log("Browser release QA: " + report.status + "; supplemental assertions: " + report.checks.length);
});
