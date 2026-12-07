// Run against a local production build backed by the disposable QA corpus.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { chromium, firefox, webkit } = require("playwright");

const origin = process.env.UI_QA_ORIGIN;
const api = process.env.UI_QA_API_ORIGIN;
assert.equal(process.env.UI_QA_DISPOSABLE, "1", "Use a disposable QA database. This suite creates learner records.");
assert(origin && api && [origin, api].every(value => new URL(value).hostname === "127.0.0.1"));
const engine = process.env.UI_QA_BROWSER || "chromium";

async function get(path) {
  const response = await fetch(api + path);
  assert(response.ok, `QA fixture is missing ${path}: ${response.status}`);
  return response.json();
}

async function main() {
  const browser = await { chromium, firefox, webkit }[engine].launch();
  const errors = [];
  async function check(name, run, options = {}) {
    const context = await browser.newContext({ viewport: { width: 320, height: 790 }, ...options });
    const page = await context.newPage();
    const runtimeErrors = [];
    page.on("pageerror", error => runtimeErrors.push(error.message));
    try {
      await run(page, context);
      assert.deepEqual(runtimeErrors, [], "Unexpected browser errors");
      console.log(`PASS ${name}`);
    } catch (error) {
      errors.push(name);
      const location = error.stack?.split("\n").find(line => line.includes("frontend_ui_regression.cjs:") && !line.includes("at check "));
      console.error(`FAIL ${name}: ${error.message.split("\n")[0]} ${location?.trim() || ""} ${JSON.stringify(runtimeErrors)}`);
    } finally {
      await context.close();
    }
  }

  try {
    await check("public shell and system dark preference with storage denied", async (page, context) => {
      await context.addInitScript(() => {
        Storage.prototype.getItem = () => { throw new DOMException("Test denies storage", "SecurityError"); };
      });
      await page.goto(origin);
      await page.locator("main h1").waitFor();
      assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
      const skip = page.getByRole("link", { name: "رفتن به محتوای اصلی" });
      await skip.focus();
      await page.keyboard.press("Enter");
      assert.deepEqual(await page.locator("#main-content").evaluate(node => ({
        focused: node === document.activeElement && node.matches(":focus-visible"),
        visibleOutline: getComputedStyle(node).outlineStyle === "solid",
        inset: parseFloat(getComputedStyle(node).outlineOffset) < 0,
      })), { focused: true, visibleOutline: true, inset: true });
    }, { colorScheme: "dark" });

    await check("repeated global search parameter preserves the first search", async page => {
      await page.goto(origin + "/search?q=PHQ-9&q=sleep");
      await page.locator(".results-count").waitFor();
      assert.equal(await page.locator("main input").inputValue(), "PHQ-9");
      await page.goto(origin + "/search");
      const input = page.locator(".global-search-input");
      await input.pressSequentially("PHQ-9");
      await page.waitForURL(url => url.searchParams.get("q") === "PHQ-9");
      await page.locator(".site-header a[href='/search']:visible").first().click();
      await page.waitForURL(url => !url.searchParams.has("q"));
      await page.waitForFunction(() => document.querySelector(".global-search-input").value === "");
      await page.goBack();
      await page.waitForFunction(() => document.querySelector(".global-search-input").value === "PHQ-9");
    });

    await check("DSM URL restores records, page, filters and Back navigation", async page => {
      const first = await get("/dsm/records/?page_size=24");
      const second = await get("/dsm/records/?page=2&page_size=24");
      assert(first.count > 24 && second.results.length > 0, "DSM fixture needs multiple pages");
      const explorer = page.locator(".dsm-explorer");
      const rows = explorer.locator(".dsm-record-row");
      const waitForRecord = masterId => explorer.locator(`[href="/dsm/${masterId}"]`).waitFor();
      await page.goto(origin + "/dsm?page=2");
      await waitForRecord(second.results[0].master_id);
      assert.equal(await rows.count(), second.results.length);
      const expectedPages = Math.ceil(first.count / 24).toLocaleString("fa-IR");
      assert.match(await explorer.locator(".dsm-pagination").innerText(), new RegExp(`۲ از ${expectedPages}`));
      const previous = explorer.getByRole("button", { name: "صفحه قبل" });
      await previous.focus();
      await page.keyboard.press("Enter");
      await waitForRecord(first.results[0].master_id);
      assert.equal(await previous.evaluate(button => button === document.activeElement), true);
      assert.equal(new URL(page.url()).searchParams.has("page"), false);
      await page.goBack();
      await waitForRecord(second.results[0].master_id);
      await page.reload();
      await waitForRecord(second.results[0].master_id);
      await page.locator('.dsm-type-summary [href^="/dsm?type=diagnosis"]').click();
      await explorer.locator(".chip[aria-pressed=true]").filter({ hasText: "تشخیص" }).first().waitFor();
      assert.equal(new URL(page.url()).searchParams.get("type"), "diagnosis");
      assert.equal(new URL(page.url()).searchParams.has("page"), false);
      await explorer.locator(".dsm-pagination").getByText(/صفحه ۱ از/).waitFor();
      await page.goto(origin + "/dsm?q=anxiety&q=sleep&page=999999");
      await page.waitForURL(url => !url.searchParams.has("page"));
      assert.equal(await explorer.getByRole("textbox").inputValue(), "anxiety");
      await explorer.getByRole("combobox").selectOption({ index: 1 });
      await page.waitForURL(url => url.searchParams.has("chapter"));
      await page.goBack();
      await page.waitForURL(url => !url.searchParams.has("chapter"));
      await page.waitForFunction(() => document.querySelector(".dsm-chapter-select").value === "all");
      await explorer.getByRole("textbox").evaluate(input => {
        const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
        for (let index = 0; index < 125; index++) {
          setValue.call(input, "ui-qa-draft-" + index);
          input.dispatchEvent(new Event("input", { bubbles: true }));
        }
      });
      await page.waitForURL(url => url.searchParams.get("q") === "ui-qa-draft-124");
      await explorer.getByText("برای این ترکیب فیلتر نتیجه‌ای پیدا نشد.").waitFor();
    });

    await check("DSM summaries and self-test text meet AA contrast in both themes", async page => {
      await page.goto(origin + "/dsm/DSM5TR-FA-M0002");
      for (const theme of ["light", "dark"]) {
        await page.locator("html").evaluate((root, value) => { root.dataset.theme = value; }, theme);
        for (const selector of [".dsm-detail-summary", ".dsm-self-test li"]) {
          const ratio = await page.locator(selector).first().evaluate(element => {
            const luminance = color => {
              const channels = color.match(/[\d.]+/g).slice(0, 3).map(value => Number(value) / 255);
              const [red, green, blue] = channels.map(value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4);
              return .2126 * red + .7152 * green + .0722 * blue;
            };
            const foreground = luminance(getComputedStyle(element).color);
            let surface = element;
            while (getComputedStyle(surface).backgroundColor === "rgba(0, 0, 0, 0)") surface = surface.parentElement;
            const background = luminance(getComputedStyle(surface).backgroundColor);
            return (Math.max(foreground, background) + .05) / (Math.min(foreground, background) + .05);
          });
          assert(ratio >= 4.5, `${selector} in ${theme} measured ${ratio.toFixed(2)}:1`);
        }
      }
    });

    await check("concept statistics reflow and use Persian category labels", async page => {
      await page.goto(origin + "/concepts");
      const rail = page.locator(".concept-kind-rail");
      assert(await rail.getByText("شناختی", { exact: true }).count());
      const boxes = await rail.evaluate(node => [...node.children].map(card => {
        const { left, right } = card.getBoundingClientRect();
        return left >= 0 && right <= innerWidth;
      }));
      assert(boxes.length > 2 && boxes.every(Boolean));
    });

    await check("study-plan sign-in resumes the requested task and saves a draft", async page => {
      const email = `atlas-ui-qa-${randomUUID()}@example.invalid`;
      const password = `Qa!-${randomUUID()}`;
      await page.goto(origin + "/register");
      await page.locator("#register-email").pressSequentially(email);
      await page.locator("#register-password").pressSequentially(password);
      await page.getByRole("button", { name: "ساخت حساب", exact: true }).click();
      await page.waitForURL(/\/dashboard$/);
      await page.goto(origin + "/login");
      await page.locator("#login-email").waitFor();
      await page.evaluate(() => localStorage.clear());
      await page.goto(origin + "/study/plans/new", { waitUntil: "commit" });
      await page.waitForURL(url => url.searchParams.get("next") === "/study/plans/new");
      await page.locator("#login-email").pressSequentially(email);
      await page.locator("#login-password").pressSequentially(password);
      await page.getByRole("button", { name: "ورود به حساب", exact: true }).click();
      await page.waitForURL(/\/study\/plans\/new$/);
      const name = "برنامهٔ آزمایشی رابط کاربری";
      await page.getByLabel("نام برنامه").pressSequentially(name);
      const catalog = page.waitForResponse(response => new URL(response.url()).pathname === "/api/study/scope-catalog/" && response.ok());
      await page.getByRole("button", { name: "ساخت پیش‌نویس" }).click();
      await page.waitForURL(/\/study\/plans\/\d+$/);
      await page.getByRole("heading", { name, exact: true }).waitFor();
      await catalog;
      await page.reload();
      await page.getByRole("heading", { name, exact: true }).waitFor();
    });

    for (const [prefix, endpoint] of [["theories", "/theories/"], ["psychologists", "/psychologists/"], ["timeline", "/timeline/"]]) {
      await check(`${prefix} sticky tabs remain visible and keyboard operable`, async page => {
        const { results } = await get(endpoint);
        assert(results.length, "Chronology fixture is empty");
        const route = `/${prefix}/${results[0].slug}`;
        await page.goto(origin + route);
        for (const width of [320, 1440]) {
          await page.setViewportSize({ width, height: 580 });
          const tabs = page.getByRole("tablist");
          const first = tabs.getByRole("tab").first();
          await first.focus();
          await page.keyboard.press("Home");
          await tabs.evaluate(bar => {
            const header = document.querySelector(".site-header");
            window.scrollTo(0, window.scrollY + bar.getBoundingClientRect().top - header.getBoundingClientRect().bottom + 24);
          });
          await page.waitForFunction(() => {
            const bar = document.querySelector(".v6-tabs");
            const header = document.querySelector(".site-header");
            return Math.abs(bar.getBoundingClientRect().top - header.getBoundingClientRect().bottom) <= 1;
          }, undefined, { timeout: 5000 });
          await page.keyboard.press("ArrowLeft");
          const second = tabs.getByRole("tab").nth(1);
          assert.equal(await second.getAttribute("aria-selected"), "true");
          assert.equal(await page.evaluate(() => document.activeElement.id), await second.getAttribute("id"));
          assert.equal(await page.getByRole("tabpanel").getAttribute("aria-labelledby"), await second.getAttribute("id"));
          await page.keyboard.press("End");
          const last = tabs.getByRole("tab").last();
          assert.equal(await last.getAttribute("aria-selected"), "true");
          await page.waitForFunction(() => {
            const tab = document.activeElement;
            const rect = tab.getBoundingClientRect();
            return tab.matches('[role="tab"]') && tab.contains(document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2));
          }, undefined, { timeout: 5000 });
          const geometry = await last.evaluate(tab => {
            const rect = tab.getBoundingClientRect();
            const nav = document.querySelector(".site-header").getBoundingClientRect();
            const bar = tab.closest(".tabs");
            const style = getComputedStyle(bar);
            const hit = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
            return { navBottom: nav.bottom, top: rect.top, clickable: tab.contains(hit), mask: style.maskImage, offset: getComputedStyle(tab).outlineOffset };
          });
          assert(geometry.top >= geometry.navBottom - 1, JSON.stringify(geometry));
          assert(geometry.clickable, JSON.stringify(geometry));
          assert.equal(geometry.mask, "none");
          assert.equal(geometry.offset, "-2px");
        }
      });
    }

    for (const route of ["/login", "/register"]) {
      await check(`${route} password reveal stays within its reserved space`, async page => {
        await page.goto(origin + route);
        const input = page.locator(".pa-password-wrap input");
        const toggle = page.locator(".pa-password-toggle");
        const password = "SyntheticLongTestValue!".repeat(8);
        await input.pressSequentially(password);
        await input.focus();
        await page.keyboard.press("Tab");
        assert.equal(await toggle.evaluate(node => node === document.activeElement), true);
        await page.keyboard.press("Space");
        assert.equal(await input.getAttribute("type"), "text");
        assert.equal(await input.inputValue(), password);
        const geometry = await input.evaluate(node => {
          const box = node.getBoundingClientRect();
          const button = node.nextElementSibling.getBoundingClientRect();
          return {
            aligned: button.left >= box.right - parseFloat(getComputedStyle(node).paddingRight) && button.right <= box.right,
            viewport: innerWidth, scroll: document.documentElement.scrollWidth,
          };
        });
        assert(geometry.aligned && geometry.scroll <= geometry.viewport, JSON.stringify(geometry));
        assert.equal(await input.getAttribute("autocomplete"), route === "/login" ? "current-password" : "new-password");
        await page.keyboard.press("Space");
        assert.equal(await input.getAttribute("type"), "password");
        await page.setViewportSize({ width: 390, height: 790 });
        const enlarged = await page.evaluate(() => {
          document.documentElement.style.fontSize = "200%";
          return { width: document.documentElement.scrollWidth, viewport: innerWidth };
        });
        assert(enlarged.width <= enlarged.viewport, JSON.stringify(enlarged));
      });
    }
  } finally {
    await browser.close();
  }
  assert.deepEqual(errors, [], "Frontend regression failures");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
