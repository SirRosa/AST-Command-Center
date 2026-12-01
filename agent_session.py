"""DEC-010: invoke existing scoped agent CLI using one local session credential.

Only status/send, no provisioning, delivery, pause, recovery or renewal.
The session selector is a locator, not authentication or OS isolation.
"""
import hashlib
import hmac
import json
from pathlib import Path
import os
import sqlite3
import subprocess
import time

import agent_control as ac
import command_center as cc
import operator_workflow as ow


def main(argv=None):
    parser = ac.AgentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=ac.OPERATOR_HOME)
    parser.add_argument("--session", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--agent", required=True)
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("status")
    send = subs.add_parser("send")
    for key in ("recipient", "event-id", "correlation-id", "commit"):
        send.add_argument("--" + key, required=True)
    send.add_argument("--release-correlation-id")
    args = parser.parse_args(argv)
    try:
        ow.require(os.name == "nt")
        q = ow.AttachedQueue(args.home)
        with q.db() as c:
            root, data = ow.manifest(args.home, args.session)
            ow.require(data["revoked_at"] is None and time.time() < data["expires_at"])
            matches = [a for a in data["actors"] if a["spec"]["project"] == args.project
                       and a["spec"]["agent"] == args.agent]
            ow.require(len(matches) == 1)
            actor = matches[0]
            spec = actor["spec"]
            ow.require(args.action in spec["actions"])
            g = ow.owned_grant(ow.policy(args.home), actor)
            ow.require(g is not None and time.time() < g["expires_at"]
                       and g["expires_at"] == data["expires_at"])
            source, routes = ow.scope(c, args.home, spec)
            ow.require(hmac.compare_digest(ow.digest([source, routes]), actor["scope_digest"]))
            path = ow.regular(ow.credential_path(root, args.project, args.agent))
            ow.windows_acl([root, path])
            cli = ["--home", str(args.home), args.action]
            if args.action == "send":
                ow.require(args.recipient in spec["recipients"]
                           and isinstance(args.commit, str) and cc.SHA.fullmatch(args.commit))
                ow.ident(args.event_id); ow.ident(args.correlation_id)
                if args.release_correlation_id is not None: ow.ident(args.release_correlation_id)
                cli.extend(["--recipient", args.recipient, "--event-id", args.event_id,
                            "--correlation-id", args.correlation_id, "--repository", source["repository"],
                            "--commit", args.commit, "--path",
                            source.get("event_directory", "events") + "/" + args.event_id + ".json"])
                if args.release_correlation_id is not None:
                    cli.extend(["--release-correlation-id", args.release_correlation_id])
        # Do not keep a DB transaction open across the existing CLI.
        # Credential stays local; same handle is passed as stdin, never argv/env.
        with path.open("r", encoding="ascii") as stream:
            token = stream.read(257)
            ow.require(len(token) < 257 and ac.TOKEN.fullmatch(token.strip())
                       and hmac.compare_digest(hashlib.sha256(token.strip().encode("ascii")).hexdigest(),
                                               actor["token_sha256"]))
            del token
            stream.seek(0)
            return ac.main(cli, stdin=stream)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error,
            subprocess.SubprocessError, OverflowError):
        print(json.dumps({"result": "REJECTED", "reason": "SESSION_SCOPE_OR_VALIDATION_FAILED"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
