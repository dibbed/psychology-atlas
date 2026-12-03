// Real Portable Citation Transfer v2 browser verification against a disposable isolated database.
const fs = require('node:fs'), os = require('node:os'), path = require('node:path'), assert = require('node:assert/strict');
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
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'atlas-p13-browser-'));
const frontendRoot = process.env.CMS_QA_FRONTEND_DIR || path.join(root, 'frontend');
const out = process.env.CMS_QA_OUTPUT || path.join(root, 'qa/p13-v2-browser');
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
  CMS_QA_PHASE: 'p13',
  NEXT_PUBLIC_API_URL: api + '/api',
  CSRF_TRUSTED_ORIGINS: origin,
  CORS_ALLOWED_ORIGINS: origin,
  DEBUG: '1',
};

const report = {
  stage: 'P13-W13-02',
  status: 'RUNNING',
  checks: [],
  screenshots: [],
  errors: [],
  limits: ['Synthetic isolated SQLite only', 'Engineering v2 contract verification; G05 legal redistribution sign-off remains external'],
};
const processes = [];
let browser;

function check(ok, message) { assert(ok, message); report.checks.push(message); }
function start(exe, args, cwd, name) {
  const log = fs.openSync(path.join(tmp, name + '.log'), 'a');
  const proc = spawn(exe, args, { cwd, env, windowsHide: true, stdio: ['ignore', log, log] });
  fs.closeSync(log); processes.push(proc); return proc;
}
async function ready(url, proc) {
  for (let i = 0; i < 120; i++) {
    assert(proc.exitCode === null, 'Owned server exited before readiness');
    try { if ((await fetch(url, { signal: AbortSignal.timeout(1500) })).status < 500) return; } catch {}
    await new Promise(resolve => setTimeout(resolve, 300));
  }
  throw Error('Owned server readiness timeout: ' + url);
}
async function login(page, user) {
  page.setDefaultTimeout(20000);
  page.on('pageerror', e => report.errors.push(String(e)));
  await page.goto(origin + '/admin-console');
  await page.getByLabel('نام کاربری', { exact: true }).fill(user.username);
  await page.getByLabel('گذرواژه', { exact: true }).fill(user.password);
  await page.getByRole('button', { name: 'ادامه با گذرواژه' }).click();
  await page.getByLabel('روش تأیید').selectOption('recovery');
  await page.getByLabel('کد تأیید', { exact: true }).fill(user.tokens[0]);
  await page.getByRole('button', { name: 'تأیید و ورود' }).click();
  await page.getByRole('button', { name: 'خروج', exact: true }).waitFor();
}
async function apiReq(page, route, body, etag) {
  return page.evaluate(async ({ route, body, etag }) => {
    const headers = {};
    if (body !== undefined) {
      headers['X-CSRFToken'] = (await (await fetch('/api/admin/auth/csrf/', { cache: 'no-store' })).json()).csrf_token;
      headers['Content-Type'] = 'application/json';
      if (etag) headers['If-Match'] = etag;
    }
    const r = await fetch('/api/admin' + route, {
      cache: 'no-store', credentials: 'same-origin', headers,
      ...(body === undefined ? {} : { method: 'POST', body: JSON.stringify(body) }),
    });
    return { status: r.status, data: await r.json(), etag: r.headers.get('ETag') };
  }, { route, body, etag });
}
function waitWrite(page, suffix) {
  return page.waitForResponse(
    r => r.url().replace(/\/$/, '').endsWith(suffix) && r.request().method() === 'POST' && !(r.status() >= 300 && r.status() < 400),
  );
}
function runWorker() {
  const res = execFileSync(py, ['manage.py', 'cms_worker', '--once'], { cwd: path.join(root, 'backend'), env, encoding: 'utf8', timeout: 90000 });
  assert(res.trim().endsWith(' succeeded'), 'Worker failed: ' + res);
}

(async () => {
  try {
    const fixture = JSON.parse(execFileSync(py, [path.join(root, 'scripts/cms_browser_fixture.py')], { cwd: path.join(root, 'backend'), env, encoding: 'utf8', timeout: 180000 }));
    const seeded = JSON.parse(execFileSync(py, ['-c', [
      'import os, json, tempfile, pathlib',
      'db = pathlib.Path(os.environ["SQLITE_PATH"]).resolve()',
      'assert db.parent.parent == pathlib.Path(tempfile.gettempdir()).resolve() and db.parent.name.startswith("atlas-p13-browser-")',
      'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")',
      'import django; django.setup()',
      'from datetime import date',
      'from django.contrib.auth.models import Permission, User',
      'from atlas.models import CognitiveDistortionPracticeChoice, CognitiveDistortionPracticeItem, Concept, DailyChallenge, DailyChallengeChoice, Flashcard, Quiz, QuizChoice, QuizQuestion, SourceReference',
      'from atlas.cms_governance import dependency, resource_binding',
      'from atlas.cms_governance_models import GovernanceDecision, GovernanceRecord, GovernanceRevision',
      'from atlas.cms_learning_evidence import CLAIM_CONTEXT_VERSION, _claim_context, _source_context_digest',
      'from atlas.cms_learning_evidence_models import LearningEvidenceRevision, LearningEvidenceSource',
      'from atlas.cms_review_models import ReviewPolicy',
      'from atlas.cms_content import digest',
      'from atlas.cms_audit import attribution',
      'owner = User.objects.get(username="qa_owner")',
      'reviewer = User.objects.create_user("qa_v2_reviewer", password="SyntheticPassword!123456", is_staff=True)',
      'reviewer.user_permissions.add(*Permission.objects.filter(content_type__app_label="atlas", content_type__model="rolepolicy", codename__in=["cms_enter", "cms_learning_view", "cms_learning_preview", "cms_source_view", "cms_rights_decide", "cms_review_decide_learning_rights", "cms_review_decide_source_rights"]))',
      'concept = Concept.objects.get(slug="p13-synthetic-concept")',
      'dist_a = Concept.objects.create(slug="v2-browser-dist-a", name_en="Overgeneralization", subtype=Concept.Subtype.COGNITIVE_DISTORTION, is_active=True)',
      'dist_b = Concept.objects.create(slug="v2-browser-dist-b", name_en="All-or-nothing", subtype=Concept.Subtype.COGNITIVE_DISTORTION, is_active=True)',
      'src = SourceReference.objects.create(title="W13 V2 Browser Citation Source", authors=["A. Scientist"], publication_year=2025, doi="10.1000/v2-browser-01", pmid="98765432", url="https://example.org/v2-src")',
      'lic = SourceReference.objects.create(title="W13 V2 Synthetic License", url="https://example.org/v2-lic")',
      'quiz = Quiz.objects.create(slug="v2-browser-draft-quiz", title="v2-browser-draft-quiz", description="Browser quiz", is_active=False, seed_managed=False)',
      'q1 = QuizQuestion.objects.create(quiz=quiz, prompt="V2 Browser Quiz Question?", explanation="V2 Browser Quiz Rationale", sort_order=0, is_active=True)',
      'QuizChoice.objects.create(question=q1, text="V2 Quiz Right", is_correct=True, sort_order=0, is_active=True)',
      'QuizChoice.objects.create(question=q1, text="V2 Quiz Wrong", is_correct=False, sort_order=1, is_active=True)',
      'card = Flashcard.objects.create(slug="v2-browser-draft-card", front="V2 Browser Front", back="V2 Browser Back", concept=concept, is_active=False, seed_managed=False)',
      'daily = DailyChallenge.objects.create(prompt="V2 Browser Daily Prompt", explanation="V2 Browser Daily Explanation", concept=concept, is_active=False, seed_managed=False)',
      'DailyChallengeChoice.objects.create(challenge=daily, text="V2 Daily Right", is_correct=True, sort_order=0, is_active=True)',
      'DailyChallengeChoice.objects.create(challenge=daily, text="V2 Daily Wrong", is_correct=False, sort_order=1, is_active=True)',
      'practice = CognitiveDistortionPracticeItem.objects.create(slug="v2-browser-draft-practice", prompt="V2 Browser Distortion Prompt", explanation="V2 Browser Distortion Explanation", difficulty=CognitiveDistortionPracticeItem.Difficulty.BASIC, target_concept=dist_a, is_active=False, seed_managed=False)',
      'CognitiveDistortionPracticeChoice.objects.create(item=practice, concept=dist_a, text="V2 Dist Right", is_correct=True, sort_order=0, is_active=True)',
      'CognitiveDistortionPracticeChoice.objects.create(item=practice, concept=dist_b, text="V2 Dist Wrong", is_correct=False, sort_order=1, is_active=True)',
      'policy = ReviewPolicy.objects.get(pk=1)',
      'def grant(rtype, pk, mat):',
      '    b = resource_binding(rtype, pk)',
      '    ev = [{"source_id": lic.pk, "locator": "Schedule 1"}]',
      '    p = {"resource_type": rtype, "resource_id": pk, "resource_version": b["resource_version"], "reason": "CORRECTION_REQUIRED", "material": mat, "intended_use": "redistribution", "status": "allowed", "rightsholder": "Synthetic Rights Holder", "holder_identification": "ID-1", "holder_evidence": ev, "evidence": ev, "public_access": "private", "reviewed_on": date.today().isoformat(), "effective_on": date.today().isoformat(), "limitations": "Browser QA only", "expires_on": None, "review_on": None, "territory": "", "conflict_note": ""}',
      '    dep, _ = dependency(p, b, lock=False)',
      '    rec = GovernanceRecord.objects.create(kind="rights", domain="source" if rtype == "source_reference" else "learning", resource_type=rtype, resource_id=pk, resource_version=b["resource_version"], material=mat, intended_use="redistribution", status="approved", version=2, contributors=[attribution(owner.pk)], assignee=reviewer)',
      '    rev = GovernanceRevision.objects.create(record=rec, sequence=2, payload=p, payload_digest=digest(p), resource_digest=b["resource_digest"], dependency_digest=dep, source_ids=[lic.pk], status="approved", assignee_ref=attribution(reviewer.pk), policy_version=policy.version, policy_mode=policy.mode, actor=reviewer, actor_ref=attribution(reviewer.pk), action="decide", reason="RIGHTS_SCOPE_VERIFIED")',
      '    rec.current_revision = rev; rec.save(update_fields=("current_revision",))',
      '    GovernanceDecision.objects.create(record=rec, revision=rev, actor=reviewer, actor_ref=attribution(reviewer.pk), assignee_ref=attribution(reviewer.pk), outcome="approve", reason="RIGHTS_SCOPE_VERIFIED", self_review=False, revision_hash=rev.payload_digest, dependency_digest=rev.dependency_digest, policy_version=policy.version, policy_mode=policy.mode)',
      'grant("source_reference", src.pk, "text")',
      'for rtype, obj in (("learning_quiz_revision", quiz), ("learning_flashcard_revision", card), ("learning_daily_revision", daily), ("learning_distortion_revision", practice)):',
      '    grant(rtype, obj.pk, "item")',
      'for ev_kind, target_obj, loc in (("quiz-question", q1, "Chapter 1, p. 11"), ("flashcard", card, "Chapter 2, p. 19"), ("daily", daily, "Chapter 3, p. 25"), ("distortions", practice, "Chapter 4, p. 33")):',
      '    ev_rev = LearningEvidenceRevision.objects.create(kind=ev_kind, target_pk=target_obj.pk, sequence=1, content_digest=_claim_context(ev_kind, target_obj), fingerprint_version=CLAIM_CONTEXT_VERSION, change_reason="Initial synthetic binding", actor=owner)',
      '    LearningEvidenceSource.objects.create(revision=ev_rev, source=src, locator=loc, source_digest=_source_context_digest(src))',
      'print(json.dumps({"quiz_id": quiz.pk, "card_id": card.pk, "daily_id": daily.pk, "practice_id": practice.pk, "source_id": src.pk}))',
    ].join('\n')], { cwd: path.join(root, 'backend'), env, encoding: 'utf8' }));

    const django = start(py, ['manage.py', 'runserver', '127.0.0.1:' + new URL(api).port, '--noreload'], path.join(root, 'backend'), 'django');
    await ready(api + '/api/admin/auth/csrf/', django);
    const next = start(process.execPath, [path.join(frontendRoot, 'node_modules/next/dist/bin/next'), 'start', '-H', '127.0.0.1', '-p', new URL(origin).port], frontendRoot, 'next');
    await ready(origin + '/admin-console', next);

    browser = await chromium.launch({ headless: true, ...(process.platform === 'win32' ? { channel: 'chrome' } : {}) });
    const ownerCtx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const owner = await ownerCtx.newPage();
    await login(owner, fixture.users.owner);

    const readerCtx = await browser.newContext();
    const reader = await readerCtx.newPage();
    await login(reader, fixture.users.learning_reader);
    await reader.goto(origin + '/admin-console/content/learning-transfer');
    check(await reader.getByRole('button', { name: 'ایجاد ایستگاه بررسی v2', exact: true }).count() === 0 &&
      (await apiReq(reader, '/learning/transfer/v2/stages/', { artifact_id: crypto.randomUUID(), request_key: crypto.randomUUID() })).status === 403,
      'View-only MFA actor sees no Transfer v2 controls and receives 403 on v2 staging endpoint');

    const families = [
      { kind: 'quiz', rowText: 'v2-browser-draft-quiz', locator: 'Chapter 1, p. 11' },
      { kind: 'flashcard', rowText: 'v2-browser-draft-card', locator: 'Chapter 2, p. 19' },
      { kind: 'daily', rowText: `#${seeded.daily_id}`, locator: 'Chapter 3, p. 25' },
      { kind: 'distortions', rowText: 'v2-browser-draft-practice', locator: 'Chapter 4, p. 33' },
    ];
    let recoveryIdx = 1;
    for (const fam of families) {
      // Confirm v1 selection still excludes source-bound item for this family
      const v1Sel = await apiReq(owner, `/learning/transfer/selection/?kind=${fam.kind}&transfer_format=v1`);
      assert.equal(v1Sel.status, 200);
      check(!v1Sel.data.results.some(r => r.label === fam.rowText), `v1 selection excludes evidenced ${fam.kind}`);

      await owner.goto(origin + '/admin-console/content/learning-transfer');
      const v2Panel = owner.getByRole('region', { name: 'انتقال قابل حمل شواهد علمی نسخهٔ ۲', exact: true });
      await v2Panel.waitFor();
      await v2Panel.getByLabel('نوع محتوا برای خروجی v2').selectOption(fam.kind);
      const itemRow = v2Panel.locator('li').filter({ hasText: fam.rowText });
      await itemRow.getByText(/آمادهٔ بازنشر/).waitFor();
      await itemRow.getByRole('checkbox').check();
      const exportWait = waitWrite(owner, '/learning/transfer/export');
      await v2Panel.getByRole('button', { name: 'ثبت کار خروجی نسخهٔ ۲', exact: true }).click();
      assert.equal((await exportWait).status(), 202);
      runWorker();
      await v2Panel.getByRole('link', { name: 'پیگیری کار خروجی نسخهٔ ۲ ←', exact: true }).click();
      await owner.getByRole('heading', { name: 'بستهٔ خروجی آموزشی', exact: true }).waitFor();
      const dlWait = owner.waitForEvent('download');
      await owner.getByRole('link', { name: 'دریافت خصوصی با مجوز جاری', exact: true }).click();
      const dl = await dlWait;
      const bundleBytes = fs.readFileSync(await dl.path());
      const exportedJson = JSON.parse(bundleBytes.toString('utf8'));
      check(exportedJson.schema_version === 'psychology-atlas-learning-authoring-v2' &&
        exportedJson.items.length === 1 && exportedJson.items[0].kind === fam.kind &&
        exportedJson.source_manifest.length === 1 && !('id' in exportedJson.source_manifest[0]) &&
        exportedJson.claim_bindings.length === 1 &&
        exportedJson.claim_bindings[0].review_state === 'requires_review',
        `Browser v2 export download produces valid portable v2 JSON for ${fam.kind} without DB PKs`);

      // Rename origin slug (when applicable) to import fresh draft in same DB
      if (fam.kind !== 'daily') {
        execFileSync(py, ['-c', [
          'import os, tempfile, pathlib',
          'db = pathlib.Path(os.environ["SQLITE_PATH"]).resolve()',
          'assert db.parent.parent == pathlib.Path(tempfile.gettempdir()).resolve()',
          'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")',
          'import django; django.setup()',
          'from atlas.cms_learning_lifecycle import KINDS',
          `obj = KINDS["${fam.kind}"].objects.get(slug="${fam.rowText}"); obj.slug = "${fam.rowText}-origin"; obj.save(update_fields=("slug",))`,
        ].join('\n')], { cwd: path.join(root, 'backend'), env, encoding: 'utf8' });
      }

      await owner.goto(origin + '/admin-console/content/learning-transfer');
      const panel = owner.getByRole('region', { name: 'انتقال قابل حمل شواهد علمی نسخهٔ ۲', exact: true });
      await panel.getByLabel(/فایل بستهٔ نسخهٔ ۲/).setInputFiles({ name: `v2-${fam.kind}.json`, mimeType: 'application/json', buffer: bundleBytes });
      const upWait = waitWrite(owner, '/artifacts');
      await panel.getByRole('button', { name: 'بارگذاری بستهٔ v2 در قرنطینه', exact: true }).click();
      assert.equal((await upWait).status(), 201);
      const cardSec = panel.getByRole('region', { name: 'جزئیات فایل خصوصی', exact: true });
      const valWait = waitWrite(owner, '/validate');
      await cardSec.getByRole('button', { name: 'اعتبارسنجی جداگانهٔ فایل', exact: true }).click();
      assert.equal((await valWait).status(), 200);
      await panel.getByText(/قالب معتبر؛ آمادهٔ استفادهٔ مجاز/).waitFor();

      const stageWait = waitWrite(owner, '/learning/transfer/v2/stages');
      await panel.getByRole('button', { name: 'ایجاد ایستگاه بررسی v2', exact: true }).click();
      assert.equal((await stageWait).status(), 201);
      await panel.getByText(/تطابق یکتای DOI/).waitFor();
      await panel.getByLabel('روش تأیید MFA برای ثبت نگاشت v2').selectOption('recovery');
      await panel.getByLabel('کد تأیید MFA', { exact: true }).fill(fixture.users.owner.tokens[recoveryIdx++]);
      const resWait = waitWrite(owner, '/resolve');
      await panel.getByRole('button', { name: 'تأیید نگاشت و حقوق مقصد با MFA', exact: true }).click();
      assert.equal((await resWait).status(), 200);
      await panel.getByRole('button', { name: 'اجرای کار ورود v2 به Draft تازه', exact: true }).waitFor();

      const impWait = waitWrite(owner, '/learning/transfer/import');
      await panel.getByRole('button', { name: 'اجرای کار ورود v2 به Draft تازه', exact: true }).click();
      assert.equal((await impWait).status(), 202);
      runWorker();
    }

    await owner.goto(origin + '/admin-console/content/learning-transfer');
    await owner.getByRole('region', { name: 'انتقال قابل حمل شواهد علمی نسخهٔ ۲', exact: true })
      .getByRole('heading', { name: 'ایستگاه‌های ثبت‌شده', exact: true }).waitFor();
    await owner.setViewportSize({ width: 320, height: 790 });
    check(await owner.evaluate(() => document.documentElement.scrollWidth <= innerWidth && getComputedStyle(document.querySelector('[dir="rtl"]')).direction === 'rtl'),
      'Transfer v2 Persian UI fits 320px RTL viewport without horizontal overflow');
    await owner.screenshot({ path: path.join(out, 'w13-transfer-v2-mobile.png'), fullPage: true });
    report.screenshots.push('w13-transfer-v2-mobile.png');

    // Verify all 4 imported inactive drafts & claim-context-v2 evidence attachments
    const importedCheck = JSON.parse(execFileSync(py, ['-c', [
      'import os, json, tempfile, pathlib',
      'db = pathlib.Path(os.environ["SQLITE_PATH"]).resolve()',
      'assert db.parent.parent == pathlib.Path(tempfile.gettempdir()).resolve()',
      'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")',
      'import django; django.setup()',
      'from atlas.models import CognitiveDistortionPracticeItem, DailyChallenge, Flashcard, Quiz',
      'from atlas.cms_learning_evidence_models import LearningEvidenceRevision',
      'quiz = Quiz.objects.get(slug="v2-browser-draft-quiz")',
      'q_obj = quiz.questions.order_by("sort_order", "pk").first()',
      'card = Flashcard.objects.get(slug="v2-browser-draft-card")',
      `daily = DailyChallenge.objects.filter(id__gt=${seeded.daily_id}).order_by("-id").first()`,
      'prac = CognitiveDistortionPracticeItem.objects.get(slug="v2-browser-draft-practice")',
      'checks = {}',
      'for ev_kind, parent, target, expected_loc in (("quiz-question", quiz, q_obj, "Chapter 1, p. 11"), ("flashcard", card, card, "Chapter 2, p. 19"), ("daily", daily, daily, "Chapter 3, p. 25"), ("distortions", prac, prac, "Chapter 4, p. 33")):',
      '    rev = LearningEvidenceRevision.objects.get(kind=ev_kind, target_pk=target.pk, sequence=1)',
      '    checks[ev_kind] = {"active": parent.is_active, "fp": rev.fingerprint_version, "src": list(rev.links.values_list("source_id", "locator")), "reason_prefix": rev.change_reason.startswith("LEARNING_TRANSFER_V2_IMPORT:"), "loc": expected_loc}',
      'print(json.dumps(checks))',
    ].join('\n')], { cwd: path.join(root, 'backend'), env, encoding: 'utf8' }));
    for (const [evKind, row] of Object.entries(importedCheck)) {
      check(!row.active && row.fp === 'claim-context-v2' &&
        row.src[0][0] === seeded.source_id && row.src[0][1] === row.loc && row.reason_prefix,
        `Staged v2 browser import creates inactive ${evKind} draft with bound claim-context-v2 evidence & traceability`);
    }
    check(report.errors.length === 0, 'No unhandled browser errors during Transfer v2 workflow');
    report.status = 'PASS';
    await readerCtx.close();
    await ownerCtx.close();
  } catch (e) {
    report.status = 'FAIL';
    report.failure = String(e.stack || e).slice(0, 1900);
    process.exitCode = 1;
    const p = browser?.contexts()[0]?.pages()[0];
    if (p) await p.screenshot({ path: path.join(out, 'failure.png'), fullPage: true }).catch(() => {});
  } finally {
    report.completed_at = new Date().toISOString();
    fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
    if (browser) await browser.close().catch(() => {});
    for (const proc of processes.reverse()) if (proc.exitCode === null) proc.kill();
    await new Promise(resolve => setTimeout(resolve, 250));
    if (path.basename(tmp).startsWith('atlas-p13-browser-') && path.dirname(tmp) === os.tmpdir()) {
      try { fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch {}
    }
    console.log(JSON.stringify({ status: report.status, checks: report.checks.length, screenshots: report.screenshots.length, errors: report.errors.length, failure: report.failure || null }));
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
