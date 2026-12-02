"""CC-A2 isolated localhost transport candidate. No live ChatGPT implementation."""
from dataclasses import dataclass, field
import hmac
import json
import math
import re
import threading
import time
from typing import Callable

_FIXTURE = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/fixture/[a-z0-9-]+")
_ID = re.compile(r"[A-Za-z0-9._-]+")
_SCRIPT = r"""
(a) => {
  const unknown = reason => ({state:"UNKNOWN", reason});
  const visible = e => !!e && e.isConnected && !e.hidden &&
    e.getClientRects().length > 0 && getComputedStyle(e).visibility === "visible";
  const single = s => {
    const all = [...document.querySelectorAll(s)];
    return all.length === 1 && visible(all[0]) ? all[0] : null;
  };
  const enabled = e => visible(e) && !e.disabled && e.getAttribute("aria-disabled") !== "true";
  function inspect() {
    if (!/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/fixture\/[a-z0-9-]+$/.test(location.href)
        || location.href !== a.url) return unknown("URL_MISMATCH");
    if (document.readyState !== "complete" || document.visibilityState !== "hidden" ||
        document.hasFocus()) return unknown("TAB_NOT_READY");
    const root = single("[data-cc-fixture]");
    if (!root || root.dataset.ccProject !== a.project || root.dataset.ccAgent !== a.agent ||
        !root.dataset.ccInstance || !/^[0-9]+$/.test(root.dataset.ccRevision))
      return unknown("IDENTITY_UNKNOWN");
    if (root.dataset.ccLimit !== "clear") return unknown("SERVICE_UNKNOWN");
    if (root.dataset.ccState === "busy" || [...document.querySelectorAll("[data-cc-busy]")].some(visible))
      return {state:"BUSY",reason:"BUSY"};
    if (root.dataset.ccState !== "ready") return unknown("READINESS_UNKNOWN");
    const editor = single("[data-cc-editor]");
    const send = single("[data-cc-send]");
    if (!(editor instanceof HTMLTextAreaElement) || !enabled(editor) || editor.readOnly ||
        !(send instanceof HTMLButtonElement) || !enabled(send))
      return unknown("CONTROLS_NOT_READY");
    if (editor.value !== "") return unknown("DRAFT_PRESENT");
    return {state:"READY",reason:"READY",instance:root.dataset.ccInstance,
            revision:root.dataset.ccRevision};
  }
  if (a.action === "observe") return inspect();
  if (a.action !== "deliver") return {outcome:"NOT_SENT",reason:"PRE_INJECTION_ERROR"};
  const before = inspect();
  if (before.state !== "READY" || before.instance !== a.instance || before.revision !== a.revision)
    return {outcome:"NOT_SENT",reason:"STATE_CHANGED"};
  const prior = single("[data-cc-fixture]");
  if (prior.dataset.ccReceipt === a.event)
    return {outcome:"UNCERTAIN",reason:"RECEIPT_ALREADY_PRESENT"};
  const editor = single("[data-cc-editor]");
  const send = single("[data-cc-send]");
  // No focus(), selection, clipboard, keyboard, navigation or tab activation.
  // From the first write onward, even a failed click is an uncertain attempt.
  try {
    editor.value = a.prompt;
    editor.dispatchEvent(new Event("input",{bubbles:true}));
    const root = single("[data-cc-fixture]");
    if (location.href !== a.url || document.visibilityState !== "hidden" ||
        document.hasFocus() || !root || root.dataset.ccInstance !== a.instance ||
        root.dataset.ccProject !== a.project || root.dataset.ccAgent !== a.agent ||
        root.dataset.ccRevision !== a.revision || root.dataset.ccState !== "ready" ||
        root.dataset.ccLimit !== "clear" || [...document.querySelectorAll("[data-cc-busy]")].some(visible) ||
        single("[data-cc-editor]") !== editor || !enabled(editor) || editor.readOnly ||
        editor.value !== a.prompt || single("[data-cc-send]") !== send || !enabled(send))
      return {outcome:"UNCERTAIN",reason:"STATE_CHANGED"};
    send.click();
    // This receipt is produced by our fixture's own acceptance handler, NOT chat output.
    // BUSY alone is deliberately not evidence. Re-resolve identity after the click.
    const after = single("[data-cc-fixture]");
    if (location.href === a.url && document.visibilityState === "hidden" && !document.hasFocus() &&
        after && after.dataset.ccInstance === a.instance && after.dataset.ccProject === a.project &&
        after.dataset.ccAgent === a.agent && after.dataset.ccReceipt === a.event &&
        Number(after.dataset.ccRevision) === Number(a.revision)+1 && editor.value === "")
      return {outcome:"SENT",reason:"FIXTURE_RECEIPT"};
    return {outcome:"UNCERTAIN",reason:"RECEIPT_MISSING"};
  } catch (_) {
    return {outcome:"UNCERTAIN",reason:"TRANSPORT_ERROR"};
  }
}
"""


@dataclass(frozen=True)
class Target:
    project: str
    agent: str
    url: str = field(repr=False)

    def valid(self):
        if not all(isinstance(v, str) for v in (self.url, self.project, self.agent)):
            return False
        match = _FIXTURE.fullmatch(self.url)
        return bool(match and int(match.group(1)) <= 65535 and
                    _ID.fullmatch(self.project) and _ID.fullmatch(self.agent))


@dataclass(frozen=True)
class Observation:
    target: Target
    state: str
    observed_at: float
    reason: str
    instance: str = ""
    revision: str = ""


@dataclass(frozen=True)
class Delivery:
    outcome: str
    reason: str

    @property
    def queue_reason(self):
        """Map into the existing Queue.finish allowlist; do not mislabel receipt as BUSY."""
        if self.reason in {"URL_MISMATCH", "BUSY", "DRAFT_PRESENT", "TAB_NOT_READY",
                           "STATE_CHANGED", "TRANSPORT_ERROR", "PRE_INJECTION_ERROR"}:
            return self.reason
        return None if self.outcome == "SENT" else "TRANSPORT_RESULT"


class FixtureAdapter:
    """evaluate(url, script, args): unique registered fixture tab, no activation.
    The browser port MUST reject missing/duplicate tabs and not navigate or activate.
    No production port is supplied; this candidate can only access loopback fixtures.
    """
    def __init__(self, evaluate: Callable, max_age=2.0, clock=time.monotonic):
        if not math.isfinite(max_age) or max_age <= 0:
            raise ValueError("invalid observation age")
        self.evaluate, self.max_age, self.clock = evaluate, max_age, clock
        self._lock = threading.Lock()
        self._last_attempt = None  # Queue remains the durable owner of delivery and recovery.

    @staticmethod
    def _args(target):
        return {"url": target.url, "project": target.project, "agent": target.agent}

    def observe(self, target: Target) -> Observation:
        started = self.clock()
        if not target.valid():
            return Observation(target, "UNKNOWN", started, "URL_MISMATCH")
        try:
            raw = self.evaluate(target.url, _SCRIPT, dict(self._args(target), action="observe"))
            state, reason = raw["state"], raw["reason"]
            allowed = {"READY", "BUSY", "URL_MISMATCH", "TAB_NOT_READY", "IDENTITY_UNKNOWN",
                       "SERVICE_UNKNOWN", "READINESS_UNKNOWN", "CONTROLS_NOT_READY", "DRAFT_PRESENT"}
            if reason not in allowed or state not in {"READY", "BUSY", "UNKNOWN"}:
                raise ValueError("invalid observation")
            instance, revision = raw.get("instance", ""), raw.get("revision", "")
            if state == "READY" and (reason != "READY" or not isinstance(instance, str) or
                    not instance or not isinstance(revision, str) or
                    not re.fullmatch(r"[0-9]{1,12}", revision)):
                raise ValueError("invalid positive observation")
            if state != "READY":
                instance = revision = ""
            return Observation(target, state, started, reason, instance, revision)
        except Exception:
            return Observation(target, "UNKNOWN", started, "OBSERVATION_ERROR")

    def _fresh(self, obs):
        age = self.clock() - obs.observed_at
        return obs.state == "READY" and 0 <= age <= self.max_age

    def deliver(self, job: dict, observation: Observation, authorize: Callable) -> Delivery:
        """Consume an existing Queue.claim result, not a free-form prompt.
        authorize(job, target) must revalidate the exact live claim, route, correlation,
        pause and release state against the existing Queue immediately before dispatch.
        The browser check and mutation occur in one synchronous fixture operation.
        """
        target = observation.target
        with self._lock:
            if not target.valid():
                return Delivery("NOT_SENT", "URL_MISMATCH")
            try:
                if job["url"] != target.url or job["project"] != target.project or not all(
                    isinstance(job[k], str) and job[k] for k in ("event_id", "lease", "prompt")
                ):
                    return Delivery("NOT_SENT", "URL_MISMATCH")
                key = (job["event_id"], job["lease"])
                if key == self._last_attempt:
                    return Delivery("UNCERTAIN", "ATTEMPT_ALREADY_INVOKED")
                if not self._fresh(observation):
                    return Delivery("NOT_SENT", "STALE_OR_NOT_READY")
                fresh = self.observe(target)
                if not self._fresh(fresh) or (fresh.instance, fresh.revision) != (
                    observation.instance, observation.revision
                ):
                    return Delivery("NOT_SENT", "STATE_CHANGED")
                if authorize(job, target) is not True:
                    return Delivery("NOT_SENT", "CLAIM_REJECTED")
                if not self._fresh(fresh) or not self._fresh(observation):
                    return Delivery("NOT_SENT", "STALE_OR_NOT_READY")
                args = dict(self._args(target), action="deliver", instance=fresh.instance,
                            revision=fresh.revision, event=job["event_id"], prompt=job["prompt"])
            except Exception:
                return Delivery("NOT_SENT", "PRE_INJECTION_ERROR")
            self._last_attempt = key
            try:
                raw = self.evaluate(target.url, _SCRIPT, args)
                pair = (raw["outcome"], raw["reason"])
                if pair in {("SENT", "FIXTURE_RECEIPT"), ("NOT_SENT", "STATE_CHANGED"),
                            ("UNCERTAIN", "STATE_CHANGED"), ("UNCERTAIN", "RECEIPT_MISSING"),
                            ("UNCERTAIN", "RECEIPT_ALREADY_PRESENT"),
                            ("UNCERTAIN", "TRANSPORT_ERROR")}:
                    if pair[0] == "NOT_SENT":
                        self._last_attempt = None
                    return Delivery(*pair)
            except Exception:
                pass
            return Delivery("UNCERTAIN", "POST_INVOCATION_ERROR")

def authorize_claim(queue, job, target: Target) -> bool:
    """Optional exact pre-send guard against the current Queue, without a second queue.
    No mutation. The monitor still owns claim, cap, finish and restart reconciliation.
    A pause racing after this check cannot be made atomic with a browser call.
    """
    from command_center import prompt
    if not target.valid():
        return False
    try:
        with queue.db() as db:
            if db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] != "0":
                return False
            if db.execute("SELECT 1 FROM project_pauses WHERE project=?", (target.project,)).fetchone():
                return False
            row = db.execute("SELECT * FROM events WHERE id=?", (job["event_id"],)).fetchone()
            if (not row or row["project"] != target.project or row["recipient"] != target.agent or
                row["state"] != "DISPATCHING" or not row["lease"] or
                not hmac.compare_digest(row["lease"], job["lease"]) or
                row["claim_seq"] is None):
                return False
            event = json.loads(row["body"])
            if event["project_id"] != target.project or event["recipient"] != target.agent:
                return False
            agent = db.execute("SELECT * FROM agents WHERE project=? AND id=?",
                               (target.project, target.agent)).fetchone()
            return bool(agent and agent["state"] == "DISPATCHING" and
                        agent["correlation"] == event["correlation_id"] and
                        agent["url"] == target.url == job["url"] and
                        job["project"] == target.project and
                        job["prompt"] == queue.render_prompt(event) and not queue.released_after_claim(db, row))
    except Exception:
        return False
