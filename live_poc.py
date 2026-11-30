"""Historical live UI POC is disabled pending a supported transport."""
import sys

def main():
    print("BLOCKED: historical ChatGPT UI transport disabled; use manual or supported transport.", file=sys.stderr)
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
