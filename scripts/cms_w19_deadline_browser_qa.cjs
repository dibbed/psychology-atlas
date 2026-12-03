// Synthetic deadline policy, actual submitted proposal, and advisory UI journey.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p04-browser-w19-deadline-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","w19-deadline-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P19.01/W19-01 deadline",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
let env,origin,browser,children=[];
function check(condition,label){assert(condition,label);report.checks.push(label);console.log("PASS",label)}
function exec(exe,args,cwd,timeout=240000){const p=spawnSync(exe,args,{cwd,env,encoding:"utf8",timeout,maxBuffer:4*1024*1024,windowsHide:true});if(p.status!==0)throw Error(path.basename(exe)+" exit "+p.status+"\n"+(p.stderr||"").slice(-5000));return p.stdout}
function start(exe,args,cwd,name){const fd=fs.openSync(path.join(tmp,name+".log"),"a");const child=spawn(exe,args,{cwd,env,windowsHide:true,stdio:["ignore",fd,fd]});fs.closeSync(fd);children.push(child);return child}
async function port(){const s=net.createServer();await new Promise((ok,no)=>{s.once("error",no);s.listen(0,"127.0.0.1",ok)});const p=s.address().port;await new Promise(ok=>s.close(ok));return p}
async function ready(url,p){for(let i=0;i<140;i++){assert(p.exitCode===null,"Owned server exited");try{if((await fetch(url,{signal:AbortSignal.timeout(1300)})).status<500)return}catch{}await new Promise(ok=>setTimeout(ok,350))}throw Error("Readiness timeout")}
async function login(user){const ctx=await browser.newContext({viewport:{width:1280,height:850}}),page=await ctx.newPage();page.setDefaultTimeout(30000);page.on("pageerror",e=>report.errors.push(String(e)));await page.goto(origin+"/admin-console");await page.getByLabel("نام کاربری",{exact:true}).fill(user.username);await page.getByLabel("گذرواژه",{exact:true}).fill(user.password);await page.getByRole("button",{name:"ادامه با گذرواژه"}).click();await page.getByLabel("روش تأیید").selectOption("recovery");await page.getByLabel("کد تأیید",{exact:true}).fill(user.tokens[0]);await page.getByRole("button",{name:"تأیید و ورود",exact:true}).click();await page.getByRole("button",{name:"خروج",exact:true}).waitFor();return page}
async function shot(page,name){await page.screenshot({path:path.join(out,name+".png"),fullPage:true});report.screenshots.push(name+".png")}
(async()=>{try{
 const [a,b]=await Promise.all([port(),port()]);const api="http://127.0.0.1:"+a;origin="http://127.0.0.1:"+b;
 env={...process.env,CMS_QA_PHASE:"p04",SQLITE_PATH:path.join(tmp,"cms-journey.sqlite3"),SQLITE_TEST_PATH:path.join(tmp,"tests.sqlite3"),CMS_ARTIFACT_ROOT:path.join(tmp,"private"),DB_ENGINE:"sqlite",DEBUG:"1",NEXT_PUBLIC_API_URL:api+"/api",CSRF_TRUSTED_ORIGINS:origin,CORS_ALLOWED_ORIGINS:origin,NEXT_TELEMETRY_DISABLED:"1",CMS_PUBLICATION_TARGET:"isolated-test",PYTHONDONTWRITEBYTECODE:"1"};
 const excluded=new Set(["node_modules",".next",".git",".turbo","tsconfig.tsbuildinfo"]);fs.cpSync(realFront,front,{recursive:true,filter:s=>!path.relative(realFront,s).split(path.sep).some(x=>excluded.has(x)||x.startsWith(".env"))});fs.symlinkSync(path.join(realFront,"node_modules"),path.join(front,"node_modules"),process.platform==="win32"?"junction":"dir");const next=path.join(front,"node_modules/next/dist/bin/next");
 console.log("BUILD_START");exec(process.execPath,[next,"build","--webpack"],front,540000);check(fs.existsSync(path.join(front,".next","BUILD_ID")),"Isolated production build");
 const fixture=JSON.parse(exec(py,[path.join(__dirname,"cms_browser_fixture.py")],backend,180000));
 const d=start(py,["manage.py","runserver","127.0.0.1:"+a,"--noreload"],backend,"django");await ready(api+"/api/admin/auth/csrf/",d);const site=start(process.execPath,[next,"start","-H","127.0.0.1","-p",String(b)],front,"next");await ready(origin+"/admin-console",site);
 browser=await chromium.launch({headless:true,...(process.platform==="win32"?{channel:"chrome"}:{})});
 const page=await login(fixture.users.owner);
 await page.goto(origin+"/admin-console/content/category/new");
 await page.getByLabel("نام علمی انگلیسی (الزامی)",{exact:true}).fill("Synthetic deadline proposal");
 await page.getByLabel("نام فارسی",{exact:true}).fill("پیشنهاد مصنوعی مهلت");
 await page.getByLabel("توضیح",{exact:true}).fill("Synthetic QA only");
 await page.getByRole("button",{name:"ذخیرهٔ پیشنهاد",exact:true}).click();
 await page.waitForURL(/\/admin-console\/content\/category\/[0-9a-f-]+$/);
 const id=new URL(page.url()).pathname.split("/").pop();
 const reviewUrl=origin+"/admin-console/reviews/category/"+id;
 await page.goto(reviewUrl);
 const evidence=page.getByTestId("review-evidence-form");await evidence.waitFor();
 if(await page.getByRole("button",{name:"افزودن شاهد",exact:true}).isEnabled())await page.getByRole("button",{name:"افزودن شاهد",exact:true}).click();
 await page.locator(".cms-review-sources button").first().click();
 await evidence.locator("input:not([type=checkbox])").first().fill("Synthetic locator");
 for(const box of await evidence.locator("input[type=checkbox]").all())await box.check();
 await page.getByTestId("review-submit").click();
 await page.locator('[data-testid="editorial-deadline"][data-status="disabled"]').waitFor();
 check(true,"Actual submitted proposal starts with deadline disabled");
 await page.goto(origin+"/admin-console/settings");
 await page.getByRole("link",{name:"دیدن وضعیت و تنظیم مهلت با MFA"}).click();
 await page.waitForURL("**/admin-console/settings/review-deadline");check(true,"Settings catalog links to the real deadline consumer");
 await page.getByLabel("وضعیت هشدار").selectOption("enabled");
 await page.getByLabel("مهلت (روز)").fill("1");
 await page.getByLabel("دلیل تغییر").selectOption("TEAM_POLICY");
 await page.getByLabel("روش تأیید").selectOption("recovery");
 await page.getByLabel("کد تأیید",{exact:true}).fill(fixture.users.owner.tokens[1]);
 const save=page.getByRole("button",{name:"ثبت نسخهٔ جدید با MFA"});
 check(await save.isDisabled(),"Mutation disabled before bound preview");
 await page.getByRole("button",{name:"پیش‌نمایش اثر روی صف"}).click();
 const preview=page.getByRole("region",{name:"مقایسه اثر مهلت"});
 await preview.waitFor();
 check((await preview.getByRole("row",{name:/نزدیک مهلت/}).locator("td").last().innerText()).trim()==="۱","Preview counts the submitted proposal");
 check(await save.isEnabled(),"Preview enables exact bound mutation");
 await save.click();await page.getByText("نسخهٔ جدید سیاست ثبت شد.",{exact:true}).waitFor();
 await page.goto(reviewUrl);await page.locator('[data-testid="editorial-deadline"][data-status="due_soon"]').waitFor();
 check(await page.getByTestId("editorial-deadline").locator("time").isVisible(),"Review detail consumes real deadline");
 await page.goto(origin+"/admin-console/reviews");
 const row=page.locator("tbody tr").filter({has:page.locator('a[href*="/reviews/category/'+id+'?"]')});
 await row.locator('[data-testid="editorial-deadline"][data-status="due_soon"]').waitFor();
 check(await row.getByTestId("editorial-deadline").locator("time").isVisible(),"Review queue consumes real deadline");
 await page.goto(origin+"/admin-console/settings/review-deadline");
 await page.getByRole("button",{name:"بازگردانی مقدار پیش‌فرض"}).click();
 await page.getByLabel("دلیل تغییر").selectOption("OWNER_OPERATION");
 await page.getByRole("button",{name:"پیش‌نمایش اثر روی صف"}).click();await preview.waitFor();
 await page.getByLabel("روش تأیید").selectOption("recovery");
 await page.getByLabel("کد تأیید",{exact:true}).fill(fixture.users.owner.tokens[2]);
 await save.click();await page.getByText("نسخهٔ جدید سیاست ثبت شد.",{exact:true}).waitFor();
 check(await page.getByText(/بازگردانی نسخهٔ ۰/).isVisible(),"Rollback appends immutable history");
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL deadline settings fit");await shot(page,"01-deadline-policy");
 await page.goto(reviewUrl);await page.locator('[data-testid="editorial-deadline"][data-status="disabled"]').waitFor();
 check(true,"Rollback disables the warning without reopening the proposal");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
