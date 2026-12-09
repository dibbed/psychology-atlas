const fs=require("node:fs"),path=require("node:path"),{chromium}=require("playwright");
const origin=process.env.UI_QA_ORIGIN,api=process.env.UI_QA_API_ORIGIN,out=process.env.UI_QA_OUTPUT;
if(process.env.UI_QA_DISPOSABLE!=="1"||origin!=="http://127.0.0.1:3431"||api!=="http://127.0.0.1:8431/api")throw Error("disposable fixture required");
const mode=process.argv[2]||"routes",root=path.resolve(__dirname,".."),app=path.join(root,"frontend/app");
const axe=require.resolve("axe-core/axe.min.js");
if (!["routes","responsive-light","responsive-dark","perf","zoom"].includes(mode)) throw Error("Unknown audit mode");
// Treat API responses as untrusted fixture data. Never use them as artifact names.
// Structured diagnostics are emitted to stdout; the operator may capture them.
const result={mode,checks:[],missing:[],failures:[],perf:[],screenshots:[]};
function fixtureSegment(value){
 if(typeof value!=="string"||value.length>240||!value||value==="."||value===".."||!/^[-\p{L}\p{N}_.~]+$/u.test(value))throw Error("Invalid fixture route segment");
 return encodeURIComponent(value);
}
async function json(endpoint){const r=await fetch(api+endpoint);if(!r.ok)throw Error(endpoint+" "+r.status);return r.json()}
async function samples(){
 const slugs={};
 for(const [name,endpoint] of Object.entries({disorders:"disorders",concepts:"concepts",therapies:"therapies",techniques:"techniques",brain:"brain-anatomy",assessments:"assessments",cases:"cases",quizzes:"quizzes",psychologists:"psychologists",theories:"theories",timeline:"timeline",dsm:"dsm/records"})){
   try{const x=await json("/"+endpoint+"/?page_size=2");const list=Array.isArray(x)?x:x.results;const row=list?.[0];slugs[name]=fixtureSegment(row?.slug||row?.master_id)}catch(e){result.missing.push({name,error:String(e)})}
 }
 slugs["case-analytics"]=slugs.cases;return slugs;
}
async function inspect(ctx,route,width,theme,accessibility=false,shot=false){
 const page=await ctx.newPage(),errors=[],http=[],consoleErrors=[];
 page.on("pageerror",e=>errors.push(String(e)));
 page.on("response",r=>{if(r.status()>=500||r.status()===429)http.push([r.status(),new URL(r.url()).pathname])});
 page.on("console",m=>{if(m.type()==="error")consoleErrors.push(m.text().slice(0,200))});
 await page.setViewportSize({width,height:width<768?844:900});
 const row={route,width,theme};
 try{
  const response=await page.goto(origin+route,{waitUntil:"domcontentloaded",timeout:20000});row.httpStatus=response?.status();
  if(route.startsWith("/admin-console"))await page.getByLabel("نام کاربری",{exact:true}).waitFor({timeout:10000});
  else if(/^\/(?:dashboard$|saved$|notes$|case-analytics\/|study\/plans\/(?:new|\d+)$)/.test(route))await page.waitForURL(u=>u.pathname==="/login",{timeout:10000});
  else await page.locator("main h1, main h2, main form").first().waitFor({timeout:10000});
  if(route==="/dsm")await page.locator(".dsm-record-row").first().waitFor({timeout:10000});
  if(route.startsWith("/search?"))await page.locator(".results-count,.search-partial-count").first().waitFor({timeout:10000});
  if(route.startsWith("/map"))await page.locator(".map-stage h2,.card").first().waitFor({timeout:10000});
  await page.evaluate(()=>document.fonts.ready.then(()=>null));
  Object.assign(row,await page.evaluate(()=>{
    const nav=document.querySelector(".mobile-workspaces"),vis=el=>!!el&&el.getClientRects().length>0;
    const main=document.querySelector("main");const sw=document.documentElement.scrollWidth;
    const offenders=sw>innerWidth?[...document.querySelectorAll("main *")].filter(el=>{const r=el.getBoundingClientRect();return vis(el)&&r.width&&(r.left<-1||r.right>innerWidth+1)&&!el.closest(".tabs,.cms-table,.map-stage,.atlas-graph-canvas,.compare-table")}).slice(0,6).map(el=>[el.tagName,el.className?.toString().slice(0,100),Math.round(el.getBoundingClientRect().right)]):[];
    return {path:location.pathname,viewport:innerWidth,scrollWidth:sw,actualTheme:document.documentElement.dataset.theme,heading:main?.querySelector("h1,h2")?.textContent?.trim().slice(0,100),mobileVisible:vis(nav),offenders,notFound:!!main?.textContent?.includes("This page could not be found.")};
  }));
  if(accessibility){
   await page.addScriptTag({path:axe});row.axe=await page.evaluate(async()=>{const r=await axe.run({runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});return r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.slice(0,5).map(n=>({target:n.target,summary:n.failureSummary}))}))});
  }
  if(shot){const name="workspace-"+mode+"-"+String(result.screenshots.length+1).padStart(3,"0")+".png";await page.screenshot({path:path.join(out,name),animations:"disabled"});result.screenshots.push(name);row.screenshot=name;}
  if(row.scrollWidth>row.viewport||row.notFound||row.httpStatus>=400||errors.length||http.length||consoleErrors.length||row.axe?.length)result.failures.push(row);
 }catch(e){row.failure=String(e);result.failures.push(row)}
 finally{row.errors=errors;row.http= http;row.consoleErrors=consoleErrors;result.checks.push(row);await page.close()}
}
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const slugs=await samples();
  if(mode==="routes"){
   const ctx=await browser.newContext({colorScheme:"light",reducedMotion:"reduce"});
   for(const file of fs.readdirSync(app,{recursive:true}).filter(x=>/(?:^|[/\\])page\.tsx$/.test(x)).sort()){
    let route="/"+file.replaceAll("\\","/").replace(/(?:\/)?page\.tsx$/,"");
    const pattern=route;const section=route.split("/")[1];
    if(route.includes("[slug]")&&!route.startsWith("/admin-console")&&!slugs[section]){result.missing.push({pattern,reason:"missing sample"});continue}
    if(route.includes("[masterId]")&&!slugs.dsm){result.missing.push({pattern,reason:"missing DSM sample"});continue}
    route=route.replace("[slug]",slugs[section]||"sample").replace("[masterId]",slugs.dsm||"sample").replace("[kind]","concept").replace(/\[[^\]]+\]/g,"1");
    await inspect(ctx,route,390,"light");
   }
   await ctx.close();
  }else if(mode.startsWith("responsive-")){
   const theme=mode.split("-")[1],ctx=await browser.newContext({colorScheme:theme,reducedMotion:"reduce"});
   const routes=["/","/practice","/search?q=PHQ-9","/study","/map","/compare","/login","/register","/account-recovery","/flashcards","/quizzes","/cases","/cognitive-distortions","/dsm","/brain","/assessments",...["disorders","concepts","therapies","brain","assessments","psychologists","theories","timeline","dsm"].filter(x=>slugs[x]).map(x=>"/"+x+"/"+slugs[x])];
   for(const width of [320,390,768,1024,1440,1920]){
    for(const route of routes)await inspect(ctx,route,width,theme,[320,1440].includes(width)&&["/","/practice","/login","/account-recovery","/study","/map","/search?q=PHQ-9"].includes(route),[320,1440].includes(width)&&["/","/practice","/account-recovery","/concepts/"+slugs.concepts,"/brain/"+slugs.brain,"/dsm/"+slugs.dsm].includes(route));
   }
   await ctx.close();
  }else if(mode==="zoom"){
   const ctx=await browser.newContext({colorScheme:"light",reducedMotion:"reduce"});
   await ctx.addInitScript(()=>document.addEventListener("DOMContentLoaded",()=>{document.documentElement.style.fontSize="200%"}));
   for(const route of ["/","/practice","/login","/account-recovery","/search?q=PHQ-9","/concepts/"+slugs.concepts,"/dsm","/study"])await inspect(ctx,route,390,"light",false,true);
   await ctx.close();
  }else if(mode==="perf"){
   for(const [profile,width,height,cpu] of [["desktop",1440,900,1],["mobile",390,844,4]]){
    const ctx=await browser.newContext({viewport:{width,height},colorScheme:"light",isMobile:profile==="mobile",hasTouch:profile==="mobile"});
    for(const route of ["/","/practice","/concepts/"+slugs.concepts]){
     const page=await ctx.newPage(),cdp=await ctx.newCDPSession(page);
     await cdp.send("Emulation.setCPUThrottlingRate",{rate:cpu});await cdp.send("Network.enable");await cdp.send("Network.setCacheDisabled",{cacheDisabled:true});
     if(profile==="mobile")await cdp.send("Network.emulateNetworkConditions",{offline:false,latency:80,downloadThroughput:200000,uploadThroughput:100000});
     await page.addInitScript(()=>{window.__p={lcp:0,cls:0};new PerformanceObserver(list=>{for(const e of list.getEntries())window.__p.lcp=e.startTime}).observe({type:"largest-contentful-paint",buffered:true});new PerformanceObserver(list=>{for(const e of list.getEntries())if(!e.hadRecentInput)window.__p.cls+=e.value}).observe({type:"layout-shift",buffered:true});});
     await page.goto(origin+route,{waitUntil:"networkidle"});await page.evaluate(()=>document.fonts.ready);await page.waitForTimeout(600);
     result.perf.push({profile,route,...await page.evaluate(()=>({lcp:window.__p.lcp,cls:window.__p.cls,requests:performance.getEntriesByType("resource").length,transferBytes:performance.getEntriesByType("resource").reduce((n,e)=>n+e.transferSize,0)}))});await page.close();
    }
    await ctx.close()
   }
  }
 }finally{
  await browser.close();
  // The full structured report is a stream, not a network-driven filesystem write.
  process.stdout.write(JSON.stringify(result,null,2)+"\n");
 }
 if(result.failures.length||result.missing.length)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
