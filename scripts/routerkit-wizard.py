#!/usr/bin/env python3
"""Removed URI wizard: use the protected JSON profile-source command."""
import sys


def main(argv=None):
    print("Legacy wizard removed. Use routerkit profile-source with Xray JSON.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
