/* Only operational controls, never conversation output. */
(() => {
  const visible = el => !!el && el.isConnected && !el.hidden && el.getClientRects().length > 0;
  const one = selector => {
    const found = [...document.querySelectorAll(selector)].filter(visible);
    return found.length === 1 ? found[0] : null;
  };
  const enabled = el => visible(el) && !el.disabled && el.getAttribute("aria-disabled") !== "true";
  const stopped = () => [...document.querySelectorAll('button[data-testid="stop-button"],button[aria-label="Stop generating"],button[aria-label="Zatrzymaj"]')].some(visible);
  const result = (outcome, reason) => { globalThis.astTransportReason=reason; return outcome; };
  globalThis.astDeliver = async (url,prompt) => {
    if (!/^http:\/\/127\.0\.0\.1:\d+\/fixture\/[a-z0-9-]+$/.test(url)) return result("NOT_SENT","URL_MISMATCH");
    if (location.href !== url) return result("NOT_SENT","URL_MISMATCH");
    if (stopped()) return result("NOT_SENT","BUSY");
    const field = one('#prompt-textarea');
    if (!field) return result("NOT_SENT","EDITOR_NOT_UNIQUE_OR_VISIBLE");
    if (!field.isContentEditable || field.getAttribute("aria-disabled")==="true") return result("NOT_SENT","EDITOR_NOT_EDITABLE");
    if (field.textContent.trim()) return result("NOT_SENT","DRAFT_PRESENT");
    // Never overwrite a human draft. Only write the notification itself.
    if (!document.execCommand) return result("NOT_SENT","INSERT_UNAVAILABLE");
    let clicked=false;
    try {
      // Selection in this document only; do not activate the tab or OS window.
      const range=document.createRange();range.selectNodeContents(field);
      const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
      field.focus({preventScroll:true});
      if(!document.execCommand("insertText",false,prompt)) return result(field.textContent.trim()?"UNCERTAIN":"NOT_SENT","INSERT_FAILED");
      await new Promise(r=>setTimeout(r,150));
      const send=one('button[data-testid="send-button"],button[aria-label="Wyślij"],button[aria-label="Send"]');
      if(location.href!==url || stopped()) return result("UNCERTAIN","STATE_CHANGED");
      if(field.innerText.replace(/\r\n/g,"\n").trim()!==prompt.replace(/\r\n/g,"\n").trim()) return result("UNCERTAIN","DRAFT_MISMATCH");
      if(!enabled(send)) return result("UNCERTAIN","SEND_NOT_READY");
      clicked=true;send.click();
      // Require actual transition to a busy control; otherwise never retry blindly.
      for(let i=0;i<30;i++){
        if(stopped())return result("SENT","BUSY_TRANSITION");
        await new Promise(r=>setTimeout(r,100));
      }
      return result("UNCERTAIN","BUSY_TRANSITION_MISSING");
    } catch {return result("UNCERTAIN","TRANSPORT_ERROR");}
  };
})();
