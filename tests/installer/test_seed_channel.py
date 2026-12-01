import json
import ssl
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from routerkit_installer.errors import InstallError
from routerkit_installer.seed_channel import SeedChannel
from .test_native_install import x509, VOLUME


class SafeErrorsTests(unittest.TestCase):
    def test_unknown_seed_response_cannot_echo_input_into_public_error(self):
        channel = SeedChannel.__new__(SeedChannel)
        channel.token = 'a' * 64
        channel.wire = SimpleNamespace(_exchange=Mock())
        for text in ('synthetic protected source body', 'A' * 64, 'BUSY\nsynthetic-private-value', {'raw': 'private'}):
            channel.wire._exchange.return_value = 409, {'content-type': 'application/json'}, json.dumps({'result': text}).encode()
            with self.assertRaisesRegex(InstallError, '^SEED_JOB_REVIEW_REQUIRED$'):
                channel.observe()
        channel.wire._exchange.return_value = 409, {'content-type': 'application/json'}, b'{"result":"BUSY"}'
        with self.assertRaisesRegex(InstallError, '^BUSY$'):
            channel.observe()


@unittest.skipUnless(x509, "desktop pinned cryptography dependency")
class EnrollmentTests(unittest.TestCase):
    def test_certificate_is_bound_to_authenticated_target_and_secret_stays_in_headers(self):
        from .test_native_install import NativeInstallTests
        fixture = NativeInstallTests("test_public_seed_has_no_acceptance_and_http_cannot_deliver")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        from pathlib import Path
        cert = (Path(fixture.tmp.name) / "test.crt").read_text()
        parent = SimpleNamespace(host="localhost", _exchange=Mock())
        api = SimpleNamespace(channel=parent, _volume=Mock(return_value=VOLUME), _status=Mock())
        envelope = {"bind": "localhost", "port": 8444, "token": "a" * 64, "certificate": cert}
        parent._exchange.return_value = 200, {}, json.dumps(envelope).encode()
        channel = SeedChannel(api, {}, "b" * 32)
        self.assertEqual(channel.wire.context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(channel.wire.context.check_hostname)
        api._volume.assert_called_once_with("b" * 32, {}, "seed-enroll")
        channel.wire._exchange = Mock(return_value=(200, {"content-type": "application/json"}, json.dumps({"id": "b" * 32, "state": "unknown"}).encode()))
        self.assertEqual(channel.job("b" * 32)["state"], "unknown")
        args = channel.wire._exchange.call_args
        self.assertNotIn("a" * 64, args.args[1])
        self.assertEqual(args.kwargs["authorization"], "Bearer " + "a" * 64)
        with self.assertRaisesRegex(InstallError, "SEED_JOB_REJECTED"):
            channel.job("b" * 32, {"action": "console", "params": {}})
        channel.close()
        self.assertIsNone(channel.token)
        parent._exchange.return_value = 200, {}, json.dumps({**envelope, "bind": "different-target"}).encode()
        with self.assertRaisesRegex(InstallError, "SEED_ENROLLMENT_REJECTED"):
            SeedChannel(api, {}, "b" * 32)
