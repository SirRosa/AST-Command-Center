"use strict";
const contract=require("./completion_scope.json");
/* Finite evidence namespaces only, not a routing registry or a live grant. */
function scopeFor(eventId, contract) {
  if(typeof eventId!=="string")return null;
  for(const p of contract.projects){
    const phase=contract.phases.find(x=>p.generation+"-"+x.id===eventId);
    if(!phase)continue;
    const bind=x=>({...x,id:p.generation+"-"+x.id,prior:x.prior===null?null:p.generation+"-"+x.prior+"-turn"});
    const nextPhase=phase.next===null?null:contract.phases.find(x=>x.id===phase.next);
    return {repo:contract.repository,project:p.project,prefix:p.prefix,current:bind(phase),next:nextPhase?bind(nextPhase):null};
  }
  return null;
}
module.exports={scopeFor:eventId=>scopeFor(eventId,contract)};
