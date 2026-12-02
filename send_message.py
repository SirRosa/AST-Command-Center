"""Admit one immutable, configured GitHub v2 event to the existing queue."""
from cc_requests import HOME, Parser, add_reference, execute
from pathlib import Path
import sys


def main(argv=None, stdin=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv[:1]==["--scoped"]:
        from agent_control import scoped_script
        return scoped_script(argv[1:],action="send",stdin=stdin)
    parser = Parser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HOME)
    add_reference(parser)
    return execute("send", parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
