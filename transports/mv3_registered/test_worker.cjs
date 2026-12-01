/* Pure target-selection and message-binding checks, no live browser. */
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm"), path=require("node:path");
const worker=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const now=Date.now();
const ctx=vm.createContext({Date:{now:()=>now},TextEncoder,importScripts(){},chrome:{
 runtime:{onStartup:{addListener(){}},onInstalled:{addListener(){}}},
 action:{onClicked:{addListener(){}}},tabs:{onRemoved:{addListener(){}}},
 alarms:{onAlarm:{addListener(){}}}
}});
vm.runInContext(worker+";this.select=selectedGrant;this.matches=match;this.tab=tabMatches;",ctx);
const r="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001";
const other="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const g={route:r,tabId:1,doc:"test-doc",binding:"a".repeat(32),until:now+60000};
const b={...g,route:other,tabId:2,binding:"b".repeat(32)};
assert.equal(ctx.select([g,b],r),g);
assert.equal(ctx.select([g,b],other),b);
assert.equal(ctx.select([g,b],"https://example.test/"),null);
assert.equal(ctx.select([g,{...g,tabId:3}],r),null);
assert.equal(ctx.select([{...g,until:now-1}],r),null);
assert.equal(ctx.tab({id:1,url:r,status:"complete"},g),true);
assert.equal(ctx.tab({id:1,url:other,status:"complete"},g),false);
const cmd={route:r,binding:g.binding,request_id:"c".repeat(32),project:"P",recipient:"R",event_id:"event",correlation_id:"turn",prompt:"Queue prompt",prompt_sha256:"d".repeat(64),deadline:now+50000};
assert.equal(ctx.matches(cmd,g),true);
for(const patch of [{route:other},{binding:b.binding},{deadline:now-1},{deadline:g.until+1},{prompt:""},{request_id:"bad"},{event_id:"bad id"},{project:undefined},{recipient:42},{prompt:"ż".repeat(4097)}])assert.equal(ctx.matches({...cmd,...patch},g),false);
console.log("GRANTED_TARGET_ONLY_AND_COMMAND_BINDING_PASS");
