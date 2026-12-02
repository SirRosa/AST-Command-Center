"""Register a one-shot checkpoint resume intent (not a delivery)."""
from cc_requests import HOME, Parser, CANCEL_REASONS, add_reference, execute
from pathlib import Path
import sys


def main(argv=None, stdin=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv[:1]==["--scoped"]:
        from agent_control import scoped_script
        return scoped_script(argv[1:],stdin=stdin)
    parser = Parser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HOME)
    subs = parser.add_subparsers(dest="command", required=True)
    add_reference(subs.add_parser("reserve"))
    for action in ("status", "cancel"):
        sub = subs.add_parser(action)
        for key in ("project", "agent", "release-correlation-id"):
            sub.add_argument("--"+key, required=True)
        if action == "cancel":
            sub.add_argument("--reason", choices=CANCEL_REASONS, required=True)
    args = parser.parse_args(argv)
    return execute(args.command, args)


if __name__ == "__main__":
    raise SystemExit(main())
