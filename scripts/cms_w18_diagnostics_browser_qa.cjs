// Synthetic bounded diagnostic browser journey.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-diagnostics-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","w18-diagnostics-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P18.02/W18-01",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 const page=await login(fixture.users.owner);await page.goto(origin+"/admin-console/operations");
 const panel=page.getByRole("region",{name:"تشخیص محدود یکپارچگی"});await panel.getByLabel("نوع تشخیص").waitFor();
 await panel.getByLabel("نوع تشخیص").selectOption("audit_recommendation_feedback");
 assert(Number.isSafeInteger(fixture.p14?.subject_id)&&fixture.p14.subject_id>0,"Synthetic diagnostic subject required");
 await panel.getByLabel("شناسهٔ دقیق کاربر").fill(String(fixture.p14.subject_id));
 await panel.getByLabel("روش تأیید تشخیص").selectOption("recovery");
 await panel.getByLabel("کد تأیید تشخیص").fill(fixture.users.owner.tokens[1]);
 const submit=panel.getByRole("button",{name:"اجرای تشخیص با MFA"});
 assert(await submit.isEnabled(),"Diagnostic form must be valid before submission");
 const [response]=await Promise.all([page.waitForResponse(r=>new URL(r.url()).pathname.replace(/\/$/,"").endsWith("/operations/diagnostics")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400)),submit.click()]);assert.equal(response.status(),200);const data=await response.json();
 check(data.status==="PASS"&&data.scope==="user"&&data.scientific_or_release_authorization===false,"Real scoped read-only diagnostic");
 check(typeof data.audit_id==="number","Persisted audit receipt");
 await panel.getByRole("status").filter({hasText:"Audit:"}).waitFor();
 await panel.getByLabel("نوع تشخیص").selectOption("source_impact");
 await panel.getByLabel("شناسهٔ دقیق منبع").fill(String(fixture.diagnostic_source.id));
 await panel.getByLabel("نسخهٔ فعلی منبع").fill(String(fixture.diagnostic_source.version));
 check(await panel.getByLabel("نسخهٔ فعلی منبع").isVisible(),"Version-bound source form available");
 await panel.getByLabel("روش تأیید تشخیص").selectOption("recovery");
 await panel.getByLabel("کد تأیید تشخیص").fill(fixture.users.owner.tokens[2]);
 assert(await submit.isEnabled(),"Source diagnostic form must be valid");
 const [sourceResponse]=await Promise.all([page.waitForResponse(r=>new URL(r.url()).pathname.replace(/\/$/,"").endsWith("/operations/diagnostics")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400)),submit.click()]);
 assert.equal(sourceResponse.status(),200);
 const sourceData=await sourceResponse.json();
 check(sourceData.scope==="source"&&sourceData.source_version===fixture.diagnostic_source.version&&sourceData.counts.canonical===1,"Version-bound source impact executed through actual browser");
 check(typeof sourceData.audit_id==="number"&&sourceData.scientific_or_release_authorization===false&&!JSON.stringify(sourceData).includes("W18_PRIVATE_SYNTHETIC_SOURCE"),"Source impact receipt and redacted aggregate only");
 await panel.getByRole("status").filter({hasText:"Audit:"}).waitFor();
 const links=page.getByRole("region",{name:"مسیرهای عملیاتی کنترل‌شده"});
 check(await links.getByRole("link").count()===5,"Canonical operational navigation available");
 for(const href of await links.getByRole("link").evaluateAll(nodes=>nodes.map(node=>node.getAttribute("href")))){
   const navigation=await page.request.get(origin+href);
   check(navigation.ok(),"Canonical navigation route exists: "+href);
 }
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL diagnostic fits");await shot(page,"01-diagnostic");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
