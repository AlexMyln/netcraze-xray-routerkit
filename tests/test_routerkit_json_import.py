"""JSON import/generation/migration contracts, all offline and synthetic."""
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.json_sources import outbound, subscription

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import routerkit_profile_source as source
import routerkit_subscription as worker
from routerkit_migration import export_installed
from routerkit_xray import build_vless_outbound


def parse(value):
    return source.parse_compatible_nodes(json.dumps(value))


def generator():
    spec = importlib.util.spec_from_file_location("json_import_generator", SCRIPTS / "generate-xray-profiles.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class JsonImportTests(unittest.TestCase):
    def test_both_forms_transport_security_and_fields_are_lossless(self):
        for shape in ("vnext", "flat"):
            for network in ("tcp", "raw", "xhttp"):
                for security in ("tls", "reality", "none"):
                    with self.subTest(shape=shape, network=network, security=security):
                        value = outbound(shape=shape, network=network, security=security, flow="")
                        user = value["settings"] if shape == "flat" else value["settings"]["vnext"][0]["users"][0]
                        user.update(email="synthetic@example.invalid", level=3, testseed=[1, 2, 3, 4])
                        value["mux"] = {"enabled": False, "concurrency": 4}
                        stream = value["streamSettings"]
                        stream["sockopt"] = {"tcpFastOpen": True, "tcpKeepAliveIdle": 60}
                        if network == "xhttp":
                            stream["xhttpSettings"] = {"path": "/synthetic", "mode": "auto",
                                "host": "cdn.example", "extra": {"noGRPCHeader": True,
                                "scMaxEachPostBytes": "1000-2000", "xmux": {"maxConcurrency": "4-8"}}}
                        else:
                            stream["rawSettings" if network == "raw" else "tcpSettings"] = {
                                "header": {"type": "none"}}
                        imported = parse({"outbounds": [value]})[0]
                        expected = copy.deepcopy(value)
                        expected["tag"] = "vless-primary"
                        self.assertEqual(build_vless_outbound({"name": "primary"}, imported), expected)
                        # Accessors cannot mutate validated data behind the caller's back.
                        imported.outbound["settings"].clear()
                        self.assertEqual(imported.outbound, value)

    def test_new_reality_password_spelling_preserved(self):
        value = outbound(shape="flat")
        reality = value["streamSettings"]["realitySettings"]
        reality["password"] = reality.pop("publicKey")
        self.assertEqual(parse(value)[0].outbound, value)
        reality["publicKey"] = reality["password"]
        with self.assertRaisesRegex(source.ProfileSourceError, "ambiguous"):
            parse(value)

    def test_flat_and_vnext_have_exact_canonical_equivalence(self):
        value = outbound()
        flat = copy.deepcopy(value)
        flat["settings"] = source.flat_settings(value)
        self.assertEqual(parse(value)[0].canonical_identity, parse(flat)[0].canonical_identity)
        self.assertEqual(source.comparable_outbound(value), source.comparable_outbound(flat))
        with self.assertRaises(source.SelectionError):
            parse([value, dict(flat, tag="different")])

    def test_config_arrays_use_explicit_remarks_identity(self):
        values = [{"remarks": "Entry A", "outbounds": [outbound(tag="proxy")]},
                  {"remarks": "Entry B", "outbounds": [outbound(tag="proxy", shape="flat")]}]
        first = parse(values)
        second = parse(list(reversed(values)))
        self.assertEqual({n.name: n.canonical_identity for n in first},
                         {n.name: n.canonical_identity for n in second})
        for invalid in (dict(values[0], remarks=""),
                        dict(values[0], outbounds=[outbound(), outbound(tag="other")])):
            with self.assertRaises(source.SelectionError):
                parse(invalid)
        with self.assertRaises(source.SelectionError):
            parse([values[0], dict(values[1], remarks="Entry A")])

    def test_all_entries_fail_closed_instead_of_filtering_bad_nodes(self):
        for invalid in (outbound(network="grpc"), {"protocol": "trojan", "tag": "other"},
                        {"url": "synthetic input"}):
            with self.subTest(protocol=invalid.get("protocol")), self.assertRaises(source.ProfileSourceError):
                parse([outbound(), invalid])

    def test_ambiguous_or_missing_server_user_schema_rejected(self):
        base = outbound()
        mutations = []
        for settings in ({}, {"vnext": []}, {"vnext": [base["settings"]["vnext"][0]] * 2},
                         dict(base["settings"], address="node.example"),
                         {"vnext": [dict(base["settings"]["vnext"][0], users=[])]}):
            mutations.append(dict(base, settings=settings))
        mutations += [dict(base, tag=""), dict(base, tag=None), dict(base, tag=["hidden"]),
                      dict(base, streamSettings={"network": ["tcp"]}),
                      dict(base, settings=dict(source.flat_settings(base), flow=["hidden"]))]
        for value in mutations:
            with self.subTest(keys=list(value)), self.assertRaises(source.ProfileSourceError):
                parse(value)

    def test_inbounds_dns_routing_and_other_sections_rejected_explicitly(self):
        for key, value, reason in (
            ("inbounds", [{"listen": "0.0.0.0", "protocol": "socks"}], "inbounds/routing"),
            ("routing", {"rules": [{"outboundTag": "other"}]}, "inbounds/routing"),
            ("dns", {"servers": ["https://dns.example/query"]}, "DNS dependencies"),
            ("api", {"tag": "api"}, "Unsupported full-config"),
            ("log", {"error": "hidden-file"}, "logging"),
        ):
            with self.subTest(section=key), self.assertRaisesRegex(source.ProfileSourceError, reason):
                parse({"outbounds": [outbound()], key: value})

    def test_only_exact_local_builtins_can_be_regenerated(self):
        base = {"outbounds": [outbound(), {"tag": "direct", "protocol": "freedom"},
                              {"tag": "block", "protocol": "blackhole"}]}
        self.assertEqual(len(parse(base)), 1)
        for item in ({"tag": "direct", "protocol": "freedom", "settings": {"domainStrategy": "UseIP"}},
                     {"tag": "other", "protocol": "freedom"},
                     {"tag": "dns", "protocol": "dns"}):
            with self.assertRaises(source.ProfileSourceError):
                parse({"outbounds": [base["outbounds"][0], item]})

    def test_outbound_chain_and_nested_xhttp_file_dependencies_are_rejected(self):
        for field in sorted(source.DEPENDENCIES):
            value = outbound(network="xhttp", flow="")
            value["streamSettings"]["xhttpSettings"] = {
                "extra": {"downloadSettings": {"network": "xhttp", "security": "tls",
                                              "tlsSettings": {field: "hidden dependency"}}}}
            with self.subTest(field=field), self.assertRaisesRegex(source.ProfileSourceError, "dependency"):
                parse(value)
        for key, val in (("proxySettings", {"tag": "other"}), ("sendThrough", "192.0.2.1")):
            with self.assertRaises(source.ProfileSourceError):
                parse(dict(outbound(), **{key: val}))

    def test_transport_conflicts_are_not_silently_resolved(self):
        for extras in ({"rawSettings": {}, "tcpSettings": {}},
                       {"xhttpSettings": {}}, {"tlsSettings": {}},
                       {"network": "xhttp", "rawSettings": {}}):
            value = outbound(flow="")
            value["streamSettings"].update(extras)
            with self.subTest(extras=extras), self.assertRaises(source.ProfileSourceError):
                parse(value)

    def test_exception_text_does_not_include_labels_credentials_or_keys(self):
        marker = "DO_NOT_LEAK_SOURCE_LABEL"
        value = dict(outbound(tag=marker), **{marker: "hidden"})
        with self.assertRaises(source.ProfileSourceError) as caught:
            parse(value)
        self.assertNotIn(marker, str(caught.exception))


class JsonMigrationTests(unittest.TestCase):
    def installed(self, count=3):
        # A deliberately nontrivial slot/port order must survive migration.
        profiles = [{"name": name, "port": port} for name, port in
                    zip(("custom", "fallback-1", "fallback-2"), (1084, 1082, 1083))][:count]
        gen = generator()
        inbounds = gen.build_inbounds(profiles)
        nodes = [parse(outbound(tag="vless-" + p["name"], shape="vnext"))[0] for p in profiles]
        outputs = gen.build_outbounds(profiles, {p["name"]: n for p, n in zip(profiles, nodes)})
        return profiles, inbounds, outputs

    def test_single_transition_exports_existing_vnext_slots_and_ports_without_mode_switch(self):
        gen = generator()
        for count in (1, 2, 3):
            profiles, inbounds, outputs = self.installed(count)
            saved = copy.deepcopy((inbounds, outputs))
            outputs["outbounds"].reverse()
            migrated = export_installed(inbounds, outputs)
            self.assertEqual([(p["name"], p["port"]) for p in migrated["profiles"]],
                             [(p["name"], p["port"]) for p in profiles])
            selected = {p["name"]: source.validate_outbound(p["outbound"]) for p in migrated["profiles"]}
            self.assertEqual(gen.build_inbounds(migrated["profiles"]), saved[0])
            self.assertEqual(gen.build_outbounds(migrated["profiles"], selected), saved[1])

    def test_flat_subscription_binds_existing_vnext_without_guessing(self):
        profiles, inbound, outputs = self.installed()
        nodes = parse(outputs)
        flat = []
        for i, node in enumerate(nodes):
            value = node.outbound
            value["tag"] = "Source %d" % i
            value["settings"] = source.flat_settings(value)
            flat.extend(parse(value))
        snapshot = {"03_inbounds.json": worker.encode(inbound), worker.OUTBOUND: worker.encode(outputs)}
        bindings = worker.make_bindings(snapshot, list(reversed(flat)))
        updated, ports = worker.updated_outbounds(snapshot, {"bindings": bindings}, list(reversed(flat)))
        self.assertEqual(ports, [p["port"] for p in profiles])
        self.assertTrue(all("vnext" not in item["settings"] for item in updated["outbounds"][:3]))
        self.assertEqual([o["tag"] for o in updated["outbounds"]], [o["tag"] for o in outputs["outbounds"]])

    def test_migration_rejects_nonloopback_missing_duplicate_or_extra_outbound(self):
        _, inbound, outputs = self.installed(1)
        for bad in ({"outbounds": []},
                    {"outbounds": outputs["outbounds"] + [outputs["outbounds"][0]]},
                    {"outbounds": outputs["outbounds"] + [outbound(tag="unrelated")]}):
            with self.assertRaises(source.ProfileSourceError):
                export_installed(inbound, bad)
        inbound["inbounds"][0]["listen"] = "0.0.0.0"
        from routerkit_runtime_config import RuntimeConfigError
        with self.assertRaises(RuntimeConfigError):
            export_installed(inbound, outputs)

    def test_export_cli_is_private_and_does_not_mutate_installed_files(self):
        _, inbound, outputs = self.installed(2)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, value in (("03_inbounds.json", inbound), (worker.OUTBOUND, outputs)):
                worker.publish(root / name, worker.encode(value))
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            target = root / "profiles.json"
            result = subprocess.run([sys.executable, str(SCRIPTS / "routerkit.py"), "migrate-profiles",
                "--config-dir", str(root), "--output", str(target)],
                capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual({name: (root / name).read_bytes() for name in before}, before)
            self.assertNotIn("custom", result.stdout + result.stderr)
            generated = root / "generated"
            result = subprocess.run([sys.executable, str(SCRIPTS / "generate-xray-profiles.py"),
                "--profiles", str(target), "--out", str(generated)], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads((generated / worker.OUTBOUND).read_text()), outputs)

    def test_old_uri_https_response_is_rejected_before_configure_or_refresh_apply(self):
        from tests.test_routerkit_subscription import SubscriptionTests
        fixture = SubscriptionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        before = worker.active_snapshot(fixture.root)
        before_source = worker.read(worker.source_path(fixture.root))
        uri_text = "vl" + "ess://synthetic-legacy-source"
        with mock.patch.object(worker, "resolve_https_source", return_value=type("Resolved", (), {"payload": uri_text})()), \
                mock.patch.object(worker, "apply_update") as apply:
            with self.assertRaises(source.ProfileSourceError):
                worker.configure(fixture.root, fixture.source["url"])
            with self.assertRaises(source.ProfileSourceError):
                worker.refresh(fixture.root)
        apply.assert_not_called()
        self.assertEqual(worker.active_snapshot(fixture.root), before)
        self.assertEqual(worker.read(worker.source_path(fixture.root)), before_source)
        self.assertFalse((worker.state_dir(fixture.root) / "pending.json").exists())

    def test_copied_bundle_parses_both_forms_and_reorders_in_a_fresh_isolated_process(self):
        _, inbound, outputs = self.installed(2)
        nodes = [outbound(tag="First"), outbound(tag="Second", shape="flat", network="xhttp", flow="")]
        active = {"outbounds": [build_vless_outbound(p, parse(n)[0]) for p, n in
            zip(worker.profiles_from_snapshot({"03_inbounds.json": worker.encode(inbound)}), nodes)]
            + outputs["outbounds"][-2:]}
        data = {"inbound": inbound, "active": active, "nodes": nodes}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "bundle"
            bundle.mkdir()
            for name in worker.BUNDLE:
                (bundle / name).write_bytes((SCRIPTS / name).read_bytes())
            worker.publish(root / "fixture.json", worker.encode(data))
            program = '''import json, sys
sys.path.insert(0, sys.argv[1])
import routerkit_subscription as w
from routerkit_profile_source import parse_compatible_nodes
v=json.load(open(sys.argv[2]))
n=parse_compatible_nodes(json.dumps(v['nodes']))
s={'03_inbounds.json':w.encode(v['inbound']),w.OUTBOUND:w.encode(v['active'])}
b=w.make_bindings(s,n)
r,p=w.updated_outbounds(s,{'bindings':b},list(reversed(n)))
assert r == v['active'] and p == [1084,1082]
try: parse_compatible_nodes('vless'+'://synthetic')
except Exception: pass
else: raise AssertionError('URI accepted')
print('COPIED_JSON_PASS')
'''
            result = subprocess.run([sys.executable, "-I", "-c", program, str(bundle), str(root / "fixture.json")],
                                    cwd=root, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, "Copied JSON worker failed")
            self.assertEqual(result.stdout.strip(), "COPIED_JSON_PASS")

class JsonBoundaryRegressions(unittest.TestCase):
    def test_nested_xhttp_download_settings_preserved_and_transport_checked(self):
        for location in ("direct", "extra"):
            value = outbound(shape="flat", network="xhttp", security="tls", flow="")
            xhttp = {"path": "/upload", "mode": "auto"}
            layer = xhttp if location == "direct" else xhttp.setdefault("extra", {})
            layer["downloadSettings"] = {"address": "download.example", "port": 443,
                "network": "xhttp", "security": "tls", "tlsSettings": {"serverName": "download.example"},
                "xhttpSettings": {"path": "/download", "mode": "stream-one"}}
            value["streamSettings"]["xhttpSettings"] = xhttp
            self.assertEqual(parse(value)[0].outbound, value)
            layer["downloadSettings"]["network"] = "grpc"
            with self.assertRaises(source.ProfileSourceError):
                parse(value)

    def test_http_header_names_are_data_not_proxy_fields(self):
        value = outbound(network="xhttp", security="tls", flow="")
        value["streamSettings"]["xhttpSettings"] = {"headers": {"interface": "synthetic", "mark": "data"}}
        self.assertEqual(parse(value)[0].outbound, value)
        value["streamSettings"]["sockopt"] = {"mark": 1}
        with self.assertRaises(source.ProfileSourceError):
            parse(value)

    def test_uuid_dns_case_and_raw_alias_cannot_hide_duplicate_nodes(self):
        value = outbound(network="raw")
        alias = copy.deepcopy(value)
        alias["tag"] = "Different"
        alias["settings"] = source.flat_settings(alias)
        alias["settings"]["id"] = alias["settings"]["id"].upper()
        alias["settings"]["address"] = alias["settings"]["address"].upper()
        alias["streamSettings"]["network"] = "tcp"
        with self.assertRaises(source.SelectionError):
            parse([value, alias])

    def test_numeric_overflow_and_escaped_surrogates_fail_safely(self):
        for payload in ('{"outbounds":1e999}', '{"tag":"\\ud800"}'):
            with self.assertRaises(source.ProfileSourceError):
                source.parse_compatible_nodes(payload)

    def test_shared_env_source_resolved_once_for_multiple_exact_selections(self):
        gen = generator()
        payload = subscription(outbound(tag="A"), outbound(tag="B", shape="flat"))
        profiles = {"schema": source.PROFILES_SCHEMA, "profiles": [
            {"name": name, "port": port, "subscription_url_env": "ROUTERKIT_SHARED_JSON",
             "select": {"tag": tag}} for name, port, tag in
            (("primary", 1082, "A"), ("fallback-1", 1083, "B"))]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source.write_private_json(root / "profiles.json", profiles)
            with mock.patch.dict(os.environ, {"ROUTERKIT_SHARED_JSON": "https://source.example/sub"}), \
                    mock.patch.object(gen, "fetch_url", return_value=payload) as fetch, \
                    mock.patch.object(sys, "argv", ["generator", "--profiles", str(root / "profiles.json"),
                                                   "--out", str(root / "generated")]):
                self.assertEqual(gen.main(), 0)
                self.assertNotIn("ROUTERKIT_SHARED_JSON", os.environ)
            fetch.assert_called_once()
            outputs = json.loads((root / "generated" / worker.OUTBOUND).read_text())
            self.assertEqual([o["tag"] for o in outputs["outbounds"][:2]], ["vless-primary", "vless-fallback-1"])

    def test_duplicate_slot_selection_rejected_before_fragment_publication(self):
        gen = generator()
        value = outbound()
        profiles = {"schema": source.PROFILES_SCHEMA, "profiles": [
            {"name": name, "port": port, "outbound": value} for name, port in
            (("primary", 1082), ("fallback-1", 1083))]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source.write_private_json(root / "profiles.json", profiles)
            with mock.patch.object(sys, "argv", ["generator", "--profiles", str(root / "profiles.json"),
                                               "--out", str(root / "generated")]), self.assertRaises(SystemExit):
                gen.main()
            self.assertEqual(list((root / "generated").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
