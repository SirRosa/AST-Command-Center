const by=id=>document.getElementById(id);
let running=false;
async function refresh(){
  try{
    const reply=await chrome.runtime.sendMessage({type:"status"});
    running=!!reply?.running;
    const {report}=await chrome.storage.session.get("report");
    const display=report?{...report,status:report.status==="RUNNING"&&!running?"INTERRUPTED":report.status}:null;
    by("status").textContent=display?display.status+" · "+display.samples.length+" próbek":"Brak pomiaru";
    by("report").value=display?JSON.stringify(display,null,2):"";
    by("copy").disabled=!display||running;
  }catch(_){by("status").textContent="Brak dostępu do sondy";}
  by("start").disabled=running||!by("consent").checked;
  by("stop").disabled=!running;
}
by("consent").addEventListener("change",()=>{by("start").disabled=running||!by("consent").checked;});
by("start").addEventListener("click",async()=>{
  if (!by("consent").checked || running)return;
  by("start").disabled=true;
  const tabs=await chrome.tabs.query({active:true,currentWindow:true});
  if(tabs.length!==1||!Number.isInteger(tabs[0].id)){by("status").textContent="Nie można ustalić aktywnej karty";return;}
  const reply=await chrome.runtime.sendMessage({type:"start",tabId:tabs[0].id});
  if(reply?.ok){running=true;by("status").textContent="Pomiar rozpoczęty. Zamknij popup, wróć do rozmowy.";}
  else by("status").textContent="Nie rozpoczęto pomiaru.";
  await refresh();
});
by("stop").addEventListener("click",async()=>{await chrome.runtime.sendMessage({type:"stop"});await refresh();});
by("copy").addEventListener("click",async()=>{
  try{await navigator.clipboard.writeText(by("report").value);by("status").textContent="Raport skopiowany";}
  catch(_){by("report").focus();by("report").select();by("status").textContent="Naciśnij Ctrl+C";}
});
void refresh();
setInterval(refresh,1000);
