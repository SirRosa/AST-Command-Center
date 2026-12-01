"""Admit one immutable, configured GitHub v2 event to the existing queue."""
from cc_requests import HOME, Parser, add_reference, execute
from pathlib import Path


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HOME)
    add_reference(parser)
    return execute("send", parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
