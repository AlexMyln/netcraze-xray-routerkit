#!/usr/bin/env python3
"""Internal read-only copied-bundle check; never acquire a writer/recovery lock."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from routerkit_subscription import inspect


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        return 2
    try:
        inspect(Path(args[0]))
        return 0
    except Exception:
        # Called with suppressed helper output. Never expose protected data even
        # when invoked directly for diagnosis.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
