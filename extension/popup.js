const $=id=>document.getElementById(id);
async function show(){const s=await chrome.runtime.sendMessage({type:"state"});$("state").textContent=JSON.stringify(s,null,2);}
$("pair").onclick=async()=>{if($("token").value.length<32)return;await chrome.storage.local.set({token:$("token").value});$("token").value="";await show();};
$("enabled").onchange=async()=>{await chrome.storage.local.set({enabled:$("enabled").checked});if($("enabled").checked)await chrome.runtime.sendMessage({type:"tick"});await show();};
$("pause").onclick=async()=>{await chrome.runtime.sendMessage({type:"pause",paused:true});await show();};
$("resume").onclick=async()=>{await chrome.runtime.sendMessage({type:"pause",paused:false});await chrome.runtime.sendMessage({type:"tick"});await show();};
$("refresh").onclick=show;
chrome.storage.local.get("enabled").then(s=>{$("enabled").checked=!!s.enabled;});show().catch(()=>{});
