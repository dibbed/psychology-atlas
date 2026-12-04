// Real browser test of an isolated attempt lineage and feedback/orphan corrections.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-lineage-correction-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa","p15-lineage-correction-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:"P15.04/W15-03",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 env={...process.env,CMS_QA_PHASE:"p14",CMS_QA_LINEAGE_TEST:"1",SQLITE_PATH:path.join(tmp,"cms-journey.sqlite3"),SQLITE_TEST_PATH:path.join(tmp,"tests.sqlite3"),CMS_ARTIFACT_ROOT:path.join(tmp,"private"),DB_ENGINE:"sqlite",DEBUG:"1",NEXT_PUBLIC_API_URL:api+"/api",CSRF_TRUSTED_ORIGINS:origin,CORS_ALLOWED_ORIGINS:origin,NEXT_TELEMETRY_DISABLED:"1",CMS_PUBLICATION_TARGET:"isolated-test",PYTHONDONTWRITEBYTECODE:"1"};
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
 async function operate(action,code,identifier){
   const panel=page.getByRole("region",{name:"اقدام پشتیبانی مطالعه "+identifier,exact:true});
   await panel.getByLabel("عملیات پشتیبانی مطالعه").selectOption(action);
   const actionForm=panel.locator("form");
   await actionForm.getByLabel("درخواست پشتیبانی و اثر همین عمل را بررسی کرده‌ام.").check();await panel.getByLabel("روش تأیید اقدام مطالعه").selectOption("recovery");await panel.getByLabel("کد MFA اقدام مطالعه").fill(code);
   const response=page.waitForResponse(r=>r.url().replace(/\/$/,"").endsWith("/users/"+subject+"/study/operate")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
   await actionForm.getByRole("button",{name:"اعمال اقدام مطالعه با تأیید دومرحله‌ای"}).click();const res=await response;assert.equal(res.status(),200);const receipt=await res.json();check(receipt.action===action&&!receipt.learning_evidence_created,action+" receipt without learning evidence");return receipt;
 }
 const tokens=fixture.users.study_operator.tokens;
 const quiz=await read(tokens[1],"quiz_attempts");check(quiz.operations.actions.includes("invalidate"),"Quiz attempt permits compensatory invalidation");
 await operate("invalidate",tokens[2],quiz.id);
 await page.reload();const freshQuiz=await read(tokens[3],"quiz_attempts",quiz.id);check(freshQuiz.score===quiz.score&&!freshQuiz.operations.eligible,"Original quiz score retained with invalidation status");
 await page.reload();const attempt=await read(tokens[4],"case_attempts",fixture.p15.lineage_case_attempt_id);
 const receipt=await operate("invalidate",tokens[5],attempt.id);check(receipt.before_state.revision_id===attempt.revision_id&&receipt.after_state.revision_id===attempt.revision_id,"Pinned Case revision preserved in receipt");
 await page.reload();const freshCase=await read(tokens[6],"case_attempts",attempt.id);check(!freshCase.operations.eligible&&freshCase.revision_id===attempt.revision_id,"Case attempt remains readable");
 await page.reload();const feedback=await read(tokens[7],"recommendation_feedback",fixture.p15.feedback_id);await operate("invalidate",tokens[8],feedback.id);
 await page.reload();const freshFeedback=await read(tokens[9],"recommendation_feedback",feedback.id);check(!freshFeedback.operations.eligible&&freshFeedback.value===feedback.value,"Moderation does not fabricate feedback");
 await page.reload();const bookmark=await read(tokens[10],"disorder_bookmarks",fixture.p15.orphan_bookmark_id);const removed=await operate("remove_orphan",tokens[11],bookmark.id);check(removed.before_state.disorder_id===bookmark.disorder_id&&removed.after_state.removed,"Orphan removal has precise before/after receipt");
 await page.reload();check(await read(tokens[12],"disorder_bookmarks",bookmark.id)===undefined,"Orphan no longer exists in fresh read");
 for(const [scope,id,field,offset] of [
   ["concept_bookmarks",fixture.p15.orphan_concept_bookmark_id,"concept_id",13],
   ["therapy_bookmarks",fixture.p15.orphan_therapy_bookmark_id,"therapy_id",16]
 ]){
   await page.reload();const row=await read(tokens[offset],scope,id);check(row.operations.actions.includes("remove_orphan"),scope+" actionable only for inactive target");
   const result=await operate("remove_orphan",tokens[offset+1],id);
   check(result.before_state[field]===row[field]&&result.after_state.removed===true,scope+" exact removal receipt");
   await page.reload();check(await read(tokens[offset+2],scope,id)===undefined,scope+" absent on fresh read");
 }
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL moderation fits");await shot(page,"01-lineage-correction");
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
