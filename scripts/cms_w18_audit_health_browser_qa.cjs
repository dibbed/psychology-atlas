// Synthetic audit export and operational health browser journey.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-audit-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","w18-audit-health-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P18.03/W18-01",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 env={...process.env,CMS_QA_PHASE:"p14",SQLITE_PATH:path.join(tmp,"cms-journey.sqlite3"),SQLITE_TEST_PATH:path.join(tmp,"tests.sqlite3"),CMS_ARTIFACT_ROOT:path.join(tmp,"private"),DB_ENGINE:"sqlite",DEBUG:"1",NEXT_PUBLIC_API_URL:api+"/api",CSRF_TRUSTED_ORIGINS:origin,CORS_ALLOWED_ORIGINS:origin,NEXT_TELEMETRY_DISABLED:"1",CMS_PUBLICATION_TARGET:"isolated-test",PYTHONDONTWRITEBYTECODE:"1"};
 const excluded=new Set(["node_modules",".next",".git",".turbo","tsconfig.tsbuildinfo"]);fs.cpSync(realFront,front,{recursive:true,filter:s=>!path.relative(realFront,s).split(path.sep).some(x=>excluded.has(x)||x.startsWith(".env"))});fs.symlinkSync(path.join(realFront,"node_modules"),path.join(front,"node_modules"),process.platform==="win32"?"junction":"dir");const next=path.join(front,"node_modules/next/dist/bin/next");
 console.log("BUILD_START");exec(process.execPath,[next,"build","--webpack"],front,540000);check(fs.existsSync(path.join(front,".next","BUILD_ID")),"Isolated production build");
 const fixture=JSON.parse(exec(py,[path.join(__dirname,"cms_browser_fixture.py")],backend,180000));
 const d=start(py,["manage.py","runserver","127.0.0.1:"+a,"--noreload"],backend,"django");await ready(api+"/api/admin/auth/csrf/",d);const site=start(process.execPath,[next,"start","-H","127.0.0.1","-p",String(b)],front,"next");await ready(origin+"/admin-console",site);
 browser=await chromium.launch({headless:true,...(process.platform==="win32"?{channel:"chrome"}:{})});
 const page=await login(fixture.users.owner);
 await page.goto(origin+"/admin-console/audit");
 const link=page.getByRole("link",{name:"دریافت CSV همین رکوردهای تاریخچه"});await link.waitFor();
 const ids=(await link.getAttribute("href")).split("ids=")[1].split(",");
 const pending=page.waitForEvent("download");await link.click();const download=await pending;
 const csv=fs.readFileSync(await download.path(),"utf8");check(csv.includes("actor_ref")&&csv.includes("request_id")&&download.suggestedFilename()==="cms-audit-snapshot.csv","Audited CSV downloaded");
 check(ids.length>0&&ids.length<=100&&csv.trim().split(/\r?\n/).length===ids.length+1,"Bounded snapshot row count");
 const readinessResponse=page.waitForResponse(r=>r.url().includes("/operations/release-readiness")&&r.request().method()==="GET"&&!(r.status()>=300&&r.status()<400));
 await page.goto(origin+"/admin-console/operations");await page.getByRole("heading",{name:"فرادادهٔ نسخه و Cache"}).waitFor();
 const readiness=await readinessResponse;check(readiness.status()===200,"Owner receives actual schema readiness (HTTP "+readiness.status()+")");
 const db=(await readiness.json()).database;
 check(db.runtime_tables_present&&db.runtime_required_nullability_present&&db.required_runtime_table_count>=188,"Managed schema verified by backend");
 const tableLabel=page.getByText("جدول‌های مدیریت‌شدهٔ مورد انتظار:",{exact:false});await tableLabel.waitFor();
 check((await tableLabel.textContent()).includes(db.required_runtime_table_count.toLocaleString("fa-IR")),"Managed table count rendered from API");
 check(await page.getByText("محدودیت NOT NULL مورد انتظار:",{exact:false}).isVisible(),"Required nullability visible");
 check(await page.getByText("Generation مشترک Graph:",{exact:false}).isVisible(),"Live runtime metadata visible");
 check(await page.getByRole("region",{name:"نگهداری حریم خصوصی و سرکوب بازیابی"}).isVisible(),"Privacy retention operational summary visible");
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL operations fits");await shot(page,"01-operations");
 const scoped=await login(fixture.users.scoped);
 await scoped.getByRole("link",{name:"بررسی پیشنهادها",exact:true}).click();
 await scoped.getByTestId("review-queue").waitFor();
 const kinds=await scoped.locator('select[name="kind"] option').evaluateAll(rows=>rows.map(r=>r.value).filter(Boolean));
 check(kinds.length>0&&kinds.every(kind=>kind.startsWith("brain-")),"Brain-only reviewer sees its authorized kinds");
 await scoped.getByRole("link",{name:"سیاست بررسی",exact:true}).click();
 await scoped.getByRole("heading",{name:"سیاست ذخیره‌شدهٔ سرور"}).waitFor();
 const policyResponse=await scoped.request.get(api+"/api/admin/reviews/policy/");
 check(policyResponse.ok(),"Scoped reviewer can read policy API");
 check(await scoped.getByTestId("review-policy-form").count()===0,"Read-only policy does not expose MFA mutation form");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
