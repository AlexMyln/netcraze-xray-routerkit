"""Portable release metadata owner, shared by target updater and desktop seed preflight.

No target execution, trust creation, download, or filesystem mutation.
"""
import json
import re
import time
from pathlib import PurePosixPath
from urllib.parse import urlsplit
ABI = 1

class PackageSchemaError(ValueError):
    pass

def fail(code):
    raise PackageSchemaError(code)

def digest(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()

def decode(data):
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                fail("DUPLICATE_KEY")
            value[key] = item
        return value
    return json.loads(data, object_pairs_hook=pairs)

def safe_relative(name):
    return (isinstance(name, str) and bool(name) and "\\" not in name
        and not any(c.isspace() or ord(c) < 32 for c in name)
        and str(PurePosixPath(name)) == name and not name.startswith("/")
        and all(p not in (".", "..") for p in name.split("/")))

REPOSITORY = "AlexMyln/netcraze-xray-routerkit"
SCHEMA = "routerkit.release.v1"
TRUST_SCHEMA = "routerkit.update-trust.v1"
MAX_PACKAGE = 16 * 1024 * 1024
MAX_FILE = 4 * 1024 * 1024
MAX_ENTRIES = 256
# DER SubjectPublicKeyInfo, RFC 8410 Ed25519 AlgorithmIdentifier + 32-byte key.
ED25519_SPKI = bytes.fromhex("302a300506032b6570032100")
REQUIRED = {"scripts/routerkit.py", "scripts/routerkit_control.py", "scripts/routerkit_update.py",
            "scripts/routerkit_subscription.py", "scripts/routerkit_subscription_check.py",
            "scripts/routerkit_update_candidate.py", "templates/S23xray-direct", "manifests/xray-artifacts.json"}

PANEL_FILES = {"scripts/routerkit_home.py", "scripts/routerkit_home_native.py",
               "scripts/routerkit_panel.py", "scripts/routerkit_panel_boot.py",
               "assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"}


def release_url(url, *, channel=False):
    if not isinstance(url, str):
        fail("URL_POLICY")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.query or parsed.fragment
            or not re.fullmatch(r"/" + REPOSITORY + r"/releases/download/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", parsed.path)
            or "/latest/" in parsed.path.lower()):
        fail("URL_POLICY")
    return url


def validate_trust(data):
    value = decode(data)
    if (not isinstance(value, dict) or set(value) != {"schema", "public_key_der", "fingerprint", "metadata_url", "minimum_sequence"}
            or value["schema"] != TRUST_SCHEMA or type(value["minimum_sequence"]) is not int or value["minimum_sequence"] < 1):
        fail("TRUST_INVALID")
    try:
        key = bytes.fromhex(value["public_key_der"])
    except (ValueError, TypeError):
        fail("TRUST_INVALID")
    if len(key) != 44 or not key.startswith(ED25519_SPKI) or digest(key) != value["fingerprint"]:
        fail("TRUST_INVALID")
    release_url(value["metadata_url"], channel=True)
    return value

def validate_metadata(data, *, validate_xray, now=None, minimum=1):
    value = decode(data)
    if (not isinstance(value, dict) or set(value) != {"schema", "repository", "version", "sequence", "expires", "source_commit", "compatibility", "package", "files", "xray", "worker_bundle"}
            or value["schema"] != SCHEMA or value["repository"] != REPOSITORY
            or not isinstance(value["version"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value["version"])
            or type(value["sequence"]) is not int or value["sequence"] < minimum
            or type(value["expires"]) is not int or value["expires"] <= (int(time.time()) if now is None else now)
            or not isinstance(value["source_commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", value["source_commit"])):
        fail("METADATA_INVALID_OR_EXPIRED")
    if not isinstance(value["compatibility"], dict) or any(type(value["compatibility"].get(k)) is not int for k in ("control_abi", "config_schema")) or value["compatibility"] != {"control_abi": ABI, "architecture": "linux-arm64", "config_schema": 1, "source_format": "json"}:
        fail("COMPATIBILITY_HANDOFF")
    package = value["package"]
    if (not isinstance(package, dict) or set(package) != {"url", "sha256", "size"}
            or not isinstance(package["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", package["sha256"])
            or type(package["size"]) is not int or not 1 <= package["size"] <= MAX_PACKAGE):
        fail("PACKAGE_RECORD_INVALID")
    release_url(package["url"])
    files = value["files"]
    if not isinstance(files, dict) or not REQUIRED.issubset(files) or not len(files) <= MAX_ENTRIES:
        fail("FILES_INVALID")
    if PANEL_FILES.intersection(files) and not PANEL_FILES.issubset(files):
        fail("PANEL_FILES_INCOMPLETE")
    bundle = value["worker_bundle"]
    if (not isinstance(bundle, list) or not 1 <= len(bundle) <= 32 or len(bundle) != len(set(bundle))
            or any(not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.py", name) or "scripts/" + name not in files for name in bundle)
            or "routerkit-subscription.py" not in bundle):
        fail("WORKER_BUNDLE_INVALID")
    total = 0
    for name, record in files.items():
        if (not allowed_content(name) or not isinstance(record, dict) or set(record) != {"sha256", "size", "mode"}
                or not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
                or type(record["size"]) is not int or not 0 < record["size"] <= MAX_FILE or type(record["mode"]) is not int or record["mode"] != 0o600):
            fail("FILES_INVALID")
        total += record["size"]
    if total > MAX_PACKAGE:
        fail("FILES_BOUND")
    try:
        validate_xray(value["xray"])
    except (ValueError, TypeError):
        fail("XRAY_PIN_INVALID")
    return value

def allowed_content(name):
    if not safe_relative(name):
        return False
    return (bool(re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.(py|sh)", name))
            or name in ("templates/S23xray-direct", "manifests/xray-artifacts.json")
            or bool(re.fullmatch(r"routing/services/[a-z0-9_-]+\.json", name))
            or name in ("assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"))
