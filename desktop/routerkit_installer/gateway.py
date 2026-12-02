"""One default gateway hint. Never enumerates or probes a subnet."""
import ipaddress
import json
import os
from pathlib import Path
import socket
import struct
import subprocess


def default_gateway():
    try:
        if os.name == "nt":
            result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                "Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1 -ExpandProperty NextHop"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5, creationflags=0x08000000)
            candidate = result.stdout.decode().strip() if result.returncode == 0 else ""
        else:
            rows = [r.split() for r in Path("/proc/net/route").read_text().splitlines()[1:]]
            rows = [r for r in rows if len(r) >= 8 and r[1] == "00000000" and int(r[3], 16) & 2]
            row = min(rows, key=lambda r: int(r[6]))
            candidate = socket.inet_ntoa(struct.pack("<I", int(row[2], 16)))
        address = ipaddress.IPv4Address(candidate)
        return "https://" + str(address) if address.is_private and not address.is_loopback else ""
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return ""
