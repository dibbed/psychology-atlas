// Run against an isolated production build and a disposable database.
const assert = require("node:assert/strict");
const { chromium, firefox, webkit } = require("playwright");

const origin = process.env.UI_QA_ORIGIN;
const api = process.env.UI_QA_API_ORIGIN;
const engine = process.env.UI_QA_BROWSER || "chromium";
const emptyDsm = process.env.UI_QA_EMPTY_DSM === "1";
assert.equal(process.env.UI_QA_DISPOSABLE, "1", "Use a disposable QA database.");
assert(origin && api && [origin, api].every(value => new URL(value).hostname === "127.0.0.1"));
assert({ chromium, firefox, webkit }[engine], "Unsupported browser engine.");

async function get(path) {
  const response = await fetch(api + path);
  assert(response.ok, `Missing QA data ${path}: ${response.status}`);
  return response.json();
}

async function fits(page) {
  const size = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }));
  assert(size.scroll <= size.viewport, JSON.stringify(size));
}

async function choosePath() {
  const graph = await get("/concept-map/");
  const eligible = graph.edges.filter(edge => !["dsm_nearby", "brain_part_of"].includes(edge.kind) && edge.source !== edge.target);
  const preferred = eligible.filter(edge => edge.sources?.length);
  assert(preferred.length, "A reviewed QA fixture with graph relation sources is required.");
  for (const edge of preferred.slice(0, 20)) {
    const params = new URLSearchParams({ from: edge.target, to: edge.source });
    const result = await get("/concept-map/path/?" + params);
    if (result.found && result.edges.some(item => item.sources?.length)) return result;
  }
  throw new Error("No suitable sourced path in the QA fixture.");
}

async function main() {
  const expected = emptyDsm ? null : await choosePath();
  const browser = await { chromium, firefox, webkit }[engine].launch();
  try {
    for (const [width, colorScheme] of [[320, "light"], [1440, "dark"]]) {
      const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme });
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      try {
        if (emptyDsm) {
          const response = await page.goto(origin + "/map?scope=dsm&scope=atlas");
          assert.equal(response.status(), 200);
          await page.getByRole("heading", { name: "نقشهٔ مرجع DSM در دسترس نیست" }).waitFor();
          assert.equal(await page.getByRole("link", { name: "بازگشت به نقشهٔ اطلس" }).getAttribute("href"), "/map");
          await fits(page);
          console.log(`PASS empty DSM map ${engine} ${width} ${colorScheme}`);
        } else {
          await page.goto(origin + "/dsm");
          const toc = page.getByRole("navigation", { name: "دسترسی سریع به بخش‌های مرجع" });
          await toc.waitFor();
          const links = toc.getByRole("link");
          assert.equal(await links.count(), 6);
          for (let i = 0; i < 6; i++) {
            const link = links.nth(i);
            const fragment = await link.getAttribute("href");
            await link.focus();
            await page.keyboard.press("Enter");
            await page.waitForURL(url => url.hash === fragment);
            const target = page.locator(fragment);
            await target.waitFor();
            await page.waitForFunction(id => {
              const rect = document.querySelector(id).getBoundingClientRect();
              const header = document.querySelector(".site-header");
              return rect.top >= (header?.getBoundingClientRect().bottom || 0) - 2 && rect.top < innerHeight;
            }, fragment);
            assert.equal(await target.evaluate(node => document.activeElement === node), true, fragment + " receives keyboard focus");
          }
          await fits(page);
          console.log(`PASS DSM section links ${engine} ${width} ${colorScheme}`);

          await page.goto(origin + "/map");
          const disclosure = page.locator(".map-path-tool > summary");
          await disclosure.waitFor();
          await disclosure.focus();
          await page.keyboard.press("Enter");
          const controls = page.locator(".graph-path-controls");
          await controls.waitFor();
          await controls.getByLabel("شروع", { exact: true }).selectOption(expected.from);
          await controls.getByLabel("پایان", { exact: true }).selectOption(expected.to);
          await controls.getByRole("button", { name: "پیدا کردن مسیر" }).focus();
          await page.keyboard.press("Enter");
          const chain = page.getByRole("list", { name: "گره‌ها و رابطه‌های مسیر به‌ترتیب" });
          await chain.waitFor();
          const steps = chain.locator(":scope > li");
          assert.equal(await steps.count(), expected.nodes.length);
          for (let i = 0; i < expected.nodes.length; i++) {
            const step = steps.nth(i);
            assert.equal(await step.locator(":scope > a").getAttribute("href"), expected.nodes[i].href);
            const edge = expected.edges[i];
            if (!edge) continue;
            const relation = step.locator(".graph-path-edge");
            assert(await relation.isVisible());
            if (edge.traversal_direction === "reverse") assert.match(await relation.innerText(), /حرکت معکوس/);
            if (edge.explanation) assert.equal(await relation.locator(":scope > p").textContent(), edge.explanation);
            if (edge.sources?.length) {
              const summary = relation.locator("summary");
              await summary.focus();
              await page.keyboard.press("Enter");
              const items = relation.locator("ul > li");
              assert.equal(await items.count(), edge.sources.length);
              for (let j = 0; j < edge.sources.length; j++) {
                const source = edge.sources[j];
                assert((await items.nth(j).innerText()).includes(source.title || source.organization || "منبع بدون عنوان"));
                assert(await items.nth(j).isVisible());
              }
            } else {
              assert.match(await relation.innerText(), /منبعی برای این پیوند نمایش داده نشده/);
            }
          }
          const chainWidth = await chain.evaluate(node => ({ scroll: node.scrollWidth, client: node.clientWidth }));
          assert(chainWidth.scroll <= chainWidth.client + 1, JSON.stringify(chainWidth));
          await fits(page);
          console.log(`PASS graph path and provenance ${engine} ${width} ${colorScheme}`);

          await page.goto(origin + "/map?scope=dsm&scope=atlas");
          const node = page.locator(".dsm-graph-node-list .map-list-node").first();
          await node.waitFor();
          await node.focus();
          await page.keyboard.press("Enter");
          await page.waitForFunction(() => document.querySelector(".dsm-graph-node-list .map-list-node")?.getAttribute("aria-pressed") === "true");
          const filter = page.locator(".dsm-graph-explorer .relation-filter-row button").nth(1);
          await filter.focus();
          await page.keyboard.press("Enter");
          assert.equal(await filter.getAttribute("aria-pressed"), "true");
          await fits(page);
          console.log(`PASS DSM graph keyboard selection ${engine} ${width} ${colorScheme}`);
        }
        assert.deepEqual(errors, [], "Unexpected browser errors");
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
