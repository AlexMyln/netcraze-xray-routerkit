"""Protected spool and real TLS first-run service, without a target bypass API."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock


@unittest.skipIf(os.name == "nt", "target POSIX service; desktop channel tests run on both OS")
class SeedJobTests(unittest.TestCase):
    def setUp(self):
        import routerkit_control as c
        import routerkit_seed_service as service
        self.c, self.service = c, service
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "opt"
        self.root.mkdir(mode=0o700)
        self.storage = {"device": "synthetic", "filesystem_id": "synthetic"}
        self.jobs = service.SeedJobs(self.root, self.storage)
        self.guard = patch("routerkit_update.Runtime.guard", return_value=self.storage)
        self.guard.start()
        self.addCleanup(self.guard.stop)

    def put(self, name, value):
        self.c.mkdir(self.root, (self.root / name).parent)
        self.c.publish(self.root, self.root / name, self.c.encode(value))

    def test_private_claim_survives_failed_launch_and_fresh_process_never_replays(self):
        self.put(self.service.BASE + "/bundle.json", {"metadata": {"files": {}}})
        secret = "synthetic-hidden-source"
        request = {"action": "runtime", "params": {"selection": secret}}
        with patch.object(self.c, "verify_tree"), patch.object(self.service.subprocess, "Popen", side_effect=OSError) as launch:
            with self.assertRaisesRegex(self.c.ControlError, "FIRST_INSTALL_LAUNCH_UNKNOWN"):
                self.jobs.submit("a" * 32, request)
            self.assertNotIn(secret, repr(launch.call_args))
            self.assertEqual(launch.call_args.kwargs["start_new_session"], True)
        path = self.root / self.service.BASE / "requests" / ("a" * 32 + ".json")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertIn(secret, path.read_text())
        fresh = self.service.SeedJobs(self.root, self.storage)
        self.assertEqual(fresh.status("a" * 32)["state"], "unknown")
        with self.assertRaisesRegex(self.c.ControlError, "FIRST_INSTALL_OUTCOME_QUERY_REQUIRED"):
            fresh.submit("a" * 32, request)

    def test_dead_or_reused_process_is_recovery_and_active_job_is_not_replayed(self):
        self.put(self.service.BASE + "/" + "b" * 32 + ".json",
                 {"state": "running", "owner": [1234, "old", 1, 2], "boot": self.c.boot_identity(), "result": None})
        with patch.object(self.c, "epoch", return_value=(1234, "new", 1, 2)):
            self.assertEqual(self.jobs.status("b" * 32)["state"], "recovery")
        with patch.object(self.c, "epoch", return_value=(1234, "old", 1, 2)):
            with patch.object(Path, "read_text", return_value="1234 (synthetic) S"):
                self.assertEqual(self.jobs.status("b" * 32)["state"], "running")

    def test_post_adoption_jobs_use_fresh_frozen_dispatch_and_no_secret_arguments(self):
        with patch.object(self.c, "active"), patch.object(self.service.subprocess, "Popen") as launch:
            self.jobs.submit("c" * 32, {"action": "panel", "params": {"password": "synthetic-only-panel-secret"}})
        self.assertEqual(launch.call_args.args[0], [str(self.root / "bin/routerkit"), "first-install", "run", "--id", "c" * 32])
        self.assertNotIn("synthetic-only-panel-secret", repr(launch.call_args))

    def test_workstation_cannot_provision_service_or_make_target_writes(self):
        self.guard.stop()
        with patch.object(self.c, "mkdir") as mkdir:
            with self.assertRaises(self.c.ControlError):
                self.service.provision(self.root, bind="192.168.50.1", storage=self.storage)
            mkdir.assert_not_called()


@unittest.skipIf(os.name == "nt", "target service is POSIX")
class SeedTLSTests(unittest.TestCase):
    setUp = SeedJobTests.setUp
    put = SeedJobTests.put

    def test_tls_auth_host_origin_allowlist_jobs_and_final_retirement(self):
        from tests.installer.test_native_install import NativeInstallTests, x509
        if x509 is None:
            self.skipTest("desktop pinned cryptography dependency")
        fixture = NativeInstallTests("test_public_seed_has_no_acceptance_and_http_cannot_deliver")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        directory = self.root / self.service.SERVICE
        self.c.mkdir(self.root, directory)
        for name, source in (("server.crt", "test.crt"), ("server.key", "test.key")):
            self.c.publish(self.root, directory / name, (Path(fixture.tmp.name) / source).read_bytes())
        token = "a" * 64
        now = int(time.time())
        import hashlib
        self.put(self.service.SERVICE + "/config.json", {"bind": "localhost", "port": 8444,
            "storage": self.storage, "created": now, "expires": now + 60,
            "token_sha256": hashlib.sha256(token.encode()).hexdigest()})
        self.put(self.service.SERVICE + "/enrollment.json", {"token": token})
        created = threading.Event()
        original = self.service.HTTPServer
        actual = []
        def factory(_address, handler):
            server = original(("127.0.0.1", 0), handler)
            actual.append(server)
            created.set()
            return server
        jobs = Mock()
        jobs.status.return_value = {"id": "b" * 32, "state": "unknown"}
        jobs.submit.return_value = {"id": "b" * 32, "state": "accepted"}
        jobs.complete.return_value = {"state": "complete"}
        errors = []
        def run():
            try:
                self.service.serve(self.root)
            except Exception as error:
                errors.append(type(error).__name__)
        with patch.object(self.service, "HTTPServer", side_effect=factory), patch.object(self.service, "SeedJobs", return_value=jobs):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            self.assertTrue(created.wait(5))
            context = ssl.create_default_context(cafile=str(directory / "server.crt"))
            def request(method, path, *, authorized=True, extra=None, body=None):
                headers = {"Host": "localhost:8444"}
                if authorized:
                    headers["Authorization"] = "Bearer " + token
                headers.update(extra or {})
                client = http.client.HTTPSConnection("127.0.0.1", actual[0].server_port, context=context, timeout=5)
                client.request(method, path, body=body, headers=headers)
                response = client.getresponse()
                result = response.status, json.loads(response.read())
                client.close()
                return result
            self.assertEqual(request("GET", "/v1/jobs/" + "b" * 32, authorized=False)[0], 401)
            self.assertEqual(request("GET", "/v1/jobs/" + "b" * 32, extra={"Origin": "https://example.com"})[0], 403)
            self.assertEqual(request("GET", "/rci/parse")[0], 404)
            self.assertEqual(request("GET", "/v1/jobs/" + "b" * 32)[1]["state"], "unknown")
            jobs.status.side_effect = self.c.ControlError('A' * 64, 1)
            self.assertEqual(request('GET', '/v1/jobs/' + 'b' * 32),
                             (409, {'result': 'SEED_JOB_REVIEW_REQUIRED'}))
            jobs.status.side_effect = None
            value = json.dumps({"action": "runtime", "params": {"selection": "synthetic-secret"}}).encode()
            self.assertEqual(request("POST", "/v1/jobs/" + "b" * 32, body=value, extra={"Content-Type": "application/json"})[1]["state"], "accepted")
            self.assertEqual(request("POST", "/v1/complete/" + 'b' * 32, body=b"")[1], {"state": "complete"})
            thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertFalse((directory / "enrollment.json").exists())


if __name__ == "__main__":
    unittest.main()
