"""Protected spool and real TLS first-run service, without a target bypass API."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import socket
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

    def start(self, *, lifetime=60):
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
        self.token = "a" * 64
        now = int(time.time())
        import hashlib
        self.put(self.service.SERVICE + "/config.json", {"bind": "localhost", "port": 8444,
            "storage": self.storage, "created": now, "expires": now + lifetime,
            "token_sha256": hashlib.sha256(self.token.encode()).hexdigest()})
        self.put(self.service.SERVICE + "/enrollment.json", {"token": self.token})
        self.directory = directory
        created = threading.Event()
        original = self.service.SeedServer
        actual = []
        self.peer_addresses = {}
        class LocalServer(original):
            def get_request(server):
                request, address = super().get_request()
                # macOS cannot bind other 127/8 sources without host network
                # changes. Model only peer metadata, retaining real TLS and
                # the production accept/worker/cleanup implementation.
                return request, (self.peer_addresses.pop(address[1], address[0]), address[1])
        def factory(_address, handler):
            server = LocalServer(("127.0.0.1", 0), handler)
            actual.append(server)
            created.set()
            return server
        jobs = Mock()
        jobs.status.return_value = {"id": "b" * 32, "state": "unknown"}
        jobs.submit.return_value = {"id": "b" * 32, "state": "accepted"}
        jobs.complete.return_value = {"state": "complete"}
        self.errors = []
        def run():
            try:
                self.service.serve(self.root)
            except Exception as error:
                self.errors.append(type(error).__name__)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(self.service, "SeedServer", side_effect=factory))
        stack.enter_context(patch.object(self.service, "SeedJobs", return_value=jobs))
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.assertTrue(created.wait(5))
        self.server, self.jobs = actual[0], jobs
        self.context = ssl.create_default_context(cafile=str(directory / "server.crt"))
        def stop():
            self.server.completed = True
            self.thread.join(5)
            self.assertFalse(self.thread.is_alive())
            self.assertEqual(self.errors, [])
        self.addCleanup(stop)

    def request(self, method, path, *, authorized=True, extra=None, body=None):
        headers = {"Host": "localhost:8444"}
        if authorized:
            headers["Authorization"] = "Bearer " + self.token
        headers.update(extra or {})
        client = http.client.HTTPSConnection("127.0.0.1", self.server.server_port, context=self.context, timeout=2)
        try:
            client.request(method, path, body=body, headers=headers)
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    def peer(self, *, tls=False, address=None):
        peer = socket.socket()
        peer.settimeout(2)
        peer.bind(("127.0.0.1", 0))
        if address:
            self.peer_addresses[peer.getsockname()[1]] = address
        peer.connect(("127.0.0.1", self.server.server_port))
        if tls:
            peer = self.context.wrap_socket(peer, server_hostname="localhost")
        self.addCleanup(peer.close)
        return peer

    def wait_connections(self, count):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with self.server.connection_lock:
                if len(self.server.connections) == count:
                    return
            time.sleep(.01)
        self.fail("seed connection count did not reach %d" % count)

    def post(self):
        return self.request("POST", "/v1/jobs/" + "b" * 32,
            body=b'{"action":"runtime","params":{}}', extra={"Content-Type": "application/json"})

    def test_tls_auth_host_origin_allowlist_jobs_and_final_retirement(self):
        self.start()
        self.assertEqual(self.request("GET", "/v1/jobs/" + "b" * 32, authorized=False)[0], 401)
        self.assertEqual(self.request("GET", "/v1/jobs/" + "b" * 32, extra={"Origin": "https://example.com"})[0], 403)
        self.assertEqual(self.request("GET", "/v1/jobs/" + "b" * 32, extra={"Host": "different-target:8444"})[0], 403)
        self.assertEqual(self.request("POST", "/v1/jobs/" + "b" * 32, body=b"{}",
            extra={"Content-Type": "application/json", "Content-Length": str(2 * 1024 * 1024 + 1)})[0], 400)
        self.assertEqual(self.request("POST", "/v1/jobs/" + "b" * 32, body=b"{}",
            extra={"Content-Type": "text/plain"})[0], 400)
        self.assertEqual(self.request("GET", "/rci/parse")[0], 404)
        self.assertEqual(self.request("GET", "/v1/jobs/" + "b" * 32)[1]["state"], "unknown")
        self.jobs.status.side_effect = self.c.ControlError('A' * 64, 1)
        self.assertEqual(self.request('GET', '/v1/jobs/' + 'b' * 32),
                         (409, {'result': 'SEED_JOB_REVIEW_REQUIRED'}))
        self.jobs.status.side_effect = None
        self.assertEqual(self.post()[1]["state"], "accepted")
        self.assertEqual(self.request("POST", "/v1/complete/" + 'b' * 32, body=b"")[1], {"state": "complete"})
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        self.assertFalse((self.directory / "enrollment.json").exists())

    def test_two_idle_tcp_peers_do_not_block_authenticated_action(self):
        self.start()
        self.peer()
        self.peer()
        self.wait_connections(2)
        self.assertEqual(self.post()[1]["state"], "accepted")
        self.jobs.submit.assert_called_once_with("b" * 32, {"action": "runtime", "params": {}})

    def test_slow_tls_headers_and_authenticated_body_do_not_hold_job_lock(self):
        self.start()
        headers = self.peer(tls=True)
        headers.sendall(b"GET /v1/observe HTTP/1.1\r\nHost: local")
        body = self.peer(tls=True)
        body.sendall(("POST /v1/jobs/" + "c" * 32 + " HTTP/1.1\r\nHost: localhost:8444\r\n"
            "Authorization: Bearer " + self.token + "\r\nContent-Type: application/json\r\n"
            "Content-Length: 100\r\n\r\n{").encode())
        self.wait_connections(2)
        self.assertEqual(self.post()[1]["state"], "accepted")
        self.jobs.submit.assert_called_once()

    def test_overload_has_eight_workers_and_recovers_a_released_slot(self):
        self.start()
        peers = [self.peer(address="192.0.2.%d" % (10 + i // 3)) for i in range(8)]
        self.wait_connections(8)
        self.assertEqual(self.server.request_queue_size, 8)
        with self.assertRaises((OSError, ssl.SSLError)):
            self.peer(tls=True)
        self.wait_connections(8)
        self.jobs.submit.assert_not_called()
        peers[0].close()
        self.wait_connections(7)
        self.assertEqual(self.post()[1]["state"], "accepted")

    def test_one_peer_cannot_fill_global_capacity_and_peer_slots_are_released(self):
        self.start()
        peers = [self.peer(address="192.0.2.10") for _ in range(8)]
        self.wait_connections(3)
        # A different peer retains capacity even when the attacker opens as
        # many connections as the global worker bound.
        self.assertEqual(self.post()[1]["state"], "accepted")
        for peer in peers[3:]:
            self.assertEqual(peer.recv(1), b"")
        peers[0].close()
        self.wait_connections(2)
        self.peer(address="192.0.2.10", tls=True)
        self.wait_connections(3)

    def test_authenticated_jobs_stay_serialized(self):
        self.start()
        entered, release, parsed, second_entered = (threading.Event() for _ in range(4))
        self.addCleanup(release.set)
        calls = []
        def submit(*_):
            calls.append("entered")
            if len(calls) == 1:
                entered.set()
                self.assertTrue(release.wait(5))
            else:
                second_entered.set()
            return {"state": "accepted"}
        self.jobs.submit.side_effect = submit
        results = []
        def post():
            results.append(self.post())
        first = threading.Thread(target=post)
        first.start()
        self.assertTrue(entered.wait(2))
        from routerkit_profile_source import load_json_payload
        def parse(value):
            result = load_json_payload(value)
            parsed.set()
            return result
        with patch("routerkit_profile_source.load_json_payload", side_effect=parse):
            second = threading.Thread(target=post)
            second.start()
            self.assertTrue(parsed.wait(2))
            self.assertFalse(second_entered.wait(.2))
            self.assertEqual(calls, ["entered"])
            release.set()
            first.join(3)
            second.join(3)
        self.assertFalse(first.is_alive() or second.is_alive())
        self.assertEqual([status for status, _ in results], [200, 200])
        self.assertEqual(len(calls), 2)

    def test_retirement_rejects_waiting_job_and_closes_idle_peers_after_lost_reply(self):
        self.start()
        peers = [self.peer(address="192.0.2.10") for _ in range(2)]
        entered, release, parsed = threading.Event(), threading.Event(), threading.Event()
        replying, release_reply = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        self.addCleanup(release_reply.set)
        def complete(*_):
            entered.set()
            self.assertTrue(release.wait(5))
            return {"state": "complete"}
        self.jobs.complete.side_effect = complete
        handler = self.server.RequestHandlerClass
        original = handler.reply
        def reply(connection, status, value):
            if status == 200 and connection.path.startswith("/v1/complete/"):
                replying.set()
                self.assertTrue(release_reply.wait(3))
                raise ConnectionResetError("synthetic lost completion reply")
            return original(connection, status, value)
        results = []
        def request(call):
            try:
                results.append(call())
            except (OSError, http.client.HTTPException):
                results.append("disconnected")
        from routerkit_profile_source import load_json_payload
        def parse(value):
            result = load_json_payload(value)
            parsed.set()
            return result
        with patch.object(handler, "reply", reply), patch("routerkit_profile_source.load_json_payload", side_effect=parse):
            final = threading.Thread(target=request, args=(lambda: self.request("POST", "/v1/complete/" + "b" * 32, body=b""),))
            final.start()
            self.assertTrue(entered.wait(2))
            waiting = threading.Thread(target=request, args=(self.post,))
            waiting.start()
            self.assertTrue(parsed.wait(2))
            release.set()
            self.assertTrue(replying.wait(2))
            waiting.join(3)
            self.assertFalse(waiting.is_alive())
            self.jobs.submit.assert_not_called()
            release_reply.set()
            final.join(3)
            self.thread.join(3)
        self.assertFalse(final.is_alive() or waiting.is_alive() or self.thread.is_alive())
        self.assertTrue(self.server.completed)
        self.jobs.submit.assert_not_called()
        self.wait_connections(0)
        self.assertFalse((self.directory / "enrollment.json").exists())
        for peer in peers:
            self.assertEqual(peer.recv(1), b"")

    def test_expiry_closes_idle_connections_and_removes_enrollment(self):
        self.start(lifetime=2)
        self.peer()
        self.peer(tls=True).sendall(b"GET /v1/observe HTTP/1.1\r\n")
        self.thread.join(4)
        self.assertFalse(self.thread.is_alive())
        self.wait_connections(0)
        self.assertFalse((self.directory / "enrollment.json").exists())
        self.jobs.observe.assert_not_called()

    def test_last_worker_start_failure_releases_socket_and_enrollment_on_close(self):
        self.start()
        failed = threading.Event()
        original = threading.Thread.start
        def start(thread):
            if getattr(thread._target, "__self__", None) is self.server:
                # This is the last accept. A later successful accept must not
                # accidentally reap the unstarted worker and hide the defect.
                self.server.completed = True
                failed.set()
                raise RuntimeError("synthetic worker start failure")
            return original(thread)
        with patch.object(threading.Thread, "start", start):
            peer = self.peer()
            self.assertTrue(failed.wait(2))
            self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.errors, [])
        self.wait_connections(0)
        self.assertEqual(peer.recv(1), b"")
        self.assertFalse((self.directory / "enrollment.json").exists())
        self.jobs.submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
