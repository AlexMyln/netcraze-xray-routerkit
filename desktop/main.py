"""Public portable app entrypoint. No command-line secret or test switches."""
from pathlib import Path
import multiprocessing
import sys

BASE = Path(__file__).resolve().parent
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(BASE.parent / "scripts"))
from routerkit_installer.gui import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
