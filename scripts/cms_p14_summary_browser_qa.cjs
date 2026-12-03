// Real browser test of an isolated purpose-bound account summary.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-summary-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","p14-summary-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P14.05",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 const readerPage=await login(fixture.users.privacy_operator),subject=fixture.p14.subject_id,username=fixture.p14.subject_username;
 await readerPage.goto(origin+"/admin-console/accounts");await readerPage.getByLabel("نام کاربری یا شناسه",{exact:true}).fill(username);await readerPage.getByRole("button",{name:"جست‌وجو",exact:true}).click();
 await readerPage.locator("li").filter({has:readerPage.getByText(username,{exact:true})}).getByRole("button",{name:"جزئیات مجاز",exact:true}).click();
 await readerPage.getByRole("link",{name:"خلاصهٔ شمارشی حساب و سابقهٔ پشتیبانی (با MFA)",exact:true}).click();
 await readerPage.getByLabel("نوع اطلاعات شخصی").waitFor();check(await readerPage.getByLabel("نوع اطلاعات شخصی").inputValue()==="account_summary","Account detail links to purpose-bound summary");
 const form=readerPage.locator("form").filter({has:readerPage.getByLabel("شناسهٔ UUID درخواست پشتیبانی")});
 check(await readerPage.getByText("تعداد یادداشت‌های اختلال",{exact:true}).count()===0,"No summary before MFA");
 const reference=crypto.randomUUID();
 async function read(scope,token){
   await readerPage.getByLabel("نوع اطلاعات شخصی").selectOption(scope);
   await form.getByLabel("شناسهٔ UUID درخواست پشتیبانی").fill(reference);await form.getByRole("checkbox").check();await form.getByLabel("روش تأیید مشاهده").selectOption("recovery");await form.getByLabel("کد MFA مشاهدهٔ خصوصی").fill(token);
   const response=readerPage.waitForResponse(r=>r.url().replace(/\/$/,"").endsWith("/users/"+subject+"/privacy/read")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
   await form.getByRole("button",{name:"مشاهدهٔ هدفمند با تأیید دومرحله‌ای"}).click();
   const res=await response;assert.equal(res.status(),200);check(res.headers()["cache-control"].includes("no-store"),scope+" no-store");return res.json();
 }
 const privateResult=await read("disorder_notes",fixture.users.privacy_operator.tokens[1]);check(privateResult.results[0].body.includes("P14-SYNTHETIC-PRIVATE-NOTE"),"Prior purpose-bound support event");await readerPage.getByText("P14-SYNTHETIC-PRIVATE-NOTE <b>literal text</b>",{exact:true}).waitFor();
 const summary=await read("account_summary",fixture.users.privacy_operator.tokens[2]),row=summary.results[0];
 check(summary.subject_id===subject&&row.disorder_notes===1&&row.quiz_attempts===1&&row.study_plans===1&&row.study_sessions===1,"Counts from actual subject history");
 check(row.recent_support_actions.length===1&&row.recent_support_actions[0].category==="private_read"&&Object.keys(row.recent_support_actions[0]).length===2,"Redacted recent support actions");
 check(!JSON.stringify(summary).includes(reference)&&!JSON.stringify(summary).includes("PRIVATE-NOTE")&&!JSON.stringify(summary).includes("OTHER-SUBJECT"),"No raw text, other subject, or case reference");
 await readerPage.getByText("تعداد یادداشت‌های اختلال",{exact:true}).waitFor();await readerPage.setViewportSize({width:320,height:790});check(await readerPage.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL summary fits");await shot(readerPage,"01-summary-mobile");
 await readerPage.evaluate(()=>{Object.defineProperty(document,"hidden",{configurable:true,get:()=>true});document.dispatchEvent(new Event("visibilitychange"))});
 await readerPage.getByText("تعداد یادداشت‌های اختلال",{exact:true}).waitFor({state:"detached"});check(true,"Private summary clears when hidden");
 const scoped=await login(fixture.users.scoped);const denied=await scoped.evaluate(async id=>(await fetch("/api/admin/users/"+id+"/",{cache:"no-store"})).status,subject);check(denied===403,"Content curator denied subject metadata");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
