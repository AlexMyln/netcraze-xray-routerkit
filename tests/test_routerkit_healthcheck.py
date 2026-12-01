import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_routerkit_autostart import build_synthetic_runtime

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import routerkit_healthcheck as health


class HealthcheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root, self.proc = build_synthetic_runtime(self.base)
        self.curl = self.root / "bin/curl"
        self.curl.parent.mkdir()
        self.record = self.base / "calls"
        self.curl.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$CURL_RECORD"
printf 'synthetic-private-helper-output'
printf 'synthetic-private-helper-error' >&2
case "$*" in
  *"$FAIL_TARGET"*) exit 22 ;;
esac
exit 0
''')
        self.curl.chmod(0o755)

    def run_health(self, *, fail="never-match", **environment):
        output = io.StringIO()
        env = dict(os.environ, CURL_RECORD=str(self.record), FAIL_TARGET=fail, **environment)
        env.pop("PORTS", None)
        env.update(environment)
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(health.shutil, "which", return_value=None), \
                contextlib.redirect_stdout(output):
            code = health.healthcheck(self.root, proc_root=self.proc)
        self.assertNotIn("synthetic-private-helper", output.getvalue())
        return code, output.getvalue()

    def select(self, count):
        config = self.root / "etc/xray/configs/03_inbounds.json"
        value = json.loads(config.read_text())
        value["inbounds"] = value["inbounds"][:count]
        config.write_text(json.dumps(value))
        tcp = self.proc / "net/tcp"
        tcp.write_text("\n".join(tcp.read_text().splitlines()[:count + 1]) + "\n")

    def test_one_two_and_three_configured_profiles_are_required(self):
        # Use independent fixtures so reducing the count never masks a failure.
        for count in (3, 2, 1):
            with self.subTest(count=count):
                self.select(count)
                self.record.unlink(missing_ok=True)
                code, output = self.run_health()
                self.assertEqual(code, 0, output)
                self.assertEqual(len(self.record.read_text().splitlines()), count + 1)

    def test_all_curl_failures_produce_nonzero_and_still_diagnose_every_endpoint(self):
        code, output = self.run_health(fail="https://api.ipify.org")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.record.read_text().splitlines()), 4)
        self.assertIn("direct: FAIL", output)
        self.assertIn("127.0.0.1:1084: FAIL", output)

    def test_one_failed_profile_is_not_hidden_by_later_success(self):
        code, output = self.run_health(fail="127.0.0.1:1083")
        self.assertEqual(code, 1)
        self.assertIn("127.0.0.1:1084: PASS", output)

    def test_direct_failure_is_mandatory(self):
        self.curl.write_text('#!/bin/sh\ncase "$*" in *socks5h*) exit 0;; *) exit 7;; esac\n')
        code, output = self.run_health()
        self.assertEqual(code, 1)
        self.assertIn("direct: FAIL", output)

    def test_successful_https_cannot_hide_wrong_listener_owner_or_exposure(self):
        tcp = self.proc / "net/tcp"
        original = tcp.read_text()
        tcp.write_text(original.replace("0100007F", "00000000"))
        self.assertEqual(self.run_health()[0], 1)
        tcp.write_text(original)
        for entry in (self.proc / "4321/fd").iterdir():
            entry.unlink()
        self.assertEqual(self.run_health()[0], 1)

    def test_ports_override_cannot_skip_a_configured_profile(self):
        self.assertEqual(self.run_health(PORTS="1082")[0], 1)
        self.assertFalse(self.record.exists())

    def test_equivalent_ports_order_is_accepted(self):
        self.assertEqual(self.run_health(PORTS="1084|1083|1082")[0], 0)

    def test_invalid_profile_never_probes_a_non_loopback_destination(self):
        config = self.root / "etc/xray/configs/03_inbounds.json"
        config.write_text(config.read_text().replace("127.0.0.1", "0.0.0.0"))
        self.assertEqual(self.run_health()[0], 1)
        self.assertFalse(self.record.exists())

    def test_curl_ignores_rc_and_proxy_bypass_and_checks_http_status(self):
        self.assertEqual(self.run_health()[0], 0)
        calls = self.record.read_text().splitlines()
        self.assertTrue(all(line.startswith("--disable ") for line in calls))
        self.assertTrue(all("--fail" in line and "--output /dev/null" in line for line in calls))
        self.assertIn("--noproxy *", calls[0])
        self.assertIn("--proxy socks5h://127.0.0.1:1082", calls[1])

    def test_shell_wrapper_propagates_failure(self):
        stub = self.base / "stub.py"
        stub.write_text("raise SystemExit(9)\n")
        shell = self.base / "healthcheck.sh"
        shell.write_text((SCRIPTS / "healthcheck.sh").read_text().replace('"$(dirname "$0")/routerkit_healthcheck.py"', str(stub)))
        result = subprocess.run(["sh", str(shell)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 9)
