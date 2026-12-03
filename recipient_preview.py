"""Read-only projection of explicitly supplied, trusted test fixture records.

Commit/path association is supplied by the trusted fixture manifest, not
discovered from Git or a user URL. Blob pins verify the exact local bytes.
No Queue, network, filesystem, transport or platform evidence interface.
"""
from dataclasses import dataclass
import hashlib
import json
import re

KINDS = ("receipt", "result", "terminal")


@dataclass(frozen=True)
class Pin:
    kind: str
    commit: str
    blob: str


@dataclass(frozen=True)
class Record:
    kind: str
    commit: str
    content: bytes


@dataclass(frozen=True)
class FixturePreview:
    task_id: str
    recipient: str
    repository: str
    pins: tuple[Pin, ...]
    records: tuple[Record, ...]


@dataclass(frozen=True)
class Projection:
    receipt: str = "UNKNOWN"
    terminal: str = "UNKNOWN"
    result_link: str = ""
    reason: str = ""
    errors: tuple[str, ...] = ()


def git_blob(content):
    return hashlib.sha1(b"blob "+str(len(content)).encode("ascii")+b"\0"+content,
                        usedforsecurity=False).hexdigest()


def _match(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _object(content):
    value = json.loads(content.decode("utf-8"), object_pairs_hook=_unique_pairs)
    if type(value) is not dict:
        raise ValueError("object required")
    return value


def project(fixture):
    if (type(fixture) is not FixturePreview
            or not _match(r"[A-Za-z0-9_-]{1,120}",fixture.task_id)
            or not _match(r"[A-Za-z0-9_-]{1,120}",fixture.recipient)
            or not _match(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+",fixture.repository)
            or fixture.repository.rsplit("/",1)[1] in (".","..")
            or type(fixture.pins) is not tuple
            or not all(type(p) is Pin and _match(r"[a-f0-9]{40}",p.commit)
                       and _match(r"[a-f0-9]{40}",p.blob) for p in fixture.pins)
            or tuple(p.kind for p in fixture.pins) != KINDS
            or len({p.commit for p in fixture.pins}) != len(KINDS)
            or type(fixture.records) is not tuple):
        return Projection(errors=("Nieprawidłowy manifest fixture.",))
    pins = {p.kind:p for p in fixture.pins}
    seen = {}
    positions = {}
    invalid = set()
    errors = []

    def reject(kind, message):
        invalid.add(kind)
        if message not in errors:
            errors.append(message)

    for index, record in enumerate(fixture.records):
        if type(record) is not Record or record.kind not in KINDS:
            reject("terminal", "Nieznany rekord fixture.")
            continue
        kind = record.kind
        if kind in seen:
            if record != seen[kind]:
                reject(kind, "Sprzeczny duplikat: "+kind)
            continue  # identical duplicate is a no-op, not another declaration
        seen[kind] = record
        positions[kind] = index
        if (record.commit != pins[kind].commit or type(record.content) is not bytes
                or not 0 < len(record.content) <= 8192
                or git_blob(record.content) != pins[kind].blob):
            reject(kind, "Błędny pin lub format: "+kind)

    receipt = "UNKNOWN"
    if "receipt" in seen and "receipt" not in invalid:
        try:
            data = _object(seen["receipt"].content)
            if data != {"task_id":fixture.task_id, "recipient":fixture.recipient,
                        "status":"ODEBRANE"}:
                raise ValueError("identity/status")
            receipt = "ODEBRANE"
        except (ValueError, UnicodeError, RecursionError):
            reject("receipt", "Błędna deklaracja odbioru.")

    result_ok = False
    if "result" in seen and "result" not in invalid:
        try:
            if (receipt != "ODEBRANE" or positions["receipt"] >= positions["result"]
                    or not seen["result"].content.decode("utf-8").strip()):
                raise ValueError("order/content")
            result_ok = True
        except (ValueError, UnicodeError):
            reject("result", "Wynik bez wcześniejszego odbioru lub błędna treść.")

    terminal = "UNKNOWN"
    link = reason = ""
    if "terminal" in seen and "terminal" not in invalid:
        try:
            data = _object(seen["terminal"].content)
            if (receipt != "ODEBRANE" or positions["receipt"] >= positions["terminal"]
                    or data.get("task_id") != fixture.task_id
                    or ("recipient" in data and data["recipient"] != fixture.recipient)):
                raise ValueError("identity/order")
            keys = set(data)-{"recipient"}
            if data.get("status") == "GOTOWE":
                expected = "https://github.com/"+fixture.repository+"/commit/"+pins["result"].commit
                if (keys != {"task_id","status","result_commit"} or not result_ok
                        or positions["result"] >= positions["terminal"]
                        or data["result_commit"] != expected):
                    raise ValueError("result/link/order")
                terminal, link = "GOTOWE", expected
            elif data.get("status") == "BLOKER":
                value = data.get("reason")
                if (keys != {"task_id","status","reason"} or "result" in invalid
                        or ("result" in positions and positions["result"] >= positions["terminal"])
                        or not isinstance(value,str) or not 0 < len(value.strip()) <= 1000):
                    raise ValueError("reason/order")
                value.encode("utf-8")  # reject unpaired JSON surrogates before HTML rendering
                terminal, reason = "BLOKER", value.strip()
            else:
                raise ValueError("status")
        except (ValueError, UnicodeError, RecursionError):
            reject("terminal", "Błędna deklaracja końcowa, pin, wynik lub kolejność.")
    return Projection(receipt,terminal,link,reason,tuple(errors))
