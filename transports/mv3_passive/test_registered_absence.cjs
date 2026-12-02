"use strict";
// Pure data regression for the changed acceptance predicate.
// Never load browser listeners, Chrome mocks, transport or real pages.
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const source=fs.readFileSync(path.join(__dirname,"temporary_tabs.js"),"utf8");
const predicate=source.match(/function registeredTabPresent\(tabs,allowlist\)\{[\s\S]*?\n\}/);
assert.ok(predicate);
const present=vm.runInNewContext("("+predicate[0]+")");
const A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001";
const B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const routes=[{id:"A",route:A},{id:"B",route:B}];
test("no registered tab",()=>assert.equal(present([],routes),false));
test("unrelated tab",()=>assert.equal(present([{url:"https://example.invalid/"}],routes),false));
test("either registered tab blocks a temporary open or final ACK",()=>{
 for(const url of [A,B])assert.equal(present([{url}],routes),true);
});
test("returned pending navigation to either exact route blocks",()=>{
 for(const pendingUrl of [A,B])assert.equal(present([{url:"about:blank",pendingUrl}],routes),true);
});
test("exact equality, not substring matching",()=>assert.equal(present([{url:A+"extra"}],routes),false));
