/* Offline tests execute the exact serializer extracted from worker.js. */
const assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path"), vm=require("node:vm");
const src=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const match=src.match(/\/\/ READBACK_BEGIN[^\n]*\n([\s\S]*?)\n \/\/ READBACK_END/);
assert.ok(match,"serializer marker missing");
class Textarea{constructor(value){this.value=value;}}
const ctx={HTMLTextAreaElement:Textarea,Node:{TEXT_NODE:3,ELEMENT_NODE:1}};
vm.createContext(ctx);
vm.runInContext(match[1]+";this.read=logicalDraftText;",ctx);
const text=s=>({nodeType:3,nodeValue:s});
const el=(tag,...children)=>({nodeType:1,tagName:tag,childNodes:children,hidden:false});
const root=(...nodes)=>el("DIV",...nodes);
const br=()=>el("BR");
const p=s=>el("P",text(s));
const div=s=>el("DIV",text(s));
const read=ctx.read;
const expected="test-header\nevent-id=fake\ncontract=fake\nnonce=fake\nend";
const lines=expected.split("\n");
const cases=[
 ["paragraphs",root(...lines.map(p)),expected],
 ["divs",root(...lines.map(div)),expected],
 ["mixed root inline plus blocks",root(text(lines[0]),...lines.slice(1).map(div)),expected],
 ["empty paragraph",root(p("first"),el("P",br()),p("last")),"first\n\nlast"],
 ["line breaks",root(el("P",text("first"),br(),text("last"))),"first\nlast"],
 ["literal whitespace",root(p("a  b"),p(" c ")),"a  b\n c "],
 ["no trailing newline removal",root(p("a"),el("P",br())),"a\n"],
 ["textarea CRLF",new Textarea("a\r\nb"),"a\nb"],
 ["single text node",root(text("one line")),"one line"],
];
for(const [name,node,want] of cases)assert.equal(read(node),want,name);
for(const node of [root(el("IMG")),root(el("P",el("SPAN",text("hidden?")))),root({...p("a"),hidden:true}),root(el("P",{...br(),hidden:true}))])
 assert.throws(()=>read(node),/DRAFT_MARKUP_UNSUPPORTED/);
assert.notEqual(read(root(p("a"),el("P",br()),p("b"))),"a\nb","must not silently collapse actual blank paragraphs");
console.log("READBACK_EXACT_AND_REJECT_14/14_PASS");
