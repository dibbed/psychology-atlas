// Real browser test of an isolated study plan support archive and generation.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-plan-support-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","p15-plan-support-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P15.04/W15-01",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 const page=await login(fixture.users.study_operator),subject=fixture.p14.subject_id,username=fixture.p14.subject_username;
 await page.goto(origin+"/admin-console/accounts");await page.getByLabel("نام کاربری یا شناسه",{exact:true}).fill(username);await page.getByRole("button",{name:"جست‌وجو",exact:true}).click();
 await page.locator("li").filter({has:page.getByText(username,{exact:true})}).getByRole("button",{name:"جزئیات مجاز",exact:true}).click();
 await page.getByRole("link",{name:"خلاصهٔ شمارشی حساب و سابقهٔ پشتیبانی (با MFA)",exact:true}).click();
 await page.getByLabel("نوع اطلاعات شخصی").waitFor();
 const reference=crypto.randomUUID(),form=page.locator("form").filter({has:page.getByLabel("شناسهٔ UUID درخواست پشتیبانی")});
 async function read(code,scope="study_plans",identifier){
   await page.getByLabel("نوع اطلاعات شخصی").selectOption(scope);
   await form.getByLabel("شناسهٔ UUID درخواست پشتیبانی").fill(reference);await form.getByRole("checkbox").check();await form.getByLabel("روش تأیید مشاهده").selectOption("recovery");await form.getByLabel("کد MFA مشاهدهٔ خصوصی").fill(code);
   const response=page.waitForResponse(r=>r.url().replace(/\/$/,"").endsWith("/users/"+subject+"/privacy/read")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
   await form.getByRole("button",{name:"مشاهدهٔ هدفمند با تأیید دومرحله‌ای"}).click();const res=await response;assert.equal(res.status(),200);return (await res.json()).results.find(row=>identifier===undefined||row.id===identifier);
 }
 async function operate(action,code,identifier=fixture.p15.plan_id,edit=async()=>{}){
   const panel=page.getByRole("region",{name:"اقدام پشتیبانی مطالعه "+identifier,exact:true});
   await panel.getByLabel("عملیات پشتیبانی مطالعه").selectOption(action);
   await edit(panel);
   const actionForm=panel.locator("form");
   await actionForm.getByLabel("درخواست پشتیبانی و اثر همین عمل را بررسی کرده‌ام.").check();await panel.getByLabel("روش تأیید اقدام مطالعه").selectOption("recovery");await panel.getByLabel("کد MFA اقدام مطالعه").fill(code);
   const response=page.waitForResponse(r=>r.url().replace(/\/$/,"").endsWith("/users/"+subject+"/study/operate")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
   await actionForm.getByRole("button",{name:"اعمال اقدام مطالعه با تأیید دومرحله‌ای"}).click();const res=await response;assert.equal(res.status(),200);const receipt=await res.json();check(receipt.action===action&&!receipt.learning_evidence_created,action+" receipt without learning evidence");return receipt;
 }
 const tokens=fixture.users.study_operator.tokens;const initial=await read(tokens[1]);check(initial.operations.actions.includes("generate")&&initial.operations.actions.includes("archive"),"New actions projected for active owned plan");
 const pausedReceipt=await operate("pause",tokens[2]);
 check(pausedReceipt.before_state.status==="active"&&pausedReceipt.after_state.status==="paused","Pause receipt records actual status");
 await page.reload();const paused=await read(tokens[3]);check(paused.status==="paused"&&paused.operations.actions.includes("resume"),"Paused plan permits resume");
 const resumed=await operate("resume",tokens[4]);check(resumed.before_state.status==="paused"&&resumed.after_state.status==="active","Resume receipt records actual status");
 await page.reload();check((await read(tokens[5])).status==="active","Fresh read confirms resumed plan");
 const blockId=fixture.p15.block_id;
 await page.reload();const block=await read(tokens[6],"study_blocks",blockId);
 const nextDate=new Date(block.scheduled_date+"T00:00:00Z");nextDate.setUTCDate(nextDate.getUTCDate()+1);const date=nextDate.toISOString().slice(0,10);
 const moved=await operate("reschedule",tokens[7],blockId,panel=>panel.getByLabel("روز جدید بلوک").fill(date));
 check(moved.before_state.scheduled_date===block.scheduled_date&&moved.after_state.scheduled_date===date,"Reschedule receipt captures actual date");
 await page.reload();const movedBlock=await read(tokens[8],"study_blocks",blockId);check(movedBlock.scheduled_date===date&&movedBlock.locked_by_user,"Fresh read confirms rescheduled locked block");
 const unlocked=await operate("unlock",tokens[9],blockId);check(unlocked.before_state.locked_by_user===true&&unlocked.after_state.locked_by_user===false,"Unlock receipt captures actual lock");
 await page.reload();const free=await read(tokens[10],"study_blocks",blockId);check(!free.locked_by_user&&free.operations.actions.includes("skip"),"Fresh read confirms unlocked block");
 const skipped=await operate("skip",tokens[11],blockId);check(skipped.before_state.status==="pending"&&skipped.after_state.status==="skipped","Skip receipt captures actual state");
 await page.reload();const skippedBlock=await read(tokens[12],"study_blocks",blockId);check(skippedBlock.status==="skipped"&&skippedBlock.completed_at===null,"Skipped block creates no completion");
 await page.reload();await read(tokens[13]);
 const generated=await operate("generate",tokens[14]);check(generated.resource_id===fixture.p15.plan_id,"Generation uses selected plan");
 const changes=page.getByRole("region",{name:"تغییر ثبت‌شده در رسید"});
 await changes.waitFor();
 const generationRow=changes.getByRole("row").filter({has:page.getByRole("rowheader",{name:"نسخهٔ زمان‌بندی",exact:true})});
 check(await generationRow.getByRole("cell").nth(0).innerText()===generated.before_state.generation_version.toLocaleString("fa-IR")&&await generationRow.getByRole("cell").nth(1).innerText()===generated.after_state.generation_version.toLocaleString("fa-IR"),"Rendered generation before/after matches immutable receipt");
 await page.reload();const after=await read(tokens[15]);check(after.generation_version===initial.generation_version+1,"Fresh read confirms generation");
 const archived=await operate("archive",tokens[16]);check(archived.receipt_id!==generated.receipt_id,"Archive has its own receipt");
 await changes.waitFor();
 const statusRow=changes.getByRole("row").filter({has:page.getByRole("rowheader",{name:"وضعیت",exact:true})});
 check(await statusRow.getByRole("cell").nth(0).innerText()==="فعال"&&await statusRow.getByRole("cell").nth(1).innerText()==="بایگانی","Rendered archived state before/after");
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL receipt fits");await shot(page,"02-archive-receipt");
 await page.reload();const final=await read(tokens[17]);check(final.status==="archived"&&final.operations.actions.length===0,"Archived plan retained with no actions");
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL plan support fits");await shot(page,"01-archived-plan");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
