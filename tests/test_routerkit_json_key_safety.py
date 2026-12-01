"""Synthetic regressions for Xray's case-insensitive structural field decoding."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.json_sources import outbound

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import routerkit_profile_source as source
import routerkit_subscription as subscription
from routerkit_xray import build_vless_outbound


def unsafe_cases():
    cases = []
    for field in sorted(source.DEPENDENCIES):
        for spelling in sorted({field, field.upper(), field.swapcase(), field.capitalize()}):
            value = outbound(security="tls", flow="")
            value["streamSettings"]["sockopt"] = {spelling: "synthetic"}
            cases.append(value)
            value = outbound(network="xhttp", security="tls", flow="")
            value["streamSettings"]["xhttpSettings"] = {"extra": {"downloadSettings": {
                "network": "xhttp", "security": "tls", "tlsSettings": {
                    "certificates": [{spelling: "synthetic", "usage": "verify"}]}}}}
            cases.append(value)
    # Go's simple Unicode folding also recognizes the Kelvin sign as K.
    value = outbound(security="tls", flow="")
    value["streamSettings"]["tlsSettings"]["certificates"] = [{"\u212aeyFile": "synthetic"}]
    cases.append(value)
    for key in ("Extra", "EXTRA", "DownloadSettings", "DOWNLOADSETTINGS", "Headers", "HEADERS"):
        value = outbound(network="xhttp", security="tls", flow="")
        xhttp = value["streamSettings"]["xhttpSettings"] = {}
        if key.lower() == "extra":
            xhttp[key] = {"downloadSettings": {"network": "grpc"}}
        elif key.lower() == "downloadsettings":
            xhttp["extra"] = {key: {"network": "grpc"}}
        else:
            xhttp[key] = {"X-Example": "synthetic"}
        cases.append(value)
    # Both orders must fail, even in objects otherwise preserved opaquely.
    for canonical, alias, first, second, security in (
        ("publicKey", "PUBLICKEY", "A" * 43, "B" * 43, "reality"),
        ("serverName", "ServerName", "first.example", "second.example", "tls"),
        ("fingerprint", "FINGERPRINT", "chrome", "firefox", "tls"),
    ):
        for reverse in (False, True):
            value = outbound(security=security, flow="")
            settings = value["streamSettings"][security + "Settings"]
            settings.pop(canonical, None)
            pairs = [(canonical, first), (alias, second)]
            settings.update(reversed(pairs) if reverse else pairs)
            cases.append(value)
    for spelling in ("Password", "PASSWORD", "PublicKey", "PUBLICKEY"):
        value = outbound()
        settings = value["streamSettings"]["realitySettings"]
        settings["password"] = settings.pop("publicKey")
        settings[spelling] = "B" * 43
        cases.append(value)
    for spelling in ("Password", "PASSWORD"):
        value = outbound()
        value["streamSettings"]["realitySettings"][spelling] = "B" * 43
        cases.append(value)
    return cases


def header_control(shape):
    value = outbound(shape=shape, network="xhttp", security="tls", flow="")
    headers = {spelling: "synthetic" for key in source.DEPENDENCIES
               for spelling in (key, key.upper())}
    headers.update({"serverName": "first.example", "ServerName": "second.example"})
    headers.update({key: "data" for key in ("Extra", "EXTRA", "DownloadSettings", "Headers")})
    value["streamSettings"]["xhttpSettings"] = {"extra": {"headers": headers,
        "downloadSettings": {"network": "xhttp", "security": "tls",
            "tlsSettings": {"serverName": "download.example"},
            "xhttpSettings": {"headers": {"MARK": "data"}, "mode": "stream-one"}}}}
    return value


def reality_settings(value, location):
    stream = value["streamSettings"]
    if location != "root":
        layer = stream["xhttpSettings"]
        if location == "extra-download":
            layer = layer["extra"]
        stream = layer["downloadSettings"]
    return stream["realitySettings"]


def reality_variants(location):
    old = outbound(tag="Original")
    if location != "root":
        old = outbound(tag="Original", network="xhttp", security="tls", flow="")
        layer = old["streamSettings"]["xhttpSettings"] = {}
        if location == "extra-download":
            layer = layer.setdefault("extra", {})
        layer["downloadSettings"] = outbound(network="xhttp", flow="")["streamSettings"]
    new = copy.deepcopy(old)
    new["tag"] = "Current"
    new["settings"] = source.flat_settings(new)
    settings = reality_settings(new, location)
    settings["password"] = settings.pop("publicKey")
    return old, new


class JsonKeySafetyTests(unittest.TestCase):
    def test_case_variants_and_structural_collisions_fail_at_both_shared_entry_points(self):
        for index, value in enumerate(unsafe_cases()):
            with self.subTest(case=index):
                with self.assertRaises(source.ProfileSourceError):
                    source.parse_compatible_nodes(json.dumps(value))
                with self.assertRaises(source.ProfileSourceError):
                    source.validate_outbound(value)

    def test_header_names_are_opaque_data_and_canonical_json_remains_lossless(self):
        for shape in ("vnext", "flat"):
            value = header_control(shape)
            node = source.parse_compatible_nodes(json.dumps(value))[0]
            expected = copy.deepcopy(value)
            expected["tag"] = "vless-primary"
            self.assertEqual(build_vless_outbound({"name": "primary"}, node), expected)
            compared = source.comparable_outbound(value)
            self.assertEqual(compared["streamSettings"]["xhttpSettings"], value["streamSettings"]["xhttpSettings"])

    def test_fresh_copied_worker_enforces_the_same_key_boundary(self):
        data = {"reject": unsafe_cases(), "accept": [header_control("vnext"), header_control("flat")]}
        data["reality_aliases"] = [reality_variants(location)
                                  for location in ("root", "direct-download", "extra-download")]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "bundle"
            bundle.mkdir()
            for name in subscription.BUNDLE:
                (bundle / name).write_bytes((SCRIPTS / name).read_bytes())
            subscription.publish(root / "cases.json", subscription.encode(data))
            program = """import json, sys
sys.path.insert(0, sys.argv[1])
import routerkit_subscription as worker
from routerkit_profile_source import ProfileSourceError, SelectionError, comparable_outbound, parse_compatible_nodes, validate_outbound
from routerkit_xray import build_vless_outbound
data=json.load(open(sys.argv[2]))
for value in data['reject']:
    for check in (lambda v: parse_compatible_nodes(json.dumps(v)), validate_outbound):
        try: check(value)
        except ProfileSourceError: pass
        else: raise AssertionError('unsafe structural keys accepted')
for value in data['accept']:
    assert parse_compatible_nodes(json.dumps(value))[0].outbound == value
for old,new in data['reality_aliases']:
    assert comparable_outbound(old) == comparable_outbound(new)
    try: parse_compatible_nodes(json.dumps([old,new]))
    except SelectionError: pass
    else: raise AssertionError('Reality alias disguised a duplicate')
    old_node=parse_compatible_nodes(json.dumps(old))[0]
    snapshot={'03_inbounds.json':worker.encode({'inbounds':[{'tag':'socks-primary','listen':'127.0.0.1','port':1082,'protocol':'socks'}]}),
              worker.OUTBOUND:worker.encode({'outbounds':[build_vless_outbound({'name':'primary'},old_node)]})}
    assert worker.make_bindings(snapshot,parse_compatible_nodes(json.dumps(new))) == [{'name':'primary','label':'Current'}]
print('COPIED_KEY_BOUNDARY_PASS')
"""
            result = subprocess.run([sys.executable, "-I", "-c", program, str(bundle), str(root / "cases.json")],
                                    cwd=root, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, "Copied worker key-boundary regression")
            self.assertEqual(result.stdout.strip(), "COPIED_KEY_BOUNDARY_PASS")


class RealityAliasComparisonTests(unittest.TestCase):
    def test_reality_aliases_compare_equally_but_generation_preserves_source_spelling(self):
        for location in ("root", "direct-download", "extra-download"):
            with self.subTest(location=location):
                old, new = reality_variants(location)
                old_node = source.parse_compatible_nodes(json.dumps(old))[0]
                new_node = source.parse_compatible_nodes(json.dumps(new))[0]
                self.assertEqual(old_node.canonical_identity, new_node.canonical_identity)
                self.assertEqual(source.comparable_outbound(old), source.comparable_outbound(new))
                emitted = build_vless_outbound({"name": "primary"}, new_node)
                expected = copy.deepcopy(new)
                expected["tag"] = "vless-primary"
                self.assertEqual(emitted, expected)
                self.assertIn("password", reality_settings(emitted, location))
                self.assertNotIn("publicKey", reality_settings(emitted, location))

    def test_reality_aliases_cannot_disguise_duplicate_nodes(self):
        for location in ("root", "direct-download", "extra-download"):
            old, new = reality_variants(location)
            for values in ([old, new], [new, old]):
                with self.subTest(location=location), self.assertRaises(source.SelectionError):
                    source.parse_compatible_nodes(json.dumps(values))

    def test_existing_public_key_vnext_enrolls_password_flat_without_credential_drift(self):
        for location in ("root", "direct-download", "extra-download"):
            with self.subTest(location=location):
                old, new = reality_variants(location)
                node = source.parse_compatible_nodes(json.dumps(old))[0]
                active = {"outbounds": [build_vless_outbound({"name": "primary"}, node),
                    {"tag": "direct", "protocol": "freedom"}, {"tag": "block", "protocol": "blackhole"}]}
                snapshot = {"03_inbounds.json": subscription.encode({"inbounds": [{"tag": "socks-primary",
                    "listen": "127.0.0.1", "port": 1082, "protocol": "socks"}]}),
                    subscription.OUTBOUND: subscription.encode(active)}
                nodes = source.parse_compatible_nodes(json.dumps(new))
                self.assertEqual(subscription.make_bindings(snapshot, nodes), [{"name": "primary", "label": "Current"}])
                reality_settings(new, location)["password"] = "B" * 43
                with self.assertRaises(subscription.SubscriptionError):
                    subscription.make_bindings(snapshot, source.parse_compatible_nodes(json.dumps(new)))


if __name__ == "__main__":
    unittest.main()
