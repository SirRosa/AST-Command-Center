// CDP is used only by the isolated test harness. No connection to a user profile.
const readline = require("node:readline");
const socket = new WebSocket(process.argv[2]);
const pending = new Map();
let id = 0;
const opened = new Promise((resolve,reject) => {
  socket.onopen=resolve;
  socket.onerror=()=>reject(Error("fixture websocket unavailable"));
});
socket.onmessage=({data})=>{
  const msg=JSON.parse(data);
  const p=pending.get(msg.id);
  if (!p) return;
  pending.delete(msg.id);
  clearTimeout(p.timer);
  if (msg.error) p.reject(Error("fixture protocol error"));
  else p.resolve(msg.result);
};
(async()=>{
  await opened;
  for await (const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})) {
    try {
      const q=JSON.parse(line);
      const n=++id;
      const result=await new Promise((resolve,reject)=>{
        const timer=setTimeout(()=>{pending.delete(n);reject(Error("fixture timeout"));},5000);
        pending.set(n,{resolve,reject,timer});
        socket.send(JSON.stringify({id:n,...q}));
      });
      console.log(JSON.stringify({result}));
    } catch (_) { console.log(JSON.stringify({error:"FIXTURE_PROTOCOL_ERROR"})); }
  }
  socket.close();
})().catch(()=>{process.exitCode=1;});
