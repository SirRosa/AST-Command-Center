/* Read-only proposal for a separately identified sandbox conversation.
 * Operator must supply the exact sandbox URL from local registration.
 * Never installed in the fixture extension; no send, no history/output access.
 */
(expectedUrl) => {
  const unknown = reason => ({state:"UNKNOWN",reason});
  if (!/^https:\/\/chatgpt\.com\/c\/[a-f0-9-]{36}$/.test(expectedUrl) ||
      location.href !== expectedUrl) return unknown("URL_MISMATCH");
  if (document.readyState !== "complete") return unknown("PAGE_NOT_READY");
  const visible = e => !!e && e.isConnected && !e.hidden &&
    e.getClientRects().length > 0 && getComputedStyle(e).visibility === "visible";
  const controls = s => [...document.querySelectorAll(s)].filter(visible);
  // Only operational control metadata; no textContent/innerText of chat messages.
  const stops=controls('button[data-testid="stop-button"],button[aria-label="Stop generating"],button[aria-label="Zatrzymaj"]');
  const editors=controls('#prompt-textarea');
  const sends=controls('button[data-testid="send-button"],button[aria-label="Send"],button[aria-label="Wyślij"]');
  const editor=editors.length===1?editors[0]:null;
  const send=sends.length===1?sends[0]:null;
  const metadata={hidden:document.hidden,focused:document.hasFocus(),
    stopVisible:stops.length>0,editorUnique:!!editor,
    editorEditable:!!editor && (editor.isContentEditable || editor instanceof HTMLTextAreaElement) &&
      editor.getAttribute("aria-disabled")!=="true" && !editor.disabled && !editor.readOnly,
    sendUnique:!!send,sendEnabled:!!send && !send.disabled && send.getAttribute("aria-disabled")!=="true"};
  // No reliable positive proof of service availability or completion/receipt.
  // Never infer READY merely from an enabled editor or missing stop button.
  return {state:stops.length?"BUSY":"UNKNOWN",
    reason:stops.length?"STOP_VISIBLE":"POSITIVE_READINESS_UNVERIFIED",metadata};
}
