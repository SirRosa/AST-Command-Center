"use strict";
// Targeted event-order regression only. Extract the two pure latch helpers;
// no Chrome mocks, browser listeners, controller, transport, or network.
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const source=fs.readFileSync(path.join(__dirname,"temporary_tabs.js"),"utf8");
const extract=name=>{
 const start=source.indexOf("function "+name+"(");
 assert.ok(start>=0);
 const end=source.indexOf("\n}",start);
 assert.ok(end>start);
 return source.slice(start,end+2);
};
const ctx=vm.createContext({setTimeout,clearTimeout});
vm.runInContext(extract("recordNativeRemoval")+"\n"+extract("waitNativeRemoval")+"\nthis.record=recordNativeRemoval;this.wait=waitNativeRemoval;",ctx);
const removal=()=>({tabId:9,windowId:7,confirmed:false});
const matching={windowId:7,isWindowClosing:false};
test("native event before removal promise completion",async()=>{
 const p=removal();
 assert.equal(ctx.record(p,9,matching),true);
 assert.equal(await ctx.wait(p,20),true);
});
test("native event after removal promise completion",async()=>{
 const p=removal();
 const wait=ctx.wait(p,100);
 assert.equal(ctx.record(p,9,matching),true);
 assert.equal(await wait,true);
 assert.equal(p.notify,null);
});
test("unrelated tab, wrong window, window closure and missing event do not confirm",async()=>{
 const p=removal();
 const wait=ctx.wait(p,10);
 assert.equal(ctx.record(p,10,matching),false);
 assert.equal(ctx.record(p,9,{windowId:8,isWindowClosing:false}),false);
 assert.equal(ctx.record(p,9,{windowId:7,isWindowClosing:true}),false);
 assert.equal(ctx.record(p,9,undefined),false);
 assert.equal(await wait,false);
 assert.equal(p.confirmed,false);
 assert.equal(p.notify,null);
});
test("late event after bounded timeout cannot revive the settled wait",async()=>{
 const p=removal();
 const wait=ctx.wait(p,10);
 assert.equal(await wait,false);
 assert.equal(ctx.record(p,9,matching),true);
 assert.equal(await wait,false);
 assert.equal(p.notify,null);
});
