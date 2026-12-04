// Real browser test of an isolated target-account recovery.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-recovery-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","p14-recovery-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P14.04",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 env={...process.env,CMS_QA_PHASE:"p14",CMS_QA_RECOVERY_TEST:"1",CMS_ACCOUNT_RECOVERY_PROVIDER:"cms_recovery_qa_provider.SyntheticProvider",PYTHONPATH:__dirname,SQLITE_PATH:path.join(tmp,"cms-journey.sqlite3"),SQLITE_TEST_PATH:path.join(tmp,"tests.sqlite3"),CMS_ARTIFACT_ROOT:path.join(tmp,"private"),DB_ENGINE:"sqlite",DEBUG:"1",NEXT_PUBLIC_API_URL:api+"/api",CSRF_TRUSTED_ORIGINS:origin,CORS_ALLOWED_ORIGINS:origin,NEXT_TELEMETRY_DISABLED:"1",CMS_PUBLICATION_TARGET:"isolated-test",PYTHONDONTWRITEBYTECODE:"1"};
 const excluded=new Set(["node_modules",".next",".git",".turbo","tsconfig.tsbuildinfo"]);fs.cpSync(realFront,front,{recursive:true,filter:s=>!path.relative(realFront,s).split(path.sep).some(x=>excluded.has(x)||x.startsWith(".env"))});fs.symlinkSync(path.join(realFront,"node_modules"),path.join(front,"node_modules"),process.platform==="win32"?"junction":"dir");const next=path.join(front,"node_modules/next/dist/bin/next");
 console.log("BUILD_START");exec(process.execPath,[next,"build","--webpack"],front,540000);check(fs.existsSync(path.join(front,".next","BUILD_ID")),"Isolated production build");
 const fixture=JSON.parse(exec(py,[path.join(__dirname,"cms_browser_fixture.py")],backend,180000));
 const d=start(py,["manage.py","runserver","127.0.0.1:"+a,"--noreload"],backend,"django");await ready(api+"/api/admin/auth/csrf/",d);const site=start(process.execPath,[next,"start","-H","127.0.0.1","-p",String(b)],front,"next");await ready(origin+"/admin-console",site);
 browser=await chromium.launch({headless:true,...(process.platform==="win32"?{channel:"chrome"}:{})});
 const owner=await login(fixture.users.owner),subject=fixture.p14.subject_id,username=fixture.p14.subject_username;
 await owner.goto(origin+"/admin-console/accounts");await owner.getByLabel("نام کاربری یا شناسه",{exact:true}).fill(username);await owner.getByRole("button",{name:"جست‌وجو",exact:true}).click();
 await owner.locator("li").filter({has:owner.getByText(username,{exact:true})}).getByRole("button",{name:"جزئیات مجاز",exact:true}).click();
 await owner.getByLabel("شناسهٔ پروندهٔ پشتیبانی").fill(crypto.randomUUID());
 await owner.getByRole("button",{name:"بررسی درخواست بازیابی حساب",exact:true}).click();
 await owner.getByLabel("روش تأیید تغییر حساب").selectOption("recovery");await owner.getByLabel("کد MFA تغییر حساب").fill(fixture.users.owner.tokens[1]);
 const issued=owner.waitForResponse(r=>r.url().replace(/\/$/,"").endsWith("/users/"+subject+"/recovery")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
 await owner.getByRole("button",{name:"اعمال تغییر تأییدشدهٔ حساب"}).click();
 const response=await issued;assert.equal(response.status(),201);const data=await response.json();check(data.status==="delivered","MFA-bound synthetic recovery delivery");
 const inbox=path.join(tmp,"synthetic-inbox",data.challenge_id+".json"),message=JSON.parse(fs.readFileSync(inbox,"utf8"));fs.unlinkSync(inbox);
 check(!JSON.stringify(data).includes(message.token),"Operator response never contains the recovery secret");
 const recipient=await browser.newContext({viewport:{width:320,height:790}}),page=await recipient.newPage();page.on("pageerror",e=>report.errors.push(String(e)));
 await page.goto(origin+"/account-recovery");await page.getByLabel("شناسهٔ بازیابی",{exact:true}).fill(message.challenge_id);await page.getByLabel("رمز یک‌بارمصرف بازیابی",{exact:true}).fill(message.token);
 const fresh="OnlySyntheticQAPassword-7421!";
 await page.getByLabel("گذرواژهٔ تازه",{exact:true}).fill(fresh);await page.getByLabel("تکرار گذرواژهٔ تازه",{exact:true}).fill(fresh);
 const redeemed=page.waitForResponse(r=>r.url().replace(/\/$/,"").endsWith("/auth/account-recovery/redeem")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
 await page.getByRole("button",{name:"تغییر گذرواژه",exact:true}).click();assert.equal((await redeemed).status(),200);
 await page.getByRole("status").filter({hasText:"گذرواژه تغییر کرد"}).waitFor();check(true,"Recipient redeems through anonymous CSRF-protected UI");
 check(fs.existsSync(path.join(tmp,"synthetic-inbox",data.challenge_id+".notice")),"Completion notice delivered");check(!page.url().includes(message.token),"No recovery secret in URL");check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL recovery fits");await shot(page,"01-recovery-completed");
 const loginResult=await fetch(api+"/api/auth/login/",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username,password:fresh})});check(loginResult.ok,"New credential authenticates synthetic account");
 check(await owner.evaluate(async()=>(await fetch("/api/admin/me/",{cache:"no-store"})).ok),"Owner session unaffected");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
