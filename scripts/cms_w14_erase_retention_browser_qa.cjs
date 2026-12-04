// Real Chromium verification of W14 privacy retention settings, legal hold place/release, and fail-closed erasure preview.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');

function resolvePlaywright() {
  try { return require('playwright'); } catch (e) { if (e.code !== 'MODULE_NOT_FOUND') throw e; }
  for (const name of fs.readdirSync(os.tmpdir())) {
    if (!/^atlas-.*browser-tools/.test(name)) continue;
    const candidate = path.join(os.tmpdir(), name, 'node_modules/playwright');
    if (fs.existsSync(candidate)) return require(candidate);
  }
  return require(path.join(os.tmpdir(), 'atlas-p07-browser-tools/node_modules/playwright'));
}
const { chromium } = resolvePlaywright();

const root = path.resolve(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'atlas-p14-browser-'));
const out = process.env.CMS_QA_OUTPUT || path.join(root, 'qa/w14-erase-retention');
fs.mkdirSync(out, { recursive: true });
const py = process.env.CMS_QA_PYTHON || (process.platform === 'win32' ? path.join(root, 'backend/.venv/Scripts/python.exe') : 'python');
const origin = process.env.CMS_QA_ORIGIN || 'http://127.0.0.1:3000';
const api = process.env.CMS_QA_API_ORIGIN || 'http://127.0.0.1:8000';
assert(new URL(origin).hostname === '127.0.0.1' && new URL(api).hostname === '127.0.0.1');

const env = {
  ...process.env,
  DB_ENGINE: 'sqlite',
  SQLITE_PATH: path.join(tmp, 'cms-journey.sqlite3'),
  SQLITE_TEST_PATH: path.join(tmp, 'tests.sqlite3'),
  CMS_ARTIFACT_ROOT: path.join(tmp, 'private'),
  CMS_QA_PHASE: 'p14',
  NEXT_PUBLIC_API_URL: api + '/api',
  CSRF_TRUSTED_ORIGINS: origin,
  CORS_ALLOWED_ORIGINS: origin,
  DEBUG: '1',
};

const report = { stage: 'W14-02', status: 'RUNNING', checks: [], screenshots: [], errors: [] };
let browser;
const processes = [];

function check(ok, message) {
  assert(ok, message);
  report.checks.push(message);
}

function start(exe, args, cwd, name) {
  const fd = fs.openSync(path.join(tmp, name + '.log'), 'a');
  const proc = spawn(exe, args, { cwd, env, windowsHide: true, stdio: ['ignore', fd, fd] });
  fs.closeSync(fd);
  processes.push(proc);
  return proc;
}

async function ready(url, proc) {
  for (let n = 0; n < 100; n += 1) {
    assert(proc.exitCode === null, 'Owned server exited prematurely');
    try {
      if ((await fetch(url, { signal: AbortSignal.timeout(1500) })).status < 500) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error('Owned readiness timeout: ' + url);
}

async function login(page, user) {
  page.setDefaultTimeout(20000);
  page.on('pageerror', (err) => report.errors.push(String(err)));
  await page.goto(origin + '/admin-console');
  await page.getByLabel('نام کاربری', { exact: true }).fill(user.username);
  await page.getByLabel('گذرواژه', { exact: true }).fill(user.password);
  await page.getByRole('button', { name: 'ادامه با گذرواژه', exact: true }).click();
  await page.getByLabel('روش تأیید').selectOption('recovery');
  await page.getByLabel('کد تأیید', { exact: true }).fill(user.tokens[0]);
  await page.getByRole('button', { name: 'تأیید و ورود', exact: true }).click();
  await page.getByRole('button', { name: 'خروج', exact: true }).waitFor();
}

(async () => {
  try {
    const fixture = JSON.parse(
      execFileSync(py, [path.join(root, 'scripts/cms_browser_fixture.py')], {
        cwd: path.join(root, 'backend'),
        env,
        encoding: 'utf8',
        timeout: 180000,
      })
    );
    const subjectId = JSON.parse(
      execFileSync(
        py,
        [
          '-c',
          [
            'import os, json, sqlite3',
            'from pathlib import Path',
            'c = sqlite3.connect(Path(os.environ["SQLITE_PATH"]).as_uri() + "?mode=ro", uri=True)',
            'row = c.execute("SELECT id FROM auth_user WHERE is_staff = 0 AND is_superuser = 0 ORDER BY id LIMIT 1").fetchone()',
            'print(json.dumps({"id": row[0]}))',
            'c.close()',
          ].join('\n'),
        ],
        { env, encoding: 'utf8' }
      )
    ).id;

    const backend = start(py, ['manage.py', 'runserver', '127.0.0.1:' + new URL(api).port, '--noreload'], path.join(root, 'backend'), 'django');
    await ready(api + '/api/admin/auth/csrf/', backend);
    const next = start(
      process.execPath,
      [path.join(root, 'frontend/node_modules/next/dist/bin/next'), 'start', '-H', '127.0.0.1', '-p', new URL(origin).port],
      path.join(root, 'frontend'),
      'next'
    );
    await ready(origin + '/admin-console', next);

    browser = await chromium.launch({ headless: true, ...(process.platform === 'win32' ? { channel: 'chrome' } : {}) });
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 850 } });
    const page = await ctx.newPage();
    await login(page, fixture.users.owner);

    // 1. Settings Catalog links to Privacy Retention
    await page.goto(origin + '/admin-console/settings');
    await page.getByRole('link', { name: 'مدیریت نگهداری و سرکوب با MFA', exact: true }).click();
    await page.getByRole('heading', { name: /مقدار جاری \(نسخهٔ ۰\)/ }).waitFor();
    check(true, 'Settings catalog links to live privacy retention policy version 0');

    // 2. Preview, MFA update to v1, and MFA rollback to v2
    await page.getByLabel('نگهداری یادداشت‌ها (روز)', { exact: true }).fill('120');
    await page.getByLabel('حداقل پنجرهٔ سرکوب بازیابی پس از پاک‌سازی (روز)', { exact: true }).fill('365');
    const previewRes = page.waitForResponse((r) => r.url().replace(/\/$/, '').endsWith('/settings/privacy-retention/preview') && r.request().method() === 'POST' && !(r.status() >= 300 && r.status() < 400));
    await page.getByRole('button', { name: 'پیش‌نمایش اثر بدون ذخیره', exact: true }).click();
    assert.equal((await previewRes).status(), 200, 'Retention preview must return 200');
    await page.getByRole('heading', { name: 'پیش‌نمایش اثر (بدون تغییر در پایگاه‌داده)', exact: true }).waitFor();

    await page.getByLabel('دلیل تغییر (اجباری)', { exact: true }).fill('تنظیم پنجره نگهداری آزمایشی');
    await page.getByLabel('روش تأیید دومرحله‌ای').selectOption('recovery');
    await page.getByLabel('کد MFA', { exact: true }).fill(fixture.users.owner.tokens[1]);
    await page.getByRole('button', { name: 'ثبت نسخهٔ تازه با MFA', exact: true }).click();
    await page.getByRole('heading', { name: /مقدار جاری \(نسخهٔ ۱\)/ }).waitFor();

    await page.getByRole('button', { name: 'بازگردانی به مقادیر پایه (نسخهٔ ۰)', exact: true }).click();
    await page.getByLabel('کد MFA', { exact: true }).fill(fixture.users.owner.tokens[2]);
    await page.getByRole('button', { name: 'ثبت نسخهٔ تازه با MFA', exact: true }).click();
    await page.getByRole('heading', { name: /مقدار جاری \(نسخهٔ ۲\)/ }).waitFor();
    check(true, 'Privacy retention preview, MFA versioned update, and MFA rollback verified');
    const retShot = path.join(out, 'w14-retention-settings.png');
    await page.screenshot({ path: retShot, fullPage: true });
    report.screenshots.push(retShot);

    // 3. Privacy Console Legal Hold & Fail-Closed Erasure Preview on learner account
    await page.goto(origin + `/admin-console/accounts/${subjectId}/privacy`);
    await page.getByRole('heading', { name: 'نگه‌داری قانونی (Legal Hold) و پاک‌سازی حساب', exact: true }).waitFor();
    await page.getByText(/پاک‌سازی دائمی در سطح تنظیمات سیستم غیرفعال/).waitFor();
    const eraseBtn = page.getByRole('button', { name: 'ارسال درخواست پاک‌سازی کنترل‌شده به صف', exact: true });
    assert.equal(await eraseBtn.isDisabled(), true, 'Erase button must remain disabled when CMS_PRIVACY_ERASE_ENABLED is false');

    const caseUuid = '11111111-2222-4333-8444-555555555555';
    const holdCard = page.locator('[aria-label="وضعیت نگه‌داری قانونی"]');
    await holdCard.getByLabel('شناسهٔ UUID پرونده یا دستور حقوقی', { exact: true }).fill(caseUuid);
    await holdCard.getByLabel('روش تأیید MFA').selectOption('recovery');
    await holdCard.getByLabel('کد MFA', { exact: true }).fill(fixture.users.owner.tokens[3]);
    await holdCard.getByRole('button', { name: 'ثبت نگه‌داری قانونی با MFA', exact: true }).click();
    await page.getByText(/نگه‌داری قانونی فعال:/).waitFor();
    const bodyAfterPlace = await page.locator('body').innerText();
    assert(!bodyAfterPlace.includes(caseUuid), 'Raw case_ref UUID must never be rendered back from saved hold state');

    await holdCard.getByLabel('شناسهٔ UUID پرونده یا دستور حقوقی', { exact: true }).fill(caseUuid);
    await holdCard.getByLabel('روش تأیید MFA').selectOption('recovery');
    await holdCard.getByLabel('کد MFA', { exact: true }).fill(fixture.users.owner.tokens[4]);
    await holdCard.getByRole('button', { name: 'رفع نگه‌داری قانونی با MFA', exact: true }).click();
    await page.getByText(/در حال حاضر نگه‌داری قانونی فعالی برای این کاربر ثبت نشده است/).waitFor();
    check(true, 'Legal hold place/release with MFA and raw UUID redaction verified');

    // 4. RTL 320px responsiveness check (pre-erase fail-closed state)
    await page.setViewportSize({ width: 320, height: 720 });
    await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    assert(!overflow, '320px RTL horizontal overflow detected');
    const mobileShot = path.join(out, 'w14-privacy-erase-mobile.png');
    await page.screenshot({ path: mobileShot, fullPage: true });
    report.screenshots.push(mobileShot);
    check(true, 'RTL 320px mobile layout has no horizontal overflow');

    // 5. Phase B: Restart owned backend with explicit CMS_PRIVACY_ERASE_ENABLED=1 + CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=1 & execute real Chromium erasure lifecycle
    await ctx.close();
    if (backend && backend.exitCode === null) {
      if (process.platform === 'win32') {
        try { execFileSync('taskkill', ['/PID', String(backend.pid), '/T', '/F'], { stdio: 'ignore' }); } catch {}
      } else {
        try { backend.kill('SIGKILL'); } catch {}
      }
    }
    const enabledEnv = { ...env, CMS_PRIVACY_ERASE_ENABLED: '1', CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED: '1' };
    const fd2 = fs.openSync(path.join(tmp, 'django-enabled.log'), 'a');
    const backendEnabled = spawn(py, ['manage.py', 'runserver', '127.0.0.1:' + new URL(api).port, '--noreload'], {
      cwd: path.join(root, 'backend'), env: enabledEnv, windowsHide: true, stdio: ['ignore', fd2, fd2],
    });
    fs.closeSync(fd2);
    processes.push(backendEnabled);
    await ready(api + '/api/admin/auth/csrf/', backendEnabled);

    const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 850 } });
    const page2 = await ctx2.newPage();
    page2.setDefaultTimeout(20000);
    page2.on('pageerror', (err) => report.errors.push(String(err)));
    // Reuse existing session cookie from logged-in context OR perform fresh owner MFA sign-in
    await page2.goto(origin + '/admin-console');
    await page2.getByLabel('نام کاربری', { exact: true }).fill(fixture.users.owner.username);
    await page2.getByLabel('گذرواژه', { exact: true }).fill(fixture.users.owner.password);
    await page2.getByRole('button', { name: 'ادامه با گذرواژه', exact: true }).click();
    await page2.getByLabel('روش تأیید').selectOption('recovery');
    await page2.getByLabel('کد تأیید', { exact: true }).fill(fixture.users.owner.tokens[5]);
    await page2.getByRole('button', { name: 'تأیید و ورود', exact: true }).click();
    await page2.getByRole('button', { name: 'خروج', exact: true }).waitFor();

    await page2.goto(origin + `/admin-console/accounts/${subjectId}/privacy`);
    await page2.getByRole('heading', { name: 'نگه‌داری قانونی (Legal Hold) و پاک‌سازی حساب', exact: true }).waitFor();
    await page2.getByText(/پاک‌سازی در تنظیمات سیستم فعال است/).waitFor();

    const eraseUuid = '99999999-8888-4777-8666-555555555555';
    const eraseCard = page2.locator('[aria-label="پیش‌نمایش وابستگی و پاک‌سازی"]');
    const eraseBtn2 = eraseCard.getByRole('button', { name: 'ارسال درخواست پاک‌سازی کنترل‌شده به صف', exact: true });
    await eraseCard.getByLabel('شناسهٔ UUID درخواست پاک‌سازی (Data Subject Erasure)', { exact: true }).fill(eraseUuid);
    await eraseCard.getByRole('checkbox').check();
    await eraseCard.getByLabel('روش تأیید دومرحله‌ای').selectOption('recovery');
    await eraseCard.getByLabel('کد MFA پاک‌سازی', { exact: true }).fill(fixture.users.owner.tokens[6]);
    assert.equal(await eraseBtn2.isDisabled(), false, 'Erase button must be enabled when CMS_PRIVACY_ERASE_ENABLED=1');
    const eraseResPromise = page2.waitForResponse((r) => r.url().replace(/\/$/, '').endsWith(`/users/${subjectId}/privacy/erase`) && r.request().method() === 'POST' && !(r.status() >= 300 && r.status() < 400));
    await eraseBtn2.click();
    const eraseRes = await eraseResPromise;
    assert.equal(eraseRes.status(), 202, 'Privacy erase enqueue must return 202');
    await page2.getByText(/درخواست پاک‌سازی در صف کارگر کنترل‌شده ثبت شد/).waitFor();

    const workerOut = execFileSync(py, ['manage.py', 'cms_worker', '--once'], {
      cwd: path.join(root, 'backend'), env: enabledEnv, encoding: 'utf8', timeout: 60000,
    });
    assert(workerOut.trim().endsWith(' succeeded'), 'Erase worker must succeed: ' + workerOut);

    await page2.reload();
    await page2.getByRole('region', { name: 'نگه‌داری قانونی و پاک‌سازی کنترل‌شده' }).getByText(/erased-/).waitFor();
    const manifestPath = path.join(tmp, 'suppression-manifest.json');
    execFileSync(py, ['manage.py', 'reconcile_privacy_suppressions', '--export-manifest', manifestPath], {
      cwd: path.join(root, 'backend'), env: enabledEnv, encoding: 'utf8',
    });
    assert(JSON.parse(fs.readFileSync(manifestPath, 'utf8')).entries.length === 1, 'Suppression manifest must export 1 entry');
    execFileSync(py, ['manage.py', 'apply_privacy_retention', '--apply'], {
      cwd: path.join(root, 'backend'), env: enabledEnv, encoding: 'utf8',
    });
    const erasedShot = path.join(out, 'w14-erasure-completed.png');
    await page2.screenshot({ path: erasedShot, fullPage: true });
    report.screenshots.push(erasedShot);
    check(true, 'Full end-to-end Chromium erasure enqueue, worker completion, erased preview reload, manifest export, and retention CLI verified');

    assert.equal(report.errors.length, 0, 'Unhandled browser errors: ' + report.errors.join('; '));
    report.status = 'PASS';
  } finally {
    if (browser) await browser.close().catch(() => {});
    for (const proc of processes) {
      if (proc && proc.exitCode === null) {
        if (process.platform === 'win32') {
          try { execFileSync('taskkill', ['/PID', String(proc.pid), '/T', '/F'], { stdio: 'ignore' }); } catch {}
        } else {
          try { proc.kill('SIGKILL'); } catch {}
        }
      }
    }
    fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
    try { fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 }); } catch {}
  }
  console.log(JSON.stringify(report, null, 2));
})().catch((err) => {
  report.status = 'FAIL';
  report.errors.push(String(err && err.stack ? err.stack : err));
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  console.error(err);
  process.exit(1);
});
