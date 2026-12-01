/* Exact serializer extracted from production worker. No live chat or network. */
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const src=fs.readFileSync(path.join(__dirname,"transport.js"),"utf8");
const m=src.match(/\/\/ READBACK_BEGIN[^\n]*\n([\s\S]*?)\n \/\/ READBACK_END/);assert.ok(m);
class Textarea{constructor(value){this.value=value;}}
const ctx={HTMLTextAreaElement:Textarea,Node:{TEXT_NODE:3,ELEMENT_NODE:1},getComputedStyle:n=>({display:n.display||(["P","DIV"].includes(n.tagName)?"block":"inline"),visibility:n.visibility||"visible",opacity:n.opacity||"1"})};
vm.createContext(ctx);vm.runInContext(m[1]+";this.read=logicalDraftText;",ctx);
const text=s=>({nodeType:3,nodeValue:s,textContent:s});
function el(tag,children=[],attrs={}){
 const svg=["SVG","PATH"].includes(tag);
 const node={nodeType:1,tagName:tag,localName:tag.toLowerCase(),namespaceURI:svg?"http://www.w3.org/2000/svg":"http://www.w3.org/1999/xhtml",childNodes:children,children:children.filter(c=>c.nodeType===1),hidden:false,
 get lastChild(){return children.at(-1)},get textContent(){return children.map(c=>c.textContent).join("")},
 get attributes(){return Object.entries(attrs).map(([name,value])=>({name,value}))},
 getAttribute:k=>attrs[k]??null,hasAttribute:k=>Object.hasOwn(attrs,k),
 querySelector:s=>children.some(c=>c.nodeType===1&&(["A","BR","IMG","VIDEO","IFRAME"].includes(c.tagName)||c.getAttribute("contenteditable")==="false"||c.querySelector(s)))?{}:null};
 for(const c of children)c.parentElement=node;
 return node;
}
const root=(...nodes)=>el("DIV",nodes),p=(...nodes)=>el("P",nodes),br=()=>el("BR");
const href="https://github.com/SirRosa/AST-Command-Center/blob/"+"a".repeat(40)+"/tests/check.md";
const link=(value=href,target=href)=>el("A",[text(value)],{href:target});
const read=ctx.read;
const cases=[
 [root(p(text("first")),p(text("second"))),"first\nsecond"],
 [root(text("first"),el("DIV",[text("second")])),"first\nsecond"],
 [root(p(text("first")),p(br()),p(text("last"))),"first\n\nlast"],
 [root(p(text("first"),br(),text("last"))),"first\nlast"],
 [root(p(text("a  b")),p(text(" c "))),"a  b\n c "],
 [root(p(text("a")),p(br())),"a\n"],
 [new Textarea("a\r\nb"),"a\nb"],
 [root(text("one line")),"one line"],
 [root(p(text("Odczytaj: "),link()),p(text("Następny wiersz"))),"Odczytaj: "+href+"\nNastępny wiersz"],
 [root(p(el("SPAN",[text("Odczytaj: "),el("SPAN",[link()])]))),"Odczytaj: "+href],
 [root(p(el("A",[el("SPAN",[text(href)])],{href}))),href],
 [root(p(el("SPAN",[text("exact  "),br(),text(" text")]))),"exact  \n text"]
];
for(const [node,want] of cases)assert.equal(read(node),want);
const rejected=[
 root(el("IMG")),root(p({...el("SPAN",[text("hidden")]),hidden:true})),
 root(p(el("SPAN",[text("opaque")],{contenteditable:"false"}))),
 root(p({...el("SPAN",[text("layout")]),display:"block"})),
 root(p(link("different")),p(text("text"))),
 root(p(link(href,"https://example.test/"))),
 root(p(link("https://example.test/","https://example.test/"))),
 root(p({...link(),visibility:"hidden"})),
 root(p({...link(),opacity:"0"})),
 root(p(el("A",[text(href),br()],{href}))),
 root(p(el("STRONG",[text("formatted")]))),
 root(p({...br(),hidden:true})),
 root({...p(text("invisible")),hidden:true}),
 root(p(el("SPAN",[text("aria-hidden")],{"aria-hidden":"true"}))),
 root(p(el("SPAN",[text("inert")],{inert:""})))
];
for(const node of rejected)assert.throws(()=>read(node),/DRAFT_MARKUP_UNSUPPORTED_/);
assert.notEqual(read(root(p(text("a")),p(br()),p(text("b")))),"a\nb");
assert.notEqual(read(root(p(text("Odczytaj: "),link(),text(" extra")))),"Odczytaj: "+href);
function icon(attrs={},pathAttrs={d:"M0 0L1 1"},tail=[]){
 return el("SPAN",[el("SPAN",[el("SVG",[el("PATH",[],pathAttrs)])],{contenteditable:"false"}),el("SPAN",tail)],{"aria-hidden":"true",contenteditable:"false",...attrs});
}
function marked(dec=icon(),value=href){return root(p(text("Odczytaj: "),el("SPAN",[el("SPAN",[text(value),dec])])));}
assert.equal(read(marked()),"Odczytaj: "+href);
for(const node of [marked(icon({title:"attachment"})),marked(icon({}, {d:"M0 0",href:"https://example.test/"})),marked(icon({}, {d:"M0 0"},[text("hidden text")])),marked(icon(),"ordinary text"),marked(icon({style:"background:url(x)"})),root(p(icon()))])assert.throws(()=>read(node),/DRAFT_MARKUP_UNSUPPORTED_/);
console.log("EMPTY_PINNED_URL_VECTOR_DECORATION_7/7_PASS");
console.log("READBACK_EXACT_PLAIN_LINK_SPAN_AND_REJECTION_"+(cases.length+rejected.length+2)+"/"+(cases.length+rejected.length+2)+"_PASS");
