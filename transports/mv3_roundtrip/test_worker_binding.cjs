const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const worker=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const prefix=worker.slice(worker.indexOf("const ALARM="),worker.indexOf("let busy=false"));
const contract="d170946e8f4d59f184d118c94203cdea001d8678",project="CC-DEC011-T03";
for(const direction of ["rs","sr"]){
 const recipient=direction==="rs"?"S":"R",sender=direction==="rs"?"R":"S";
 const CFG={project,contract,direction,recipient};
 const c=vm.createContext({CFG});
 vm.runInContext(prefix+";this.matches=requestMatches;this.format=formatChallenge;",c);
 const request={project,contract,direction,recipient,nonce:"a".repeat(32),digest:"b".repeat(64),intent:"c".repeat(40),deadline:Date.now()+10000};
 assert.equal(c.matches(request),true);
 assert.equal(c.format(request).split("\n")[1],"event_id=t03-"+direction+"-challenge; correlation_id=t03-"+direction+"-turn; sender="+sender+"; recipient="+recipient);
 for(const mutation of [{project:"other"},{recipient:sender},{direction:direction==="rs"?"sr":"rs"},{contract:"0".repeat(40)},{nonce:"bad"},{intent:"bad"}]){
  assert.equal(c.matches({...request,...mutation}),false);
  assert.throws(()=>c.format({...request,...mutation}),/INVALID_REQUEST/);
 }
}
console.log("DIRECTION_TARGET_PIN_CHALLENGE_BINDING_PASS");
