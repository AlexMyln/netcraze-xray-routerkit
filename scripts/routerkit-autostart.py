#!/usr/bin/env python3
"""Public CLI; strict runtime verification lives in the shared core."""

from routerkit_autostart import main


if __name__ == "__main__":
    raise SystemExit(main())
