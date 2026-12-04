// Synthetic receipt-bound withdrawal browser journey.
const fs=require("node:fs"),os=require("node:os"),path=require("node:path"),assert=require("node:assert/strict"),net=require("node:net");
const {spawn,spawnSync}=require("node:child_process");
const root=path.resolve(__dirname,".."),realFront=path.join(root,"frontend");
let chromium;try{({chromium}=require("playwright"))}catch(e){if(e.code!=="MODULE_NOT_FOUND")throw e;({chromium}=require(path.join(os.tmpdir(),"atlas-p07-browser-tools/node_modules/playwright")))}
const crossDomain=process.argv.includes("--cross-domain");
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"atlas-p14-browser-withdrawal-"));
const out=process.env.CMS_QA_OUTPUT||path.join(root,"qa",crossDomain?"w16-cross-domain-browser":"w16-withdrawal-browser","evidence");fs.mkdirSync(out,{recursive:true});
const front=path.join(tmp,"frontend"),backend=path.join(root,"backend"),py=process.env.CMS_QA_PYTHON||(process.platform==="win32"?path.join(backend,".venv/Scripts/python.exe"):"python3");
const report={stage:crossDomain?"P16.02/W16-11":"P16.08/W16-06",status:"RUNNING",checks:[],screenshots:[],errors:[],canonical_db_opened:false,synthetic_only:true};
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
 env={...process.env,CMS_QA_PHASE:"p14",CMS_QA_WITHDRAWAL:crossDomain?"0":"1",CMS_QA_W16_CROSS_DOMAIN:crossDomain?"1":"0",SQLITE_PATH:path.join(tmp,"cms-journey.sqlite3"),SQLITE_TEST_PATH:path.join(tmp,"tests.sqlite3"),CMS_ARTIFACT_ROOT:path.join(tmp,"private"),DB_ENGINE:"sqlite",DEBUG:"1",NEXT_PUBLIC_API_URL:api+"/api",CSRF_TRUSTED_ORIGINS:origin,CORS_ALLOWED_ORIGINS:origin,NEXT_TELEMETRY_DISABLED:"1",CMS_PUBLICATION_TARGET:"isolated-test",PYTHONDONTWRITEBYTECODE:"1"};
 const excluded=new Set(["node_modules",".next",".git",".turbo","tsconfig.tsbuildinfo"]);fs.cpSync(realFront,front,{recursive:true,filter:s=>!path.relative(realFront,s).split(path.sep).some(x=>excluded.has(x)||x.startsWith(".env"))});fs.symlinkSync(path.join(realFront,"node_modules"),path.join(front,"node_modules"),process.platform==="win32"?"junction":"dir");const next=path.join(front,"node_modules/next/dist/bin/next");
 const fixture=JSON.parse(exec(py,[path.join(__dirname,"cms_browser_fixture.py")],backend,180000));
 console.log("BUILD_START");exec(process.execPath,[next,"build","--webpack"],front,540000);check(fs.existsSync(path.join(front,".next","BUILD_ID")),"Isolated production build");
 const d=start(py,["manage.py","runserver","127.0.0.1:"+a,"--noreload"],backend,"django");await ready(api+"/api/admin/auth/csrf/",d);const site=start(process.execPath,[next,"start","-H","127.0.0.1","-p",String(b)],front,"next");await ready(origin+"/admin-console",site);
 browser=await chromium.launch({headless:true,...(process.platform==="win32"?{channel:"chrome"}:{})});
 const page=await login(fixture.users.owner);
 if(crossDomain){
  const publicPage=await browser.newPage({viewport:{width:1280,height:850}});
  publicPage.on("pageerror",e=>report.errors.push(String(e)));
  const keys={therapy:"techniques",history:"timeline_events",brain:"brain_entities",assessment:"assessments"};
  const labels={therapy:"W16 therapy",history:"W16 history",brain:"W16 brain",assessment:"W16 assessment"};
  const browserRoutes={therapy:"techniques",history:"timeline",brain:"brain",assessment:"assessments"};
  let tokenIndex=1;
  check(fixture.cross_domain_publication.length===4,"Four real frozen synthetic candidates");
  for(const candidate of fixture.cross_domain_publication){
   const {domain,slug,plan_id,manifest_digest,route}=candidate;
   const section=page.getByRole("region",{name:"انتشار نهایی محتوای نسخه‌مند"});
   await page.goto(origin+"/admin-console/publication-release/"+plan_id);
   await section.getByText("در انتظار تأیید",{exact:true}).waitFor();
   check(await section.getByText(manifest_digest,{exact:true}).count()===1,domain+" exact frozen digest");
   async function visibility(visible,phase){
    const detail=await fetch(api+"/api/"+route+"/"+slug+"/");
    check(detail.status===(visible?200:404),domain+" "+phase+" detail");
    if(visible)assert.equal((await detail.json()).slug,slug);
    const search=await fetch(api+"/api/search/?q="+encodeURIComponent(slug));
    assert.equal(search.status,200);
    check((await search.json())[keys[domain]].some(row=>row.slug===slug)===visible,domain+" "+phase+" search identity");
    const graph=await fetch(api+"/api/concept-map/");
    assert.equal(graph.status,200);
    check((await graph.json()).nodes.some(node=>node.slug===slug)===visible,domain+" "+phase+" graph identity");
    const navigation=await publicPage.goto(origin+"/"+browserRoutes[domain]+"/"+slug);
    assert(navigation.status()<500,"Public route server error");
    if(visible){
     await publicPage.getByRole("heading",{level:1}).filter({hasText:labels[domain]}).waitFor();
    }else{
     const notFoundHeading={brain:"این ساختار پیدا نشد",assessment:"این خانوادهٔ ابزار پیدا نشد"}[domain]||"این صفحه پیدا نشد";
     await publicPage.getByRole("heading",{name:notFoundHeading,exact:true}).waitFor();
     assert.equal(await publicPage.getByRole("heading",{level:1}).filter({hasText:labels[domain]}).count(),0);
    }
    check(true,domain+" "+phase+" public frontend");
   }
   async function action(operation,label,withdraw=false){
    await section.getByRole("button",{name:label,exact:true}).click();
    if(withdraw)await section.getByLabel("دلیل توقف نمایش").selectOption("PUBLICATION_RIGHTS");
    await section.getByLabel("روش تأیید").selectOption("recovery");
    await section.getByLabel("کد تأیید همین عملیات").fill(fixture.users.owner.tokens[tokenIndex++]);
    const response=page.waitForResponse(r=>{
     const pathname=new URL(r.url()).pathname,actionPath="/release/"+operation;
     return (pathname.endsWith(actionPath)||pathname.endsWith(actionPath+"/"))&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400);
    });
    await section.getByRole("button",{name:"تأیید عملیات با MFA"}).click();
    const res=await response;assert.equal(res.status(),201,domain+" "+operation+" response");
    await section.getByRole("button",{name:"تأیید عملیات با MFA"}).waitFor({state:"hidden"});
    return res.json();
   }
   await visibility(false,"draft");
   await action("approve","تأیید نهایی انتشار");
   await section.getByText("تأیید ثبت شده",{exact:true}).waitFor();
   await visibility(false,"approved");
   const receipt=await action("apply","اعمال انتشار");
   check(Number.isInteger(receipt.id)&&receipt.effects.length===1,domain+" exact apply receipt");
   await section.getByText(/رسید اعمال/).waitFor();
   await visibility(true,"applied");
   const withdrawn=await action("emergency_withdraw","توقف اضطراری نمایش عمومی",true);
   check(withdrawn.emergency===true&&withdrawn.supersedes_receipt_id===receipt.id&&withdrawn.withdrawal_reason==="PUBLICATION_RIGHTS",domain+" immutable withdrawal receipt");
   await section.getByText("تأیید لغو شده",{exact:true}).waitFor();
   await visibility(false,"withdrawn");
   await page.setViewportSize({width:320,height:790});
   check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),domain+" 320px RTL withdrawal fits");
   await shot(page,domain+"-withdrawn");
   await page.setViewportSize({width:1280,height:850});
  }
  await publicPage.close();
 }else{
 const candidate=fixture.withdrawal;
 check((await fetch(api+"/api/concepts/withdrawal-fixture/")).status===200,"Applied fixture visible");
 const publicPage=await browser.newPage({viewport:{width:1280,height:850}});
 publicPage.on("pageerror",e=>report.errors.push(String(e)));
 await page.goto(origin+"/admin-console/publication-release/"+candidate.plan_id);
 const section=page.getByRole("region",{name:"انتشار نهایی محتوای نسخه‌مند"});
 const emergency=section.getByRole("button",{name:"توقف اضطراری نمایش عمومی",exact:true});
 await emergency.waitFor();await emergency.click();
 await section.getByLabel("دلیل توقف نمایش").selectOption("PUBLICATION_RIGHTS");
 await section.getByLabel("روش تأیید").selectOption("recovery");
 await section.getByLabel("کد تأیید همین عملیات").fill(fixture.users.owner.tokens[1]);
 const response=page.waitForResponse(r=>new URL(r.url()).pathname.replace(/\/$/,"").endsWith("/release/emergency_withdraw")&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
 await section.getByRole("button",{name:"تأیید عملیات با MFA"}).click();
 const res=await response;assert.equal(res.status(),201);const data=await res.json();
 check(data.emergency===true&&data.supersedes_receipt_id===candidate.receipt_id&&data.withdrawal_reason==="PUBLICATION_RIGHTS","Exact immutable withdrawal receipt");
 await section.getByText("تأیید لغو شده",{exact:true}).waitFor();
 check((await fetch(api+"/api/concepts/withdrawal-fixture/")).status===404,"Public selector fails closed");
 await publicPage.goto(origin+"/concepts/withdrawal-fixture");
 await publicPage.getByRole("heading",{name:"این صفحه پیدا نشد",exact:true}).waitFor();
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL withdrawal fits");await shot(page,"01-withdrawn");

 // Reopen, complete fresh review & rights, and restore via Chromium PublicationRelease UI + MFA
 await page.setViewportSize({width:1280,height:850});
 const restoredPlanId=await page.evaluate(async(cand)=>{
  async function call(path,body,etag){
   const h={};
   if(body!==undefined){
    const c=await (await fetch("/api/admin/auth/csrf/",{credentials:"include"})).json();
    h["Content-Type"]="application/json";
    h["X-CSRFToken"]=c.csrf_token;
   }
   if(etag)h["If-Match"]=etag;
   const r=await fetch("/api/admin/"+path,{method:body!==undefined?"POST":"GET",credentials:"include",headers:h,body:body!==undefined?JSON.stringify(body):undefined});
   const d=await r.json();
   if(!r.ok)throw new Error(path+" failed "+r.status+": "+JSON.stringify(d));
   return {data:d,etag:r.headers.get("etag")};
  }
  const st0=(await call("content/concept/"+cand.state_id+"/")).data;
  await call("reviews/concept/"+cand.state_id+"/reopen/",{},'"'+st0.version+'"');
  const st1=(await call("content/concept/"+cand.state_id+"/")).data;
  await call("reviews/concept/"+cand.state_id+"/submit/",{evidence:[{source_id:cand.source_id,locator:"Browser restore checkpoint",fields:["slug","name_en","simple_definition"]}]},'"'+st1.version+'"');
  for(const [rt,rs] of [["source","SOURCE_VERIFIED"],["scientific","SCIENCE_VERIFIED"]]){
   const rv=(await call("reviews/concept/"+cand.state_id+"/")).data;
   const t=rv.tasks.find(x=>x.review_type===rt);
   await call("reviews/concept/"+cand.state_id+"/assign/",{task_id:t.id,task_version:t.version,reviewer_id:cand.owner_id},'"'+rv.record.version+'"');
   const rv2=(await call("reviews/concept/"+cand.state_id+"/")).data;
   const t2=rv2.tasks.find(x=>x.review_type===rt);
   await call("reviews/concept/"+cand.state_id+"/decide/",{task_id:t2.id,task_version:t2.version,outcome:"approve",reason:rs,fields:[],self_review_ack:true},'"'+rv2.record.version+'"');
  }
  const st2=(await call("content/concept/"+cand.state_id+"/")).data;
  const revId=st2.current_revision;
  let b;
  for(let p=1;!b;p++){
   const pageRes=(await call("governance/resources/?resource_type=core_content_revision&page="+p)).data;
   b=pageRes.results.find(x=>x.resource_id===revId);
   if(!pageRes.results.length||p*pageRes.page_size>=pageRes.count)break;
  }
  if(!b)throw new Error("Missing core_content_revision binding for "+revId);
  const ev=[{source_id:cand.source_id,locator:"Browser restore rights"}];
  const day=new Date().toISOString().slice(0,10);
  for(const mat of ["metadata","text"]){
   const cr=(await call("governance/rights/",{resource_type:"core_content_revision",resource_id:revId,resource_version:b.resource_version,evidence:ev,reason:"CORRECTION_REQUIRED",material:mat,intended_use:"public_display",status:"allowed",rightsholder:"Synthetic restore holder",holder_identification:"Test only",holder_evidence:ev,public_access:"public",reviewed_on:day,effective_on:day,limitations:"Browser QA only"})).data.record;
   const asgn=(await call("governance/rights/"+cr.id+"/assign/",{reviewer_id:cand.owner_id},'"'+cr.version+'"')).data.record;
   await call("governance/rights/"+cr.id+"/decide/",{outcome:"approve",reason:"RIGHTS_SCOPE_VERIFIED",self_review_ack:true},'"'+asgn.version+'"');
  }
  const pf=(await call("publication/preflight/?domain=core")).data.results.find(x=>x.resource_id===cand.state_id);
  const sel=(await call("publication/selections/",{domain:"core",request_key:crypto.randomUUID(),entries:[{kind:"concept",resource_id:cand.state_id,expected_digest:pf.proposal_digest}]})).data;
  const prep=(await call("publication/selections/"+sel.id+"/prepare/",{request_key:crypto.randomUUID(),selection_digest:sel.selection_digest})).data;
  const dry=(await call("publication/preparations/"+prep.id+"/dry-run/")).data;
  const plan=(await call("publication/preparations/"+prep.id+"/freeze/",{dossier_digest:dry.dossier_digest,request_key:crypto.randomUUID()})).data;
  return plan.id;
 },candidate);

 await page.goto(origin+"/admin-console/publication-release/"+restoredPlanId);
 const rSection=page.getByRole("region",{name:"انتشار نهایی محتوای نسخه‌مند"});
 await rSection.getByText("در انتظار تأیید",{exact:true}).waitFor();
 check(await rSection.getByText("restore",{exact:false}).count()>=1,"Fresh manifest displays restore action");
 async function releaseAction(op,btnLabel,tokIdx){
  await rSection.getByRole("button",{name:btnLabel,exact:true}).click();
  await rSection.getByLabel("روش تأیید").selectOption("recovery");
  await rSection.getByLabel("کد تأیید همین عملیات").fill(fixture.users.owner.tokens[tokIdx]);
  const waitRes=page.waitForResponse(r=>new URL(r.url()).pathname.replace(/\/$/,"").endsWith("/release/"+op)&&r.request().method()==="POST"&&!(r.status()>=300&&r.status()<400));
  await rSection.getByRole("button",{name:"تأیید عملیات با MFA"}).click();
  const res=await waitRes;assert.equal(res.status(),201,op+" must return 201");
  await rSection.getByRole("button",{name:"تأیید عملیات با MFA"}).waitFor({state:"hidden"});
  return res.json();
 }
 await releaseAction("approve","تأیید نهایی انتشار",2);
 await rSection.getByText("تأیید ثبت شده",{exact:true}).waitFor();
 const applyData=await releaseAction("apply","اعمال انتشار",3);
 check(applyData.effects.length===1&&applyData.effects[0].action==="restore","Chromium restore apply returns exact restore receipt");
 await rSection.getByText(/رسید اعمال/).waitFor();
 check((await fetch(api+"/api/concepts/withdrawal-fixture/")).status===200,"Restored concept visible on public API");
 await publicPage.goto(origin+"/concepts/withdrawal-fixture");
 await publicPage.getByRole("heading",{level:1}).filter({hasText:"Synthetic withdrawal"}).waitFor();
 check(true,"Restored concept renders on Chromium public frontend");
 await page.setViewportSize({width:320,height:790});check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"320px RTL restore fits");await shot(page,"02-restored");
 await publicPage.close();
 }
 check(report.errors.length===0,"No unhandled browser errors");report.status="PASS";
 }catch(e){report.status="FAIL";report.error=String(e);console.error(String(e));process.exitCode=1}
 finally{if(browser)await browser.close();for(const child of children.reverse()){if(child.exitCode===null)child.kill()}fs.writeFileSync(path.join(out,"report.json"),JSON.stringify(report,null,2));console.log(JSON.stringify({status:report.status,checks:report.checks.length,report:path.join(out,"report.json")}));}
})()
