"""Test-only fresh-process synthetic router worker. Never packaged for users.

Uses common importer/generator/strict plan. OS, Xray traffic, USB and component
effects are synthetic; Linux owning runtime transactions are tested separately.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from routerkit_first_install import compile_selection, module
from routerkit_runtime_config import profiles_from_document


def main():
    destination = Path(sys.argv[1])  # Test temp path only; never a profile/source.
    value = json.loads(sys.stdin.buffer.read(2 * 1024 * 1024))
    documents = compile_selection(value)
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, document in documents.items():
        path = destination / name
        path.write_text(json.dumps(document))
        path.chmod(0o600)
    ports = [p["port"] for p in profiles_from_document(documents["03_inbounds.json"])]
    plan = module("routerkit-plan").build_plan(destination, Path("/opt"), strict=True)
    if plan["errors"]:
        return 1
    print(json.dumps({"ports": ports, "generated": sorted(documents), "strict_plan": True}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print("SYNTHETIC_TARGET_FAILED", file=sys.stderr)
        raise SystemExit(1)
