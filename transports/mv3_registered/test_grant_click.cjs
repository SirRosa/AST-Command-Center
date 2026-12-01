/* Document grant while busy is not readiness. Simulated Chrome only. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path"),{webcrypto}=require("node:crypto");
const source=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const route="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001";
const tab={id:1,active:true,url:route,status:"complete"};
let clicked;let stored={grants:[]};let calls=[],badges=[];
const listener={addListener(){}};
const chrome={runtime:{onStartup:listener,onInstalled:listener},action:{onClicked:{addListener(fn){clicked=fn}},async setBadgeText(x){badges.push(x.text)},async setTitle(){}},tabs:{onRemoved:listener,async get(){return tab}},alarms:{onAlarm:listener,async create(){},async clear(){}},storage:{session:{async get(){return structuredClone(stored)},async set(x){Object.assign(stored,structuredClone(x))}}},scripting:{async executeScript({args,target,func}){
 calls.push(args[1]);assert.equal(args[1],"bind");assert.equal(target.tabId,1);
 // Run actual bound-document branch without composer access, simulating a busy tab.
 const ctx=vm.createContext({document:{readyState:"complete",hidden:false,hasFocus:()=>true,querySelectorAll(){throw Error("bind must not inspect composer")}},location:{href:route},Date,window:{}});
 const value=await vm.runInContext("("+func.toString()+")",ctx)(...args);
 return [{frameId:0,documentId:"fixture-document",result:value}];
}}};
const context=vm.createContext({importScripts(){},CFG:{endpoint:"http://127.0.0.1:12345",token:"fixture"},chrome,fetch:async()=>{throw Error("broker absent")},AbortSignal,TextEncoder,crypto:webcrypto});
vm.runInContext(source,context);
(async()=>{await clicked(tab);assert.deepEqual(calls,["bind"]);assert.deepEqual(badges,["BIND"]);assert.equal(stored.grants.length,1);assert.equal(stored.grants[0].doc,"fixture-document");await clicked(tab);assert.deepEqual(badges,["BIND","OFF"]);assert.equal(stored.grants.length,0);console.log("DOCUMENT_BIND_DURING_BUSY_IS_NOT_READY_AND_REVOKES_PASS")})().catch(e=>{console.error(e);process.exitCode=1});
