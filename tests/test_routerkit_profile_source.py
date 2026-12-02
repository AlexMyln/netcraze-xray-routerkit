import base64
import contextlib
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import urllib.parse
import uuid
import warnings
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FIXTURES = ROOT / "tests" / "fixtures" / "profile-source"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import routerkit_profile_source as core
import routerkit_profile_network as network


def load_cli():
    path = SCRIPTS / "routerkit-profile-source.py"
    name = "routerkit_profile_source_cli"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cli = load_cli()


def fixture_nodes():
    return json.loads((FIXTURES / "nodes.json").read_text(encoding="utf-8"))["nodes"]


def make_json_node(component=None, *, label=None, user_id=None, security="reality",
                   network="tcp", public_key=None, short_id=None, flow="xtls-rprx-vision", port=None):
    from tests.json_sources import outbound
    component = component or fixture_nodes()[0]
    value = outbound(tag=component["label"] if label is None else label,
        host=component["host"], port=component["port"] if port is None else port,
        user_id=user_id, security=security, network=network, flow=flow,
        key_character=component["key_character"],
        short_id=component["short_id_pair"] if short_id is None else short_id)
    if public_key is not None:
        value["streamSettings"]["realitySettings"]["publicKey"] = public_key
    return json.dumps(value)


class PayloadParsingTests(unittest.TestCase):
    def test_json_outbound_and_config_array(self):
        from tests.json_sources import subscription
        payloads = [make_json_node(item) for item in fixture_nodes()]
        self.assertEqual(len(core.parse_compatible_nodes(payloads[0])), 1)
        self.assertEqual([n.name for n in core.parse_compatible_nodes(subscription(*payloads))],
                         [item["label"] for item in fixture_nodes()])

    def test_legacy_inputs_are_rejected_without_extraction(self):
        uri = "vl" + "ess://" + str(uuid.uuid4()) + "@node.example:443#marker"
        for value in (uri, "node: " + uri, json.dumps({"url": uri}), json.dumps(uri),
                      base64.b64encode(uri.encode()).decode(),
                      base64.urlsafe_b64encode(make_json_node().encode()).decode(),
                      make_json_node() + "\n" + make_json_node()):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(core.ProfileSourceError):
                core.parse_compatible_nodes(value)

    def test_invalid_payload_bounds_duplicates_numbers_and_depth(self):
        deep = "[" * (core.MAX_JSON_DEPTH + 2) + "{}" + "]" * (core.MAX_JSON_DEPTH + 2)
        for value in ("not JSON", "x" * (core.MAX_PAYLOAD_BYTES + 1), deep,
                      '{"outbounds":[],"outbounds":[]}', '{"outbounds":NaN}', "null", "[]"):
            with self.subTest(value_length=len(value)), self.assertRaises(core.ProfileSourceError):
                core.parse_compatible_nodes(value)
        with mock.patch.object(core, "MAX_NODES", 1), self.assertRaises(core.PayloadValidationError):
            core.parse_compatible_nodes(json.dumps([json.loads(make_json_node(i)) for i in fixture_nodes()]))

    def test_reality_and_endpoint_validation(self):
        for kwargs in ({"public_key": ""}, {"short_id": "xyz"}, {"port": 70000},
                       {"port": True}, {"user_id": "invalid"}, {"network": "grpc"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(core.NodeValidationError):
                core.parse_compatible_nodes(make_json_node(**kwargs))

    def test_duplicate_identity_and_semantic_duplicate_fail_closed(self):
        from tests.json_sources import subscription
        first = make_json_node()
        duplicate = json.loads(first)
        for tag in (duplicate["tag"], "Different"):
            duplicate["tag"] = tag
            with self.assertRaises(core.SelectionError):
                core.parse_compatible_nodes(subscription(first, duplicate))

    def test_raw_alias_is_preserved_and_reported_as_tcp(self):
        node = core.parse_compatible_nodes(make_json_node(network="raw"))[0]
        self.assertEqual(node.network, "tcp")
        self.assertEqual(node.outbound["streamSettings"]["network"], "raw")


class SecretSafeSummaryTests(unittest.TestCase):
    def test_summary_and_repr_never_expose_source_labels_or_credentials(self):
        for label in ("Example Region", "Z" * 40, "user@example.invalid", "DO_NOT_LEAK_LABEL"):
            node = core.parse_compatible_nodes(make_json_node(label=label))[0]
            summary = core.safe_node_summary(node, 2)
            self.assertEqual(summary["label"], "Node 2")
            rendered = str(summary) + repr(node) + repr(core.select_nodes([node], 1))
            self.assertNotIn(label, rendered)
            self.assertNotIn(node.canonical_identity, rendered)


class SelectionAndOutputTests(unittest.TestCase):
    def setUp(self):
        self.nodes = [core.parse_compatible_nodes(make_json_node(item))[0] for item in fixture_nodes()]
        self.document = core.build_profiles_document(core.select_nodes(self.nodes, 1))

    def test_primary_only(self):
        selected = core.select_nodes(self.nodes, 1)
        self.assertIs(selected.primary, self.nodes[0])
        self.assertEqual(selected.fallbacks, ())

    def test_primary_and_two_fallbacks(self):
        selected = core.select_nodes(self.nodes, 2, [1, 3])
        self.assertEqual(selected.fallbacks, (self.nodes[0], self.nodes[2]))

    def test_primary_and_one_fallback(self):
        selected = core.select_nodes(self.nodes, 1, [2])
        self.assertEqual(selected.fallbacks, (self.nodes[1],))

    def test_duplicate_and_primary_repeated_are_rejected(self):
        for fallbacks in ([2, 2], [1]):
            with self.subTest(fallbacks=fallbacks):
                with self.assertRaises(core.SelectionError):
                    core.select_nodes(self.nodes, 1, fallbacks)

    def test_more_than_two_fallbacks_is_rejected(self):
        with self.assertRaises(core.SelectionError):
            core.select_nodes(self.nodes, 1, [2, 3, 2])

    def test_out_of_range_is_rejected(self):
        with self.assertRaises(core.SelectionError):
            core.select_nodes(self.nodes, 4)

    def test_document_has_deterministic_names_ports_and_schema(self):
        document = core.build_profiles_document(core.select_nodes(self.nodes, 1, [2, 3]))
        profiles = document["profiles"]
        self.assertEqual([item["name"] for item in profiles], ["primary", "fallback-1", "fallback-2"])
        self.assertEqual([item["port"] for item in profiles], [1082, 1083, 1084])
        self.assertEqual(document["schema"], core.PROFILES_SCHEMA)
        self.assertTrue(all("outbound" in item and "vless" not in item for item in profiles))

    def test_existing_regular_destination_requires_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            output.write_text("competing", encoding="utf-8")
            with self.assertRaises(core.OutputExistsError):
                core.write_private_json(output, self.document)
            self.assertEqual(output.read_text(encoding="utf-8"), "competing")

    def test_no_overwrite_uses_link_and_preserves_private_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            real_link = os.link
            with mock.patch.object(core.os, "link", wraps=real_link) as link_mock:
                with mock.patch.object(
                    core.os, "replace", side_effect=AssertionError("replace used")
                ) as replace_mock:
                    core.write_private_json(output, self.document)
            link_mock.assert_called_once()
            replace_mock.assert_not_called()
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            self.assertEqual(list(Path(directory).glob(".profiles.json.*")), [])

    def test_overwrite_uses_replace_and_preserves_private_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            output.write_text("old", encoding="utf-8")
            real_replace = os.replace
            with mock.patch.object(core.os, "link", side_effect=AssertionError("link used")):
                with mock.patch.object(core.os, "replace", wraps=real_replace) as replace_mock:
                    core.write_private_json(output, self.document, overwrite=True)
            replace_mock.assert_called_once()
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            self.assertEqual(list(Path(directory).glob(".profiles.json.*")), [])

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks are unavailable")
    def test_output_symlink_is_rejected_even_with_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target.json"
            target.write_text("competing", encoding="utf-8")
            output = Path(directory) / "profiles.json"
            output.symlink_to(target)
            with self.assertRaises(core.ProfileSourceError):
                core.write_private_json(output, self.document, overwrite=True)
            self.assertEqual(target.read_text(encoding="utf-8"), "competing")

    def test_output_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            output.mkdir()
            with self.assertRaises(core.ProfileSourceError):
                core.write_private_json(output, self.document, overwrite=True)

    def test_publish_race_preserves_competing_destination_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            real_link = os.link

            def create_competitor_then_link(source, destination):
                Path(destination).write_text("competing", encoding="utf-8")
                real_link(source, destination)

            with mock.patch.object(core.os, "link", side_effect=create_competitor_then_link):
                with self.assertRaises(core.OutputExistsError):
                    core.write_private_json(output, self.document)
            self.assertEqual(output.read_text(encoding="utf-8"), "competing")
            self.assertEqual(list(Path(directory).glob(".profiles.json.*")), [])

    def test_link_error_is_generic_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(core.os, "link", side_effect=OSError("synthetic detail")):
                with self.assertRaises(core.ProfileSourceError) as caught:
                    core.write_private_json(output, self.document)
            self.assertNotIn("synthetic detail", str(caught.exception))
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(directory).glob(".profiles.json.*")), [])

    def test_missing_link_support_fails_closed_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(core.os, "link", None):
                with self.assertRaises(core.ProfileSourceError):
                    core.write_private_json(output, self.document)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(directory).glob(".profiles.json.*")), [])

    def test_overwrite_creates_no_backup_file(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            output.write_text("old", encoding="utf-8")
            core.write_private_json(output, self.document, overwrite=True)
            self.assertEqual([item.name for item in Path(directory).iterdir()], ["profiles.json"])
            self.assertEqual(list(Path(directory).glob(".profiles.json.*")), [])


class CliSafetyTests(unittest.TestCase):
    def run_cli(self, argv, *, stdin_values=()):
        stdout = io.StringIO()
        stderr = io.StringIO()
        values = iter(stdin_values)
        with mock.patch("builtins.input", side_effect=lambda _prompt="": next(values)):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cli.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_hidden_input_does_not_echo_payload(self):
        link = make_json_node(label="Hidden Example")
        with mock.patch.object(cli.getpass, "getpass", return_value=link):
            code, stdout, stderr = self.run_cli(["--list"])
        self.assertEqual(code, 0)
        self.assertNotIn(link, stdout + stderr)

    def test_environment_source_is_secret_safe(self):
        link = make_json_node(label="Environment Example")
        with mock.patch.dict(os.environ, {"ROUTERKIT_TEST_SOURCE": link}):
            code, stdout, stderr = self.run_cli(["--source-env", "ROUTERKIT_TEST_SOURCE", "--list"])
        self.assertEqual(code, 0)
        self.assertNotIn(link, stdout + stderr)

    def test_internal_consume_flag_requires_environment_mode(self):
        code, stdout, stderr = self.run_cli(["--consume-source-env", "--list"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("requires --source-env", stderr)

    def test_internal_environment_consumption_precedes_acquisition_and_preserves_others(self):
        name = "ROUTERKIT_CONSUMED_SOURCE"
        other = "ROUTERKIT_UNRELATED_SETTING"
        link = make_json_node(label="Consumed Offline")

        def acquire(payload):
            self.assertEqual(payload, link)
            self.assertNotIn(name, os.environ)
            self.assertEqual(os.environ[other], "kept")
            return payload

        with mock.patch.dict(os.environ, {name: link, other: "kept"}):
            with mock.patch.object(cli, "acquire_source_payload", side_effect=acquire) as acquisition:
                code, stdout, stderr = self.run_cli(
                    ["--source-env", name, "--consume-source-env", "--list"]
                )
            self.assertNotIn(name, os.environ)
            self.assertEqual(os.environ[other], "kept")
        self.assertEqual(code, 0)
        acquisition.assert_called_once_with(link)
        self.assertNotIn(link, stdout + stderr)

    def test_consumed_https_environment_is_absent_at_resolver_boundary(self):
        name = "ROUTERKIT_HTTPS_SOURCE"
        source = "https://source.example/path?token=DO_NOT_LEAK_CONSUMED"
        link = make_json_node(label="Resolved Consumed")
        resolved = network.ResolvedPayload(link, len(link.encode()), 0, "text/plain")

        def resolve(value):
            self.assertEqual(value, source)
            self.assertNotIn(name, os.environ)
            return resolved

        with mock.patch.dict(os.environ, {name: source}):
            with mock.patch.object(cli, "resolve_https_source", side_effect=resolve) as resolver:
                code, stdout, stderr = self.run_cli(
                    ["--source-env", name, "--consume-source-env", "--list"]
                )
            self.assertNotIn(name, os.environ)
        self.assertEqual(code, 0)
        resolver.assert_called_once_with(source)
        self.assertNotIn(source, stdout + stderr)
        self.assertNotIn(link, stdout + stderr)

    def test_missing_consumed_environment_is_generic_and_secret_safe(self):
        name = "ROUTERKIT_MISSING_SOURCE"
        marker = "DO_NOT_LEAK_MISSING_SOURCE"
        with mock.patch.dict(os.environ, {}, clear=True):
            code, stdout, stderr = self.run_cli(
                ["--source-env", name, "--consume-source-env", "--list"]
            )
        self.assertEqual(code, 2)
        self.assertNotIn(marker, stdout + stderr)
        self.assertIn("not set", stderr)

    def test_file_source_list_and_dry_run_create_no_output(self):
        link = make_json_node()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.txt"
            output = Path(directory) / "profiles.json"
            source.write_text(link, encoding="utf-8")
            source.chmod(0o600)
            code, _, _ = self.run_cli(["--source-file", str(source), "--list", "--output", str(output)])
            self.assertEqual(code, 0)
            self.assertFalse(output.exists())
            code, _, _ = self.run_cli([
                "--source-file", str(source), "--primary-index", "1", "--dry-run", "--output", str(output)
            ])
            self.assertEqual(code, 0)
            self.assertFalse(output.exists())

    def test_uri_schemes_return_two_without_network_or_echo(self):
        cases = (
            ("http://example.invalid/source", cli.UNSUPPORTED_URL_MESSAGE),
            ("file:/private/source", cli.UNSUPPORTED_URL_MESSAGE),
            ("file:///private/source", cli.UNSUPPORTED_URL_MESSAGE),
            ("data:text/plain,private-value", cli.UNSUPPORTED_URL_MESSAGE),
            ("ftp://example.invalid/source", cli.UNSUPPORTED_URL_MESSAGE),
            ("mailto:private@example.invalid", cli.UNSUPPORTED_URL_MESSAGE),
            ("ssh://example.invalid/source", cli.UNSUPPORTED_URL_MESSAGE),
            ("FiLe:/private/mixed-case", cli.UNSUPPORTED_URL_MESSAGE),
            ("  MAILTO:private@example.invalid  \n", cli.UNSUPPORTED_URL_MESSAGE),
        )
        for value, message in cases:
            with self.subTest(value=value):
                with mock.patch.object(cli.getpass, "getpass", return_value=value):
                    code, stdout, stderr = self.run_cli(["--list"])
                self.assertEqual(code, 2)
                self.assertIn(message, stderr)
                self.assertNotIn(value, stdout + stderr)

    def test_https_source_payload_reaches_offline_parser_without_echo(self):
        source = "https://source.example/path?token=DO_NOT_LEAK_SOURCE"
        link = make_json_node(label="HTTPS Example")
        resolved = network.ResolvedPayload(link, len(link.encode()), 0, "text/plain")
        with mock.patch.object(cli.getpass, "getpass", return_value=source):
            with mock.patch.object(cli, "resolve_https_source", return_value=resolved) as resolver:
                code, stdout, stderr = self.run_cli(["--list"])
        self.assertEqual(code, 0)
        resolver.assert_called_once_with(source)
        self.assertNotIn(source, stdout + stderr)
        self.assertNotIn(link, stdout + stderr)

    def test_https_outer_whitespace_is_normalized_for_hidden_and_environment_input(self):
        source = "https://source.example/sub?token=synthetic"
        surrounded = " \t" + source + "\r\n"
        link = make_json_node(label="Normalized HTTPS")
        resolved = network.ResolvedPayload(link, len(link.encode()), 0)
        cases = (
            ([], mock.patch.object(cli.getpass, "getpass", return_value=surrounded)),
            (
                ["--source-env", "ROUTERKIT_TEST_SOURCE"],
                mock.patch.dict(os.environ, {"ROUTERKIT_TEST_SOURCE": surrounded}),
            ),
        )
        for argv, source_context in cases:
            with self.subTest(argv=argv), source_context:
                with mock.patch.object(cli, "resolve_https_source", return_value=resolved) as resolver:
                    code, stdout, stderr = self.run_cli(argv + ["--list"])
            self.assertEqual(code, 0)
            resolver.assert_called_once_with(source)
            self.assertNotIn(source, stdout + stderr)

    @unittest.skipUnless(os.name == "posix", "POSIX permission semantics required")
    def test_https_source_file_lf_and_crlf_are_normalized(self):
        source_value = "https://source.example/sub?token=synthetic"
        link = make_json_node(label="File HTTPS")
        resolved = network.ResolvedPayload(link, len(link.encode()), 0)
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=repr(ending)), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "source.txt"
                source.write_bytes((source_value + ending).encode())
                source.chmod(0o600)
                with mock.patch.object(cli, "resolve_https_source", return_value=resolved) as resolver:
                    code, stdout, stderr = self.run_cli(["--source-file", str(source), "--list"])
                self.assertEqual(code, 0)
                resolver.assert_called_once_with(source_value)
                self.assertNotIn(source_value, stdout + stderr)

    def test_internal_whitespace_multiline_and_empty_https_values_fail_without_leak(self):
        values = (
            "https://source.example/pa th?token=DO_NOT_LEAK_SPACE",
            "https://source.example/one\nhttps://source.example/two",
            " \r\n\t",
        )
        for value in values:
            with self.subTest(value=repr(value)):
                with mock.patch.object(cli.getpass, "getpass", return_value=value):
                    code, stdout, stderr = self.run_cli(["--list"])
                self.assertEqual(code, 1)
                self.assertNotIn(value, stdout + stderr)

    def test_raw_payload_is_not_rewritten_by_https_normalization(self):
        link = make_json_node()
        payload = "  " + link + "  \n"
        self.assertIs(cli.acquire_source_payload(payload), payload)

    def test_https_base64_subscription_is_rejected(self):
        link = make_json_node(label="Base64 HTTPS")
        payload = base64.b64encode(link.encode()).decode()
        resolved = network.ResolvedPayload(payload, len(payload), 0)
        with mock.patch.object(cli.getpass, "getpass", return_value="https://source.example/sub"):
            with mock.patch.object(cli, "resolve_https_source", return_value=resolved):
                code, stdout, stderr = self.run_cli(["--list"])
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("Expected Xray JSON", stderr)

    def test_redirected_https_json_subscription_reaches_offline_parser(self):
        link = make_json_node(label="Redirect JSON")
        payload = json.dumps({"outbounds": [json.loads(link)]})
        resolved = network.ResolvedPayload(payload, len(payload.encode()), 1, "application/json")
        with mock.patch.object(cli.getpass, "getpass", return_value="https://short.example/s"):
            with mock.patch.object(cli, "resolve_https_source", return_value=resolved):
                code, stdout, stderr = self.run_cli(["--list", "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(stdout)
        self.assertIn("compatible_nodes", parsed)
        self.assertNotIn(link, stdout + stderr)

    def test_https_dry_run_reads_but_writes_nothing(self):
        link = make_json_node()
        resolved = network.ResolvedPayload(link, len(link.encode()), 0)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(cli.getpass, "getpass", return_value="https://source.example/sub"):
                with mock.patch.object(cli, "resolve_https_source", return_value=resolved) as resolver:
                    code, stdout, stderr = self.run_cli(
                        ["--primary-index", "1", "--dry-run", "--output", str(output)]
                    )
            self.assertEqual(code, 0)
            resolver.assert_called_once()
            self.assertFalse(output.exists())
            self.assertIn("no profiles file was written", stdout)
            self.assertEqual(stderr, "")

    @unittest.skipUnless(os.name == "posix", "POSIX permission semantics required")
    def test_https_selection_writes_owner_only_output(self):
        link = make_json_node()
        resolved = network.ResolvedPayload(link, len(link.encode()), 0)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(cli.getpass, "getpass", return_value="https://source.example/sub"):
                with mock.patch.object(cli, "resolve_https_source", return_value=resolved):
                    code, _stdout, _stderr = self.run_cli(
                        ["--primary-index", "1", "--yes", "--output", str(output)]
                    )
            self.assertEqual(code, 0)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_https_failure_creates_no_output_and_hides_source(self):
        source = "https://source.example/path?token=DO_NOT_LEAK_FAILURE"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(cli.getpass, "getpass", return_value=source):
                with mock.patch.object(
                    cli,
                    "resolve_https_source",
                    side_effect=network.DnsResolutionError("DNS resolution failed."),
                ):
                    code, stdout, stderr = self.run_cli(["--output", str(output)])
            self.assertEqual(code, 1)
            self.assertFalse(output.exists())
            self.assertNotIn(source, stdout + stderr)

    def test_colon_later_in_malformed_payload_is_not_classified_as_scheme(self):
        value = "ordinary payload with colon: private-value"
        with mock.patch.object(cli.getpass, "getpass", return_value=value):
            code, stdout, stderr = self.run_cli(["--list"])
        self.assertEqual(code, 1)
        self.assertNotIn(cli.UNSUPPORTED_URL_MESSAGE, stderr)
        self.assertNotIn(value, stdout + stderr)

    def test_raw_uri_is_rejected_by_acquisition_without_echo(self):
        payload = "  VlEsS://synthetic-input  \n"
        with mock.patch.object(cli.getpass, "getpass", return_value=payload):
            code, stdout, stderr = self.run_cli(["--list"])
        self.assertEqual(code, 2)
        self.assertNotIn(payload.strip(), stdout + stderr)

    @unittest.skipUnless(os.name == "posix", "POSIX permission semantics required")
    def test_owner_only_source_modes_are_accepted(self):
        link = make_json_node()
        for mode in (0o400, 0o600):
            with self.subTest(mode=oct(mode)), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "source.txt"
                source.write_text(link, encoding="utf-8")
                source.chmod(mode)
                code, stdout, stderr = self.run_cli(["--source-file", str(source), "--list"])
                self.assertEqual(code, 0)
                self.assertNotIn(link, stdout + stderr)

    @unittest.skipUnless(os.name == "posix", "POSIX permission semantics required")
    def test_group_or_other_source_modes_are_rejected_without_output(self):
        marker = "DO_NOT_" + "LEAK_SOURCE_VALUE"
        for mode in (0o644, 0o660):
            with self.subTest(mode=oct(mode)), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "source.txt"
                output = Path(directory) / "profiles.json"
                source.write_text(marker, encoding="utf-8")
                source.chmod(mode)
                code, stdout, stderr = self.run_cli([
                    "--source-file", str(source), "--list", "--output", str(output)
                ])
                self.assertEqual(code, 2)
                self.assertFalse(output.exists())
                self.assertNotIn(marker, stdout + stderr)

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks are unavailable")
    def test_source_symlink_is_rejected_without_output(self):
        marker = "DO_NOT_" + "LEAK_SOURCE_VALUE"
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target.txt"
            target.write_text(marker, encoding="utf-8")
            target.chmod(0o600)
            source = Path(directory) / "source.txt"
            source.symlink_to(target)
            output = Path(directory) / "profiles.json"
            code, stdout, stderr = self.run_cli([
                "--source-file", str(source), "--list", "--output", str(output)
            ])
            self.assertEqual(code, 2)
            self.assertFalse(output.exists())
            self.assertNotIn(marker, stdout + stderr)

    def test_source_directory_is_rejected_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            output = Path(directory) / "profiles.json"
            code, _, _ = self.run_cli([
                "--source-file", str(source), "--list", "--output", str(output)
            ])
            self.assertEqual(code, 2)
            self.assertFalse(output.exists())

    def test_oversized_and_invalid_utf8_sources_are_rejected(self):
        cases = (
            b"x" * (core.MAX_PAYLOAD_BYTES + 1),
            b"\xff\xfe\xfd",
        )
        for data in cases:
            with self.subTest(size=len(data)), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "source.txt"
                output = Path(directory) / "profiles.json"
                source.write_bytes(data)
                source.chmod(0o600)
                code, _, _ = self.run_cli([
                    "--source-file", str(source), "--list", "--output", str(output)
                ])
                self.assertEqual(code, 1)
                self.assertFalse(output.exists())

    def test_source_descriptor_is_closed_on_success_and_read_failure(self):
        link = make_json_node()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.txt"
            source.write_text(link, encoding="utf-8")
            source.chmod(0o600)
            real_close = os.close
            with mock.patch.object(cli.os, "close", wraps=real_close) as close_mock:
                self.assertEqual(cli._read_source_file(str(source)), link)
            close_mock.assert_called_once()

            real_close = os.close
            with mock.patch.object(cli.os, "read", side_effect=OSError("synthetic detail")):
                with mock.patch.object(cli.os, "close", wraps=real_close) as close_mock:
                    with self.assertRaises(cli.CliConfigurationError) as caught:
                        cli._read_source_file(str(source))
            close_mock.assert_called_once()
            self.assertNotIn("synthetic detail", str(caught.exception))

    def test_json_listing_does_not_expose_marker(self):
        marker = "DO_NOT_" + "LEAK_SECRET_VALUE"
        link = make_json_node(label=marker)
        with mock.patch.object(cli.getpass, "getpass", return_value=link):
            code, stdout, stderr = self.run_cli(["--list", "--json"])
        self.assertEqual(code, 0)
        json.loads(stdout)
        self.assertNotIn(marker, stdout + stderr)

    def test_json_without_list_is_cli_error(self):
        with mock.patch.object(cli.getpass, "getpass") as hidden:
            code, _, _ = self.run_cli(["--json"])
        self.assertEqual(code, 2)
        hidden.assert_not_called()

    def test_no_raw_source_value_argument_exists(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                cli.build_parser().parse_args(["--source-value", "not-a-real-payload"])
        self.assertEqual(caught.exception.code, 2)

    def test_fallback_without_primary_is_rejected_before_input(self):
        with mock.patch.object(cli.getpass, "getpass") as hidden:
            code, _, _ = self.run_cli(["--fallback-index", "2"])
        self.assertEqual(code, 2)
        hidden.assert_not_called()

    def test_cancellation_writes_nothing(self):
        link = make_json_node()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(cli.getpass, "getpass", return_value=link):
                code, _, _ = self.run_cli(["--output", str(output)], stdin_values=["q"])
            self.assertEqual(code, 1)
            self.assertFalse(output.exists())

    def test_network_keyboard_interrupt_is_generic_and_writes_nothing(self):
        source = "https://source.example/path?token=DO_NOT_LEAK_INTERRUPT"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(cli.getpass, "getpass", return_value=source):
                with mock.patch.object(cli, "resolve_https_source", side_effect=KeyboardInterrupt):
                    code, stdout, stderr = self.run_cli(["--output", str(output)])
            self.assertEqual(code, 1)
            self.assertFalse(output.exists())
            self.assertIn("Cancelled; no further actions were taken.", stderr)
            self.assertIn("Check whether the requested output file exists before retrying.", stderr)
            self.assertNotIn(source, stdout + stderr)

    def test_write_and_force_rules(self):
        link = make_json_node()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profiles.json"
            with mock.patch.object(cli.getpass, "getpass", return_value=link):
                code, _, _ = self.run_cli(["--primary-index", "1", "--yes", "--output", str(output)])
            self.assertEqual(code, 0)
            with mock.patch.object(cli.getpass, "getpass", return_value=link):
                code, _, _ = self.run_cli(["--primary-index", "1", "--yes", "--output", str(output)])
            self.assertEqual(code, 2)
            with mock.patch.object(cli.getpass, "getpass", return_value=link):
                code, _, _ = self.run_cli(["--primary-index", "1", "--yes", "--force", "--output", str(output)])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
