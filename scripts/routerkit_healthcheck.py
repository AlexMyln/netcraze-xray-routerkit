#!/usr/bin/env python3
"""Read-only healthcheck; required runtime and HTTPS failures are nonzero."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path

from routerkit_autostart import AutostartPaths, verify_runtime
from routerkit_runtime_config import RuntimeConfigError, configured_ports

PROBE_URL = "https://api.ipify.org"


def probe(root, port=None):
    command = [str(root / "bin/curl"), "--disable", "-4", "--fail", "--silent",
               "--proto", "=https", "--connect-timeout", "10", "--max-time", "30",
               "--output", "/dev/null", "--noproxy", "*" if port is None else ""]
    if port is not None:
        command += ["--proxy", "socks5h://127.0.0.1:%d" % port]
    command.append(PROBE_URL)
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=35).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def healthcheck(root=Path("/opt"), *, proc_root=Path("/proc")):
    print("===== environment =====")
    print(platform.system(), platform.machine())
    print("===== init scripts =====")
    for name in ("S23xray-direct", "S24xray"):
        path = root / "etc/init.d" / name
        print(name + ": " + ("present" if path.is_file() and not path.is_symlink() else "absent/unsafe"))
    try:
        ports = configured_ports(root / "etc/xray/configs")
    except RuntimeConfigError:
        print("FAIL: RouterKit profile configuration is missing or unsafe.")
        return 1
    # PORTS must never let an environment override hide a configured profile.
    override = os.environ.get("PORTS")
    if override is not None and (len(override.split("|")) != len(ports)
                                 or set(override.split("|")) != {str(port) for port in ports}):
        print("FAIL: PORTS override does not match the configured profiles.")
        return 1
    print("===== strict process/listener ownership =====")
    runtime = verify_runtime(AutostartPaths(root), proc_root=proc_root, expected_ports=ports)
    print("PASS" if runtime.ok else "FAIL: Xray identity or loopback listener ownership.")
    for port in ports:
        print("127.0.0.1:%d: %s" % (port, "PASS" if port in runtime.listeners and runtime.ok else "FAIL"))
    print("===== firewall diagnostics =====")
    for tool in ("iptables-save", "ip6tables-save"):
        executable = shutil.which(tool)
        if executable is None:
            print(tool + ": unavailable")
            continue
        # Print a summary only; raw firewall rules can include private comments.
        try:
            result = subprocess.run([executable], capture_output=True, timeout=10)
            markers = any(word in result.stdout.lower() for word in (b"xkeen", b"tproxy", b"61219"))
            print(tool + (": inspect transparent-routing markers" if markers else ": no legacy markers")
                  if result.returncode == 0 else tool + ": diagnostic failed")
        except (OSError, subprocess.TimeoutExpired):
            print(tool + ": diagnostic unavailable")
    print("===== HTTPS checks =====")
    ok = runtime.ok
    for port in (None,) + ports:
        passed = probe(root, port)
        print(("direct" if port is None else "127.0.0.1:%d" % port) + (": PASS" if passed else ": FAIL"))
        ok = ok and passed
    return 0 if ok else 1


def main():
    try:
        return healthcheck()
    except (OSError, ValueError):
        print("FAIL: healthcheck could not complete safely.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
