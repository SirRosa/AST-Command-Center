/* Fixed, read-only isolated-world function. Do not collect text, draft, history,
 * response data, attributes with arbitrary values, private endpoints or network data. */
function inspectControls(expectedUrl, deadline) {
  const unknown=reason=>({state:"UNKNOWN",reason});
  if (!Number.isFinite(deadline) || Date.now() >= deadline) return unknown("MEASUREMENT_EXPIRED");
  if (!/^https:\/\/chatgpt\.com\/c\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(expectedUrl)
      || location.href!==expectedUrl) return unknown("URL_MISMATCH");
  if (document.readyState!=="complete") return unknown("PAGE_NOT_READY");
  const visible=e=>!!e && e.isConnected && !e.hidden &&
    e.getClientRects().length>0 && getComputedStyle(e).visibility==="visible";
  const controls=s=>[...document.querySelectorAll(s)].filter(visible);
  const count=a=>Math.min(a.length,2);
  const enabled=e=>!!e && !e.disabled && e.getAttribute("aria-disabled")!=="true";
  const stop=controls('button[data-testid="stop-button"],button[aria-label="Stop generating"],button[aria-label="Zatrzymaj"]');
  // Match known composer identifiers, plus bounded semantic controls inside a form.
  // Never query or read draft text, response content or arbitrary element attributes.
  const primary=[...document.querySelectorAll('#prompt-textarea')];
  const semantic=[...document.querySelectorAll('[data-testid="composer-input"],[data-testid="prompt-textarea"],form [contenteditable="true"][role="textbox"],form textarea')];
  const editors=[...new Set([...primary,...semantic])].filter(visible);
  const send=controls('button[data-testid="send-button"],button[aria-label="Send"],button[aria-label="Wyślij"]');
  const editor=editors.length===1?editors[0]:null;
  const metadata={
    hidden:document.hidden,focused:document.hasFocus(),
    stopCount:count(stop),stopEnabled:stop.length===1 && enabled(stop[0]),
    primaryEditorCount:count(primary),semanticEditorCount:count(semantic),
    editorCount:count(editors),editorEditable:!!editor && enabled(editor) &&
      !editor.readOnly && (editor.isContentEditable || editor instanceof HTMLTextAreaElement),
    sendCount:count(send),sendEnabled:send.length===1 && enabled(send[0])
  };
  // This is a candidate negative signal only. Never return READY.
  // Empty draft, service restrictions, true idle, exact acceptance are unproven.
  return {state:stop.length===1?"BUSY_CANDIDATE":"UNKNOWN",
    reason:stop.length===1?"STOP_VISIBLE":stop.length>1?"STOP_AMBIGUOUS":"POSITIVE_READINESS_UNVERIFIED",
    metadata};
}
