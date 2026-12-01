#!/usr/bin/env python3
"""Private target-side candidate checks; stdout/stderr must remain suppressed."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from routerkit_autostart import AutostartPaths, verify_runtime
from routerkit_healthcheck import probe
from routerkit_migration import export_installed
from routerkit_runtime_config import configured_ports
from routerkit_profile_source import load_json_payload
from routerkit_subscription import load_source, fetch_nodes, updated_outbounds, active_snapshot, source_path, cron_path, read as read_subscription, CRON, verify_cron
from routerkit_control import read, run
from routerkit_routing import reconcile_candidate_state

class SourceHandoff(Exception):
    pass

def validate(root, binary, directory):
    values = [load_json_payload(read(directory / name)[0].decode()) for name in ("03_inbounds.json", "04_outbounds.json")]
    export_installed(*values)  # canonical JSON dependency/alias gates, both settings shapes
    before = {p.name: read(p) for p in directory.iterdir()}
    reconcile_candidate_state(Path(__file__).resolve().parents[1], root, directory)
    if {p.name: read(p) for p in directory.iterdir()} != before:
        raise ValueError("Direct rules need an explicit reconciliation handoff")
    if cron_path(root).exists() and read_subscription(cron_path(root)) != CRON.encode():
        raise SourceHandoff()
    if source_path(root).exists():
        try:
            source = load_source(root)
            # A recurring URI response cannot be silently adopted into JSON-only.
            updated_outbounds(active_snapshot(root), source, fetch_nodes(source["url"]))
        except Exception:
            raise SourceHandoff() from None
    run([str(binary), "run", "-test", "-confdir", str(directory)], 45)

def health(root, traffic):
    ports = configured_ports(root / "etc/xray/configs")
    if not verify_runtime(AutostartPaths(root), expected_ports=ports).ok:
        raise ValueError("runtime")
    if traffic and not all(probe(root, port) for port in (None,) + ports):
        raise ValueError("traffic")

def main():
    try:
        mode, root = sys.argv[1], Path(sys.argv[2])
        if mode == "validate":
            validate(root, Path(sys.argv[3]), Path(sys.argv[4]))
        elif mode == "schedule":
            path = cron_path(root)
            if path.exists() and (read_subscription(path) != CRON.encode() or not verify_cron(root)):
                raise ValueError("scheduler")
            bundle = root / "lib/routerkit/subscription"
            if (bundle / "routerkit-subscription.py").exists():
                # Recovery may have restored a pre-adoption worker bundle that
                # predates the copied checker. Import its existing read-only API;
                # never require a new helper in the accepted before-tuple.
                run([str(root / "bin/python3"), "-I", "-B", "-c",
                    "import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import routerkit_subscription as s;s.inspect(Path(sys.argv[2]))",
                    str(bundle), str(root)], 15)
        else:
            health(root, mode == "health")
        return 0
    except SourceHandoff:
        return 4
    except Exception:
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
