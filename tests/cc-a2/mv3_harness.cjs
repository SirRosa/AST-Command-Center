// Windows disposable Chrome harness only. Standard extension development protocol.
const {spawn}=require("node:child_process"), readline=require("node:readline");
const [chrome,profile,extension]=process.argv.slice(2);
const child=spawn(chrome,["--headless=new","--no-first-run","--no-default-browser-check",
  "--disable-background-networking","--disable-sync","--disable-component-update",
  "--remote-debugging-pipe","--enable-unsafe-extension-debugging","--user-data-dir="+profile,
  "about:blank"],{stdio:["ignore","ignore","ignore","pipe","pipe"],windowsHide:true});
let buffer="",id=0;
const pending=new Map();
child.stdio[4].on("data",chunk=>{
  buffer+=chunk.toString();
  for(let i;(i=buffer.indexOf("\0"))>=0;){
    const raw=buffer.slice(0,i);buffer=buffer.slice(i+1);
    let m;try{m=JSON.parse(raw)}catch{continue}
    const p=pending.get(m.id);if(!p)continue;
    pending.delete(m.id);clearTimeout(p.timer);
    m.error?p.reject(Error(m.error.message)):p.resolve(m.result);
  }
});
function send(q){return new Promise((resolve,reject)=>{
  const n=++id,timer=setTimeout(()=>{pending.delete(n);reject(Error("CDP pipe timeout"));},8000);
  pending.set(n,{resolve,reject,timer});
  child.stdio[3].write(JSON.stringify({id:n,...q})+"\0");
});}
(async()=>{
  const ext=await send({method:"Extensions.loadUnpacked",params:{path:extension}});
  console.log(JSON.stringify({result:ext}));
  for await(const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})){
    try{const q=JSON.parse(line),result=await send(q);console.log(JSON.stringify({result}));if(q.method==="Browser.close")break}
    catch(e){console.log(JSON.stringify({error:e.message}));}
  }
})().catch(e=>{console.log(JSON.stringify({error:e.message}));process.exitCode=1;})
.finally(()=>{child.stdio[3].end();setTimeout(()=>{if(child.exitCode===null)child.kill()},2000).unref()});
