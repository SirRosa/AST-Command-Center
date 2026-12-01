"""Register a one-shot checkpoint resume intent (not a delivery)."""
from cc_requests import HOME, Parser, CANCEL_REASONS, add_reference, execute
from pathlib import Path


def main():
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
    args = parser.parse_args()
    return execute(args.command, args)


if __name__ == "__main__":
    raise SystemExit(main())
