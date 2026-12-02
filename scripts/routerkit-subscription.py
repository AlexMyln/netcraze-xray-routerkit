#!/usr/bin/env python3
"""Guard recovery before importing a copied worker, when ABI 1 is adopted."""
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    control = Path("/opt/lib/routerkit/control-v1/routerkit_control.py")
    if os.path.lexists(control):
        os.execv("/opt/bin/python3", ["/opt/bin/python3", "-I", "-B", str(control), "cli", "subscription"] + sys.argv[1:])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from routerkit_subscription import main
    raise SystemExit(main())
