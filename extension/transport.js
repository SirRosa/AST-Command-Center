/* Only operational controls, never conversation output. */
(() => {
  const visible = el => !!el && el.isConnected && !el.hidden && el.getClientRects().length > 0;
  const one = selector => {
    const found = [...document.querySelectorAll(selector)].filter(visible);
    return found.length === 1 ? found[0] : null;
  };
  const enabled = el => visible(el) && !el.disabled && el.getAttribute("aria-disabled") !== "true";
  const stopped = () => [...document.querySelectorAll('button[data-testid="stop-button"],button[aria-label="Stop generating"],button[aria-label="Zatrzymaj"]')].some(visible);
  globalThis.astDeliver = async (url,prompt) => {
    if (location.href !== url || stopped()) return "NOT_SENT";
    const field = one('#prompt-textarea');
    if (!field || !field.isContentEditable || field.textContent.trim() || field.getAttribute("aria-disabled")==="true") return "NOT_SENT";
    // Never overwrite a human draft. Only write the notification itself.
    if (!document.execCommand) return "NOT_SENT";
    let clicked=false;
    try {
      // Selection in this document only; do not activate the tab or OS window.
      const range=document.createRange();range.selectNodeContents(field);
      const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
      field.focus({preventScroll:true});
      if(!document.execCommand("insertText",false,prompt)) return "NOT_SENT";
      await new Promise(r=>setTimeout(r,150));
      const send=one('button[data-testid="send-button"],button[aria-label="Wyślij"],button[aria-label="Send"]');
      if(location.href!==url || stopped() || field.innerText.replace(/\r\n/g,"\n").trim()!==prompt.replace(/\r\n/g,"\n").trim() || !enabled(send)) return "UNCERTAIN";
      clicked=true;send.click();
      // Require actual transition to a busy control; otherwise never retry blindly.
      for(let i=0;i<30;i++){
        if(stopped())return "SENT";
        await new Promise(r=>setTimeout(r,100));
      }
      return "UNCERTAIN";
    } catch {return "UNCERTAIN";}
  };
})();
