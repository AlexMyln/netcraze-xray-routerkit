#!/usr/bin/env python3
"""Offline firmware evidence ledger. Never executes target code or router commands.

This is an audit/acceptance tool, not a replacement runtime/native gate. Public
archive identities and release-note labels are deliberately separate evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

SCHEMA = "routerkit.firmware-compatibility.v1"
DEFAULT = Path(__file__).resolve().parents[1] / "hardware/routerkit-firmware-compatibility.v1.json"
ROOT = DEFAULT.parents[1]
REPOSITORY_KINDS = {"historical_record", "synthetic_run", "source_contract", "hardware_record"}
OPS = ("bootstrap_install", "json_profiles", "subscription", "native_policy",
       "panel_lan", "package_update", "reboot", "panel_remote")
CHANNELS = {"main", "preview", "dev", "lts-4.3"}
NATIVE_IDENTITY = ('NC-3812', '5.1.5', '5.01.C.5.0-0')
NATIVE_CONTRACT = 'nc3812-netcrazeos-5.1.5'
HASH = re.compile(r"[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
MODEL = re.compile(r"(?:NC|NAP|NS|NPA)-[0-9]{3,5}[A-Z]?\Z")
BUILD = re.compile(r"[0-9]+\.[0-9]{2}\.[ABC]\.[0-9]+\.[0-9]+-[0-9]+\Z")
DISPLAY = re.compile(r"[0-9]+\.[0-9]+(?:\.[0-9]+){0,2}(?: (?:Alpha|Beta|RC) [0-9]+)?\Z")
KINDS = {"catalog", "product", "entware_guide", "package_matrix", "release_notes",
         "archive", "vendor_notice", "component_guide", "entware_catalog", "cli_reference",
         "historical_record", "synthetic_run", "source_contract", "hardware_record"}
VENDOR_HOSTS = {"netcraze.ru", "support.netcraze.ru", "blog.netcraze.ru",
                "osvault.netcraze.ru", "files.support.netcraze.ru", "bin.entware.net"}


class EvidenceError(ValueError):
    pass


def require(value, message):
    if not value:
        raise EvidenceError(message)


def keys(value, expected, label):
    require(isinstance(value, dict) and set(value) == set(expected.split()), label + ": fields")


def date(value):
    require(isinstance(value, str), "date type")
    try:
        require(dt.date.fromisoformat(value).isoformat() == value, "date format")
    except ValueError:
        raise EvidenceError("date format") from None
    return value


def identifier(value, pattern, label, nullable=False):
    require((nullable and value is None) or
            (isinstance(value, str) and len(value) <= 240 and pattern.fullmatch(value) is not None), label)


def unique(items, field):
    require(isinstance(items, list) and all(isinstance(x, dict) and isinstance(x.get(field), str)
            and x[field] for x in items), "record list")
    result = {x[field]: x for x in items}
    require(len(result) == len(items), "duplicate " + field)
    return result


def load(path=DEFAULT):
    def pairs(items):
        d = {}
        for k, v in items:
            require(k not in d, "duplicate JSON key")
            d[k] = v
        return d
    with Path(path).open('rb') as stream:
        raw = stream.read(2 * 1024 * 1024 + 1)
    require(len(raw) <= 2 * 1024 * 1024, "manifest too large")
    try:
        data = json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, UnicodeError):
        raise EvidenceError("invalid JSON ledger") from None
    validate(data)
    return data


def validate(data):
    keys(data, "schema as_of routerkit_revision xray catalog_source sources models releases archives operations historical hardware synthetic limitations", "ledger")
    require(data["schema"] == SCHEMA, "schema")
    as_of = date(data["as_of"])
    identifier(data["routerkit_revision"], COMMIT, "source revision")
    keys(data["xray"], "version archive_sha256", "xray")
    require(isinstance(data["xray"]["version"], str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", data["xray"]["version"]) is not None, "xray version")
    identifier(data["xray"]["archive_sha256"], HASH, "xray pin")
    for field in ("releases", "archives", "operations", "historical", "hardware", "synthetic", "limitations"):
        require(isinstance(data[field], list), "ledger list type")
    sources = unique(data["sources"], "id")
    models = unique(data["models"], "model")
    for s in sources.values():
        keys(s, "id kind location retrieved_at sha256 models channel facts" +
             (" revision" if s.get("kind") in REPOSITORY_KINDS else ""), "source")
        require(s["kind"] in KINDS and date(s["retrieved_at"]) <= as_of, "source kind/date")
        identifier(s["sha256"], HASH, "source hash")
        require(isinstance(s["models"], list) and len(set(s["models"])) == len(s["models"]) and set(s["models"]) <= set(models), "source scope")
        require(s["channel"] is None or s["channel"] in CHANNELS, "source channel")
        if s["kind"] in {"archive", "release_notes"}:
            require(isinstance(s["facts"], list), "source fact list")
            for fact in s["facts"]:
                if s["kind"] == "archive":
                    require(isinstance(fact, str), "archive source fact")
                else:
                    require(isinstance(fact, list) and len(fact) == 2, "release source fact")
                    identifier(fact[0], DISPLAY, "source display")
                    require(fact[1] is None or date(fact[1]) <= as_of, "source release date")
        loc = s["location"]
        require(isinstance(loc, str), "source location")
        if s["kind"] in REPOSITORY_KINDS:
            identifier(s['revision'], COMMIT, 'evidence revision')
            if s['kind'] in {'source_contract', 'synthetic_run'}:
                require(s['revision'] == data['routerkit_revision'], 'runtime evidence revision mismatch')
            require(re.fullmatch(r"(?:docs|scripts|tests|hardware)/[A-Za-z0-9_./-]+", loc) is not None
                    and ".." not in loc.split("/"), "repository source path")
        else:
            u = urlsplit(loc)
            require(u.scheme == "https" and u.hostname in VENDOR_HOSTS and not u.query and not u.fragment
                    and u.netloc == u.hostname, "public vendor URL")
    def ref(sid, kind, model=None, channel=None):
        require(sid in sources, "missing evidence")
        s = sources[sid]
        require(s["kind"] in kind, "evidence kind")
        if model is not None:
            require(model in s["models"], "evidence model mismatch")
        if channel is not None:
            require(s["channel"] == channel, "evidence channel mismatch")
        return s
    catalog = ref(data["catalog_source"], {"catalog"})
    require(set(catalog["models"]) == set(models), "catalog universe mismatch")
    for m in models.values():
        keys(m, "model name role ram_mb usb_storage ext4 opkg architecture product_source architecture_source lifecycle_status lifecycle_source classification reason", "model")
        identifier(m["model"], MODEL, "model index")
        require(m["role"] in {"router", "extender", "access_point", "accessory"}, "role")
        require(m["architecture"] in {None, "aarch64", "mipsel", "mips", "armv7"}, "architecture")
        require(m["ram_mb"] is None or (type(m["ram_mb"]) is int and m["ram_mb"] > 0), "RAM")
        require(all(type(m[k]) is bool for k in ("usb_storage", "ext4", "opkg")), "prerequisite types")
        require(isinstance(m["reason"], str) and m["reason"], "prerequisite reason")
        product = ref(m["product_source"], {"product"}, m["model"])
        require(product["facts"] == {k: m[k] for k in ("role", "ram_mb", "usb_storage", "ext4", "opkg")}, "product fact mismatch")
        require(m["lifecycle_status"] in {"standard_updates", "unknown", "not_applicable"}, "lifecycle")
        if m["lifecycle_status"] == "standard_updates":
            ref(m["lifecycle_source"], {"release_notes"}, m["model"])
        else:
            require(m["lifecycle_source"] is None, "unknown lifecycle evidence")
        if m["architecture"] is not None:
            arch = ref(m["architecture_source"], {"entware_guide", "package_matrix"}, m["model"])
            require(arch["facts"] == {"architecture": m["architecture"]}, "architecture fact mismatch")
        else:
            require(m["architecture_source"] is None, "unknown architecture evidence")
        eligible = (m["role"] == "router" and m["usb_storage"] and m["ext4"] and m["opkg"]
                    and m["architecture"] == "aarch64" and (m["ram_mb"] or 0) >= 512)
        expected = "source_reviewed_candidate" if eligible else "excluded_by_prerequisites"
        require(m["classification"] == expected, "static prerequisite promotion")
    def identity(r):
        require(r["model"] in models and r["channel"] in CHANNELS, "unknown model/channel")
        identifier(r["display_version"], DISPLAY, "display version", nullable=True)
        identifier(r["exact_build"], BUILD, "exact build", nullable=True)
    seen = set()
    latest = set()
    for r in data["releases"]:
        keys(r, "model channel display_version exact_build released_at current source", "release")
        identity(r)
        require(r["display_version"] is not None and r["exact_build"] is None, "notes cannot manufacture exact build")
        require((r["released_at"] is None or date(r["released_at"]) <= as_of)
                and type(r["current"]) is bool, "release date/current")
        source = ref(r["source"], {"release_notes"}, r["model"], r["channel"])
        require([r["display_version"], r["released_at"]] in source["facts"], "release source fact mismatch")
        require(r["current"] == ([r["display_version"], r["released_at"]] == source["facts"][0]), "current notes mismatch")
        key = (r["model"], r["channel"], r["display_version"])
        require(key not in seen, "duplicate release")
        seen.add(key)
        if r["current"]:
            key = key[:2]
            require(key not in latest, "ambiguous latest notes")
            latest.add(key)
    seen = set()
    for a in data["archives"]:
        keys(a, "model channel display_version exact_build filename source", "archive")
        identity(a)
        require(a["exact_build"] is not None, "archive build required")
        source = ref(a["source"], {"archive"}, a["model"])
        require(a["filename"] in source["facts"], "archive source fact mismatch")
        parsed = parse_filename(a["filename"], a["model"])
        require(parsed == {k: a[k] for k in parsed}, "archive filename identity mismatch")
        key = (a["model"], a["channel"], a["display_version"], a["exact_build"])
        require(key not in seen, "duplicate archive identity")
        seen.add(key)
    for sid, source in sources.items():
        if source["kind"] == "release_notes":
            require(sorted([r["display_version"], r["released_at"]] for r in data["releases"] if r["source"] == sid)
                    == sorted(source["facts"]), "release source coverage")
        if source["kind"] == "archive":
            require(sorted(a["filename"] for a in data["archives"] if a["source"] == sid)
                    == sorted(source["facts"]), "archive source coverage")
    operations = unique(data["operations"], "operation")
    require(set(operations) == set(OPS), "operation coverage")
    for op in operations.values():
        keys(op, "operation source requirements acceptance commands implementation_gate", "operation")
        ref(op["source"], {"source_contract"})
        for k in ("requirements", "acceptance", "commands"):
            require(isinstance(op[k], list) and op[k] and all(isinstance(x, str) and x for x in op[k]), "operation packet")
        require(op["implementation_gate"] in {"implemented_needs_canary", "exact_native_contract_only", "capability_handoff"}, "implementation gate")
        if op['operation'] == 'native_policy':
            require(op['implementation_gate'] != 'implemented_needs_canary', 'native contract gate required')
        if op['operation'] == 'panel_remote':
            require(op['implementation_gate'] == 'capability_handoff', 'remote implementation unavailable')
    for kind in ("historical", "hardware"):
        for h in data[kind]:
            keys(h, "model channel display_version exact_build routerkit_revision xray_version observed_at source operations limitations" +
                 (" xray_archive_sha256" if kind == 'hardware' else ""), "hardware evidence")
            require(h["model"] in models and (h["channel"] in CHANNELS or (kind == "historical" and h["channel"] is None)), "hardware model/channel")
            identifier(h["display_version"], DISPLAY, "hardware display", nullable=kind == "historical")
            identifier(h["exact_build"], BUILD, "hardware build")
            require(h["exact_build"] is not None and date(h["observed_at"]) <= as_of, "hardware identity/date")
            identifier(h["routerkit_revision"], COMMIT, "hardware source revision", nullable=kind == "historical")
            require(isinstance(h["operations"], list) and h["operations"] and set(h["operations"]) <= set(OPS), "hardware operations")
            require(isinstance(h["limitations"], list) and h["limitations"], "hardware limitations")
            ref(h["source"], {"historical_record" if kind == "historical" else "hardware_record"}, h["model"])
            if kind == "hardware":
                require(models[h["model"]]["classification"] == "source_reviewed_candidate", "excluded hardware promotion")
                require(firmware_in_scope(h['channel'], h['display_version']), 'hardware firmware outside reviewed scope')
                require(h["routerkit_revision"] == data["routerkit_revision"] and
                        h["xray_version"] == data["xray"]["version"], "stale hardware cannot validate current runtime")
                require(h['xray_archive_sha256'] == data['xray']['archive_sha256'], 'hardware Xray pin mismatch')
                require(all(operations[name]['implementation_gate'] != 'capability_handoff' for name in h['operations']),
                        'hardware implementation unavailable')
                for name in h['operations']:
                    if operations[name]['implementation_gate'] == 'exact_native_contract_only':
                        require(name == 'native_policy' and tuple(h[k] for k in ('model', 'display_version', 'exact_build'))
                                == NATIVE_IDENTITY, 'hardware exact contract unavailable')
                record = ref(h["source"], {"hardware_record"}, h["model"], h["channel"])
                require(record["facts"] == {k: v for k, v in h.items() if k != "source"}, "hardware source fact mismatch")
    for s in data["synthetic"]:
        keys(s, "source routerkit_revision operations firmware_scope result", "synthetic")
        ref(s["source"], {"synthetic_run"})
        require(s["routerkit_revision"] == data["routerkit_revision"] and s["firmware_scope"] is None
                and s["result"] == "synthetic_tested" and set(s["operations"]) <= set(OPS), "synthetic firmware promotion")
    require(isinstance(data["limitations"], list) and data["limitations"], "ledger limits")
    return data


def repository_blob(repository, revision, location, maximum=4 * 1024 * 1024):
    """Read immutable Git data, never import or execute the recorded source."""
    identifier(revision, COMMIT, 'evidence revision')
    spec = revision + ':' + location
    command = ['git', '--no-replace-objects', '-C', str(repository), 'cat-file']
    try:
        result = subprocess.run(command + ['--batch-check'], input=(spec + '\n').encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        fields = result.stdout.split()
        require(result.returncode == 0 and len(fields) == 3 and fields[1] == b'blob'
                and fields[2].isdigit() and int(fields[2]) <= maximum, 'repository evidence unavailable or too large')
        result = subprocess.run(command + ['blob', spec], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=10)
        require(result.returncode == 0 and len(result.stdout) == int(fields[2]), 'repository evidence unavailable')
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        raise EvidenceError('repository evidence unavailable') from None


def verify_repository(data, repository=ROOT):
    """Resolve each pinned evidence revision, independently of the current checkout."""
    for source in data['sources']:
        if source['kind'] in REPOSITORY_KINDS:
            blob = repository_blob(repository, source['revision'], source['location'])
            require(hashlib.sha256(blob).hexdigest() == source['sha256'], 'repository evidence hash mismatch')
    try:
        pin = json.loads(repository_blob(repository, data['routerkit_revision'], 'manifests/xray-artifacts.json', 16384))
        require(pin['upstream']['release_tag'] == 'v' + data['xray']['version']
                and pin['artifacts']['linux-arm64']['sha256'] == data['xray']['archive_sha256'], 'reviewed Xray pin mismatch')
    except (ValueError, KeyError, TypeError):
        raise EvidenceError('reviewed Xray pin mismatch') from None


def firmware_in_scope(channel, display_version):
    numeric, _, suffix = display_version.partition(' ')
    version = tuple(int(p) for p in numeric.split('.'))
    version += (0,) * (4 - len(version))
    return channel != 'lts-4.3' and (version > (5, 1, 5, 0) or version == (5, 1, 5, 0) and not suffix)


def parse_filename(filename, model):
    identifier(model, MODEL, "model")
    require(isinstance(filename, str), "filename")
    m = re.fullmatch(re.escape(model) + r"_(stable|preview|draft|lts-4\.3)_(?:([0-9]+(?:\.[0-9]+){1,3})_)?([0-9]+\.[0-9]{2}\.[ABC]\.[0-9]+\.[0-9]+-[0-9]+)\.bin", filename)
    require(m is not None, "unknown archive filename")
    return {"model": model, "channel": {"stable": "main", "draft": "dev"}.get(m[1], m[1]),
            "display_version": m[2], "exact_build": m[3]}


class PublicHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.heading = None
        self.parts = []
        self.headings = []
        self.dates = []
        self.in_date = False
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag == "h3":
            self.heading = tag; self.parts = []
        if tag == "span" and attrs.get("class") == "date":
            self.in_date = True
    def handle_data(self, text):
        if self.heading:
            self.parts.append(text)
        if self.in_date:
            self.dates.append(text.strip())
    def handle_endtag(self, tag):
        if tag == self.heading:
            self.headings.append((" ".join("".join(self.parts).split()), len(self.dates)))
            self.heading = None
        if tag == "span":
            self.in_date = False


def parse_archive(text, model, branch):
    require(re.fullmatch(r"[0-9]+\.[0-9]{2}", branch) is not None, "branch")
    p = PublicHTML(); p.feed(text)
    result = []
    for link in p.links:
        if ".bin" not in link:
            continue
        require(link.endswith(".bin"), "archive link query/suffix")
        prefix = "/" + model + "/" + branch + "/"
        require(link.startswith(prefix) and link.count("/") == 3, "archive model/path mismatch")
        r = parse_filename(link[len(prefix):], model)
        require(r["exact_build"].startswith(branch + "."), "archive branch mismatch")
        r["filename"] = link[len(prefix):]
        result.append(r)
    require(result and len({x["filename"] for x in result}) == len(result), "empty/duplicate archive")
    return result


def parse_notes(text, model, channel):
    identifier(model, MODEL, 'model')
    require(channel in {"main", "preview", "dev"}, "notes channel")
    p = PublicHTML(); p.feed(text)
    expected = {"main": "Main", "preview": "Preview", "dev": "Development"}[channel] + " Channel"
    titles = [h for h, _ in p.headings if "release notes for" in h]
    require(len(titles) == 1 and ("(" + model + ")") in titles[0] and expected in titles[0], "notes model/channel mismatch")
    versions = []
    events = [(h, i) for h, i in p.headings if h.startswith('NDMS') and h not in titles]
    require(all(h.startswith('NDMS ') and DISPLAY.fullmatch(h[5:]) is not None for h, _ in events), 'unknown release heading')
    for position, (h, i) in enumerate(events):
        end = events[position + 1][1] if position + 1 < len(events) else len(p.dates)
        require(end - i in {0, 1}, "ambiguous release dates")
        released = None
        if end - i == 1:
            try:
                released = dt.datetime.strptime(p.dates[i], "%d/%m/%Y").date().isoformat()
            except ValueError:
                raise EvidenceError("release date invalid") from None
        versions.append({"model": model, "channel": channel, "display_version": h[5:],
                         "exact_build": None, "released_at": released})
    require(versions and len({v["display_version"] for v in versions}) == len(versions), "notes versions empty/duplicate")
    return versions


def query(data, model, channel, display_version, exact_build, revision, operation):
    identifier(model, MODEL, "model")
    identifier(display_version, DISPLAY, "display version")
    identifier(exact_build, BUILD, "exact build")
    identifier(revision, COMMIT, "revision")
    require(channel in CHANNELS and operation in OPS, "channel/operation")
    result = {"model": model, "channel": channel, "display_version": display_version,
              "exact_build": exact_build, "routerkit_revision": revision, "operation": operation,
              "status": "unknown_needs_review", "hardware": "needs_canary", "write_authorized": False}
    m = next((x for x in data["models"] if x["model"] == model), None)
    if m is None:
        return result
    if m["classification"] == "excluded_by_prerequisites":
        result.update(status=m["classification"], reason=m["reason"])
        return result
    if revision != data["routerkit_revision"]:
        result["reason"] = "RouterKit revision is outside this dated review"
        return result
    if not firmware_in_scope(channel, display_version):
        result.update(status='unsupported_firmware_scope', reason='Dated review starts at NetcrazeOS 5.1.5')
        return result
    matches = [x for x in data["archives"] if all(x[k] == result[k] for k in
               ("model", "channel", "display_version", "exact_build"))]
    if matches:
        result.update(status="source_reviewed_candidate", source=matches[0]["source"])
    if channel == "lts-4.3":
        result["status"] = "unsupported_firmware_scope"
    result["historical_context"] = [h["source"] for h in data["historical"] if h["model"] == model
                                    and h["exact_build"] == exact_build and operation in h["operations"]]
    for kind in ("historical", "hardware"):
        for h in data[kind]:
            if all(h[k] == result[k] for k in ("model", "channel", "display_version", "exact_build", "routerkit_revision")) and operation in h["operations"]:
                result.update(hardware="historical_hardware_evidence" if kind == "historical" else "currently_hardware_validated", source=h["source"])
    op = next(x for x in data["operations"] if x["operation"] == operation)
    result["implementation_gate"] = op["implementation_gate"]
    if operation == "native_policy":
        result["native_contract"] = NATIVE_CONTRACT if (model, display_version, exact_build) == NATIVE_IDENTITY else "unsupported_exact_contract_needs_review"
    if op['implementation_gate'] == 'capability_handoff':
        result["status"] = "unsupported_capability_handoff"
    elif op['implementation_gate'] == 'exact_native_contract_only' and operation != 'native_policy':
        result['status'] = 'unsupported_exact_contract_needs_review'
    return result


def packet(data, identity):
    checks = [query(data, operation=op, **identity) for op in OPS]
    return {"schema": "routerkit.firmware-canary-packet.v1", "identity": identity,
            "evidence": {"as_of": data['as_of'], "routerkit_revision": data['routerkit_revision'], "xray": data['xray']},
            "matches_reviewed_revision": identity['revision'] == data['routerkit_revision'],
            "authorization": "No router, firmware, USB, cloud or client write is authorized by this packet",
            "read_only_first": ["Confirm vendor model/channel/display version/exact build from the target, not its filename alone",
                                "Record root/arm64, intended external USB EXT4 /opt and trusted opkg through existing preflight",
                                "Read component status and targeted running/startup state through the supported transport; keep raw data private"],
            "matrix": checks, "steps": data["operations"],
            "stop": ["No isolated canary/recovery/selected client scope", "Unknown identity or native contract before mutation",
                     "Storage/management/network drift, artifact mismatch or verification failure", "Exit 3: preserve checkpoint and management; recovery is unproven"],
            "record": "Keep exact identity, revision, artifact pins, per-operation acceptance and limits; never infer hardware PASS from this packet"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, default=DEFAULT)
    sub = p.add_subparsers(dest="mode", required=True)
    sub.add_parser("validate")
    for mode in ("query", "packet"):
        q = sub.add_parser(mode)
        q.add_argument("--model", required=True)
        q.add_argument("--channel", choices=sorted(CHANNELS), required=True)
        q.add_argument("--display-version", required=True)
        q.add_argument("--exact-build", required=True)
        q.add_argument("--routerkit-revision", required=True)
        if mode == "query":
            q.add_argument("--operation", choices=OPS, required=True)
    for mode in ("import-notes", "import-archive"):
        q = sub.add_parser(mode, help="Parse an already captured public vendor HTML file; no network")
        q.add_argument("--html-file", type=Path, required=True)
        q.add_argument("--model", required=True)
        if mode == "import-notes": q.add_argument("--channel", choices=("main", "preview", "dev"), required=True)
        else: q.add_argument("--branch", required=True)
    a = p.parse_args(argv)
    try:
        if a.mode.startswith("import-"):
            with a.html_file.open('rb') as stream:
                b = stream.read(3 * 1024 * 1024 + 1)
            require(len(b) <= 3 * 1024 * 1024, "HTML too large")
            rows = parse_notes(b.decode(), a.model, a.channel) if a.mode == "import-notes" else parse_archive(b.decode(), a.model, a.branch)
            result = {"sha256": hashlib.sha256(b).hexdigest(), "records": rows}
        else:
            data = load(a.manifest)
            verify_repository(data)
            if a.mode == "validate": result = {"schema": SCHEMA, "result": "valid", "models": len(data["models"]), "hardware_validated": len(data["hardware"])}
            else:
                identity = {k: getattr(a, k) for k in ("model", "channel", "display_version", "exact_build")}
                identity["revision"] = a.routerkit_revision
                result = query(data, **identity, operation=a.operation) if a.mode == "query" else packet(data, identity)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if a.mode == "query":
            if (result["hardware"] != "currently_hardware_validated"
                    or result["status"] in {"unsupported_firmware_scope", "unsupported_capability_handoff", "unsupported_exact_contract_needs_review"}
                    or result.get("native_contract") == "unsupported_exact_contract_needs_review"):
                return 4
        return 0
    except EvidenceError as error:
        # EvidenceError messages are fixed code-owned markers, never input values.
        print('firmware evidence: ' + str(error), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, TypeError, KeyError, ValueError, RecursionError):
        print("firmware evidence: invalid input or unsupported ledger", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
