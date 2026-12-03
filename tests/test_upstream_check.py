"""Offline upstream fixtures and bounded transport tests. Never access a router."""
import copy
import datetime as dt
import importlib.util
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tarfile
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'tools/maintenance/upstream_check.py'
spec = importlib.util.spec_from_file_location('upstream_check', ENTRY)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
from tests.test_routerkit_artifact_network import Response, factory_for, resolver

FIX = ROOT / 'tests/fixtures/upstream/xray-release.json'


def release(tag='v26.11.9', preview=False):
    value = json.loads(FIX.read_bytes())
    old = value['tag_name']
    value['tag_name'] = tag
    value['html_url'] = value['html_url'].replace(old, tag)
    value['prerelease'] = preview
    for a in value['assets']:
        a['browser_download_url'] = a['browser_download_url'].replace(old, tag)
    return value


class FixtureFetcher:
    def __init__(self, bodies):
        self.bodies = bodies
        self.requests = 0
    def get(self, url):
        self.requests += 1
        value = self.bodies[url]
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, bytes) else json.dumps(value).encode()


class UpstreamTests(unittest.TestCase):
    def setUp(self):
        self.ledger = m.firmware.load()
        self.pin_raw = (ROOT / 'manifests/xray-artifacts.json').read_bytes()
        self.pin = json.loads(self.pin_raw)
        self.bodies = {m.API + '/tags/v26.11.9': release(), m.API + '/latest': release(),
                       m.API + '?per_page=20&page=1': [release()]}

    def report(self, selected=()):
        return m.run('0' * 40, self.ledger, self.pin, self.pin_raw, selected, FixtureFetcher(self.bodies))

    def test_unchanged_and_candidate_and_rollback_are_distinct(self):
        self.assertEqual(self.report()['status'], 'unchanged')
        for tag, expected in [('v26.12.1', 'candidate_for_review'), ('v26.9.1', 'rollback_needs_review')]:
            self.bodies[m.API + '/latest'] = release(tag)
            r = self.report()
            self.assertEqual(r['status'], 'review_required')
            self.assertEqual(r['checks'][1]['status'], expected)
            self.assertFalse(r['checks'][1]['archive_verified'])
            self.assertEqual(r['hardware'], 'not_tested')
            self.assertFalse(r['write_authorized'])
            self.assertFalse(r['remote_configured'])

    def test_prereleases_never_become_stable(self):
        self.bodies[m.API + '?per_page=20&page=1'] = [release('v26.12.1', True), release()]
        r = self.report()
        self.assertEqual(r['checks'][2]['prereleases'][0]['tag'], 'v26.12.1')
        self.assertEqual(r['checks'][1]['status'], 'unchanged')
        self.bodies[m.API + '/latest'] = release('v26.12.1', True)
        self.assertEqual(self.report()['checks'][1]['status'], 'unverified')

    def test_missing_duplicate_misbound_unuploaded_artifacts(self):
        cases = []
        x = release(); x['assets'].pop(); cases.append(x)
        x = release(); x['assets'].append(x['assets'][0]); cases.append(x)
        x = release(); x['assets'][0]['browser_download_url'] += '?token=synthetic'; cases.append(x)
        x = release(); x['assets'][0]['state'] = 'new'; cases.append(x)
        x = release(); x['assets'][0]['digest'] = 'sha1:' + '0'*40; cases.append(x)
        for x in cases:
            with self.assertRaises(m.CheckError): m.release(x)

    def test_strict_version_draft_date_schema_and_duplicate_keys(self):
        for tag in ('v26.11.9-rc1', 'v26.11.9suffix', '26.11.9', 'v026.11.9', 'v26.11', 'v26.11.9.0'):
            with self.assertRaises(m.CheckError): m.release(release(tag))
        for key, bad in [('draft', True), ('prerelease', 0), ('published_at', '2026-99-99T00:00:00Z'), ('assets', {})]:
            x = release(); x[key] = bad
            with self.assertRaises(m.CheckError): m.release(x)
        with self.assertRaises(m.CheckError): m.decode(b'{"draft":true,"draft":false}')

    def test_pinned_digest_and_tag_mismatch_are_unverified(self):
        for x in (release('v26.12.1'), release()):
            if x['tag_name'] == 'v26.11.9': x['assets'][0]['digest'] = 'sha256:' + '0'*64
            self.bodies[m.API + '/tags/v26.11.9'] = x
            self.assertEqual(self.report()['checks'][0]['status'], 'unverified')

    def test_current_pin_consistency_on_all_api_endpoints(self):
        for url in (m.API + '/latest', m.API + '?per_page=20&page=1'):
            for preview in (True, False):
                x = release(preview=preview)
                if not preview: x['assets'][0]['digest'] = 'sha256:' + '0'*64
                self.bodies[url] = [x] if '?' in url else x
                r = self.report()
                check = next(c for c in r['checks'] if c['source_url'] == url)
                self.assertEqual(check['status'], 'unverified')

    def test_unknown_error_is_never_unchanged_and_raw_text_never_copied(self):
        self.bodies[m.API + '/latest'] = b'{"body":"private-operator-sentinel"}'
        r = self.report()
        self.assertEqual(r['status'], 'unverified')
        self.assertNotIn(b'private-operator-sentinel', m.public_bytes(r))
        self.bodies[m.API + '/latest'] = m.CheckError('rate_limited')
        self.assertEqual(self.report()['checks'][1]['reason'], 'rate_limited')

    def test_recent_window_duplicate_and_empty_fail_closed(self):
        for x in ([], [release(), release()], {}, [release()]*21):
            self.bodies[m.API + '?per_page=20&page=1'] = x
            self.assertEqual(self.report()['checks'][2]['status'], 'unverified')

    def test_invalid_cli_never_echoes_untrusted_arguments(self):
        r = subprocess.run([sys.executable, str(ENTRY), '--model', 'private-operator-sentinel'], capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn(b'private-operator-sentinel', r.stdout + r.stderr)
        self.assertIn(b'arguments_invalid', r.stderr)

    def test_output_never_writes_opt_even_when_caller_has_permissions(self):
        with mock.patch.object(m, 'baseline') as baseline, mock.patch.object(m.os, 'open') as opening:
            with mock.patch('sys.stdout'):
                self.assertEqual(m.main(['--output', '/opt/upstream-report.json']), 2)
            baseline.assert_not_called()
            opening.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / 'alias'
            link.symlink_to('/opt', target_is_directory=True)
            with mock.patch.object(m, 'baseline') as baseline, mock.patch('sys.stdout'):
                self.assertEqual(m.main(['--output', str(link / 'report.json')]), 2)
                baseline.assert_not_called()

    def test_output_ancestor_retarget_cannot_redirect_exclusive_write(self):
        report = self.report()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            parent = root / 'parent'; parent.mkdir()
            saved = root / 'pinned-parent'
            opening = m.os.open
            def moved(*args):
                parent.rename(saved)
                parent.symlink_to('/opt', target_is_directory=True)
                return report
            def checked_open(path, flags, *args, **kwargs):
                if flags & os.O_WRONLY:
                    # Deny any unsafe attempted route before it could touch /opt.
                    self.assertEqual(path, 'report.json')
                    self.assertIn('dir_fd', kwargs)
                    self.assertEqual(os.fstat(kwargs['dir_fd']).st_ino, saved.stat().st_ino)
                return opening(path, flags, *args, **kwargs)
            with mock.patch.object(m, 'baseline', return_value=('0'*40,self.ledger,self.pin,self.pin_raw)), \
                 mock.patch.object(m, 'sources', return_value=[]), mock.patch.object(m, 'revalidate'), \
                 mock.patch.object(m, 'run', side_effect=moved), mock.patch.object(m.os, 'open', side_effect=checked_open), \
                 mock.patch.object(m.os, 'supports_dir_fd', {m.os.open}):
                self.assertEqual(m.main(['--output',str(parent / 'report.json')]), 0)
            output = saved / 'report.json'
            self.assertEqual(json.loads(output.read_bytes())['status'], 'unchanged')
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertTrue(parent.is_symlink())

    def test_final_baseline_drift_never_writes_unchanged_report(self):
        report = self.report()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp).resolve() / 'report.json'
            captured = io.StringIO()
            with mock.patch.object(m, 'baseline', return_value=('0'*40,self.ledger,self.pin,self.pin_raw)), \
                 mock.patch.object(m, 'sources', return_value=[]), mock.patch.object(m, 'run', return_value=report), \
                 mock.patch.object(m, 'revalidate', side_effect=m.CheckError('baseline_changed')), \
                 mock.patch('sys.stdout', captured):
                self.assertEqual(m.main(['--output',str(output)]), 2)
            self.assertFalse(output.exists())
            failure = json.loads(captured.getvalue())
            self.assertEqual(failure['status'], 'unverified')
            self.assertEqual(failure['reason'], 'baseline_changed')

    def test_canonical_baseline_and_final_head_source_ledger_pin_checks(self):
        ledger_raw = json.dumps(self.ledger).encode()
        def blob(root, revision, location, *bounds):
            return ledger_raw if location.startswith('hardware/') else self.pin_raw
        with mock.patch.object(m.subprocess, 'check_output', return_value=b'0'*40+b'\n'), \
             mock.patch.object(m.subprocess, 'run', return_value=SimpleNamespace(returncode=0)), \
             mock.patch.object(m.firmware, 'repository_blob', side_effect=blob), \
             mock.patch.object(m.firmware, 'load', side_effect=AssertionError('mutable ledger read')), \
             mock.patch.object(m.firmware, 'verify_repository'):
            rev, ledger, pin, raw = m.baseline()
            self.assertEqual(ledger, self.ledger)
            m.revalidate(rev, ledger, raw)
            with mock.patch.object(m.subprocess, 'check_output', return_value=b'1'*40+b'\n'):
                with self.assertRaisesRegex(m.CheckError,'baseline_changed'): m.revalidate(rev,ledger,raw)
            with mock.patch.object(m.subprocess, 'run', return_value=SimpleNamespace(returncode=1)):
                with self.assertRaisesRegex(m.CheckError,'baseline_changed'): m.revalidate(rev,ledger,raw)
            changed = copy.deepcopy(ledger); changed['as_of']='2026-12-02'
            with self.assertRaisesRegex(m.CheckError,'baseline_changed'): m.revalidate(rev,changed,raw)
            with self.assertRaisesRegex(m.CheckError,'baseline_changed'): m.revalidate(rev,ledger,raw+b' ')
            with mock.patch.object(m.subprocess, 'check_output', side_effect=[b'0'*40+b'\n',b'1'*40+b'\n']):
                with self.assertRaisesRegex(m.CheckError,'baseline_changed'): m.revalidate(rev,ledger,raw)

    def test_observed_main_decoration_context_is_narrow(self):
        source = next(s for s in self.ledger['sources'] if s['id']=='NC-3812-main-notes')
        raw = (ROOT / 'tests/fixtures/upstream/notes-main-sections.html').read_bytes()
        result = m.firmware_delta(source,raw)
        self.assertEqual(result['status'],'candidate_for_review')
        self.assertFalse(result['current_heading_changed'])
        self.assertEqual(result['observed_count'],9)
        self.assertEqual({r['display_version'] for r in result['added']},{'5.1.4','5.1.3','5.1.1'})
        for before, after in ((b'Important',b'Important new release 5.2'),
                              (b'What',b'Unknown'), (b'NDMS 5.1.9',b'NDMS 5.1.99'),
                              (b'<h3>Important</h3>',b'<h3>NDMS 5.2 Novel 1</h3>'),
                              (b'<h3>Important</h3>',b'<h3>Important</h3><h3>Important</h3>')):
            with self.assertRaises((m.CheckError,m.firmware.EvidenceError)):
                m.firmware_delta(source,raw.replace(before,after))
        other=dict(source,models=['NC-1013'])
        with self.assertRaises((m.CheckError,m.firmware.EvidenceError)):
            m.firmware_delta(other,raw.replace(b'NC-3812',b'NC-1013'))

    def archive_source(self):
        return dict(kind='archive', sha256='0'*64, models=['NC-3812'], channel=None, location='https://osvault.netcraze.ru/NC-3812/5.02/',
                    facts=['NC-3812_preview_5.02.B.5.0-4.bin'])

    def test_firmware_unchanged_added_removed_and_no_build_label_join(self):
        s = self.archive_source()
        raw = b'<a href="/NC-3812/5.02/NC-3812_preview_5.02.B.5.0-4.bin">x</a>'
        self.assertEqual(m.firmware_delta(s, raw)['status'], 'unchanged')
        added = raw + b'<a href="/NC-3812/5.02/NC-3812_preview_5.02.B.6.0-0.bin">x</a>'
        d = m.firmware_delta(s, added)
        self.assertEqual(d['status'], 'candidate_for_review')
        self.assertIsNone(d['added'][0]['display_version'])
        self.assertEqual(d['added'][0]['exact_build'], '5.02.B.6.0-0')
        d = m.firmware_delta(s, raw.replace(b'5.0-4', b'6.0-0'))
        self.assertEqual(len(d['removed']), 1)
        for bad in (b'NC-9999', b'KN-3812'):
            with self.assertRaises(m.firmware.EvidenceError): m.firmware_delta(s, raw.replace(b'NC-3812', bad))
        with self.assertRaises(m.firmware.EvidenceError): m.firmware_delta(s, raw.replace(b'preview_', b'canary_'))

    def test_identical_body_with_reviewed_subset_is_unchanged_not_drift(self):
        raw = (ROOT / 'tests/fixtures/firmware/archive.html').read_bytes()
        s = self.archive_source()
        s['sha256'] = hashlib.sha256(raw).hexdigest()
        result = m.firmware_delta(s,raw)
        self.assertEqual(result['status'],'unchanged')
        self.assertTrue(result['source_bytes_unchanged'])
        self.assertEqual(result['comparison_scope'],'reviewed_metadata')
        self.assertEqual(result['baseline_reviewed_count'],1)
        self.assertEqual(result['matched_reviewed_count'],1)
        self.assertEqual(result['observed_count'],3)
        self.assertEqual(result['outside_reviewed_count'],2)
        self.assertEqual(result['added'],[])
        self.assertEqual(result['removed'],[])
        self.bodies[s['location']] = raw
        self.assertEqual(self.report([s])['checks'][-1]['status'],'unchanged')
        changed = m.firmware_delta(s,raw+b'<!-- changed page -->')
        self.assertEqual(changed['status'],'candidate_for_review')
        self.assertFalse(changed['source_bytes_unchanged'])
        self.assertEqual(len(changed['added']),2)
        self.assertEqual(changed['added_semantics'],'newly_observed_facts_not_publication_time')

    def test_identical_hash_never_bypasses_schema_or_reviewed_fact_contradiction(self):
        s = self.archive_source()
        raw = (ROOT / 'tests/fixtures/firmware/archive.html').read_bytes()
        bad = raw.replace(b'_draft_', b'_unrecognized_')
        s['sha256'] = hashlib.sha256(bad).hexdigest()
        with self.assertRaises(m.firmware.EvidenceError): m.firmware_delta(s,bad)
        s['sha256'] = hashlib.sha256(raw).hexdigest()
        s['facts'].append('NC-3812_preview_5.02.C.0.0-2.bin')
        with self.assertRaisesRegex(m.CheckError,'baseline_coverage_mismatch'): m.firmware_delta(s,raw)

    def test_notes_heading_date_removal_and_unknown_schema_stay_reviewed(self):
        raw = (ROOT / 'tests/fixtures/firmware/notes-main.html').read_bytes()
        s = dict(kind='release_notes', models=['NC-1013'], channel='main',
                 facts=[['5.1.10','2026-11-20'],['5.1 Beta 4',None]],sha256=hashlib.sha256(raw).hexdigest())
        self.assertEqual(m.firmware_delta(s,raw)['status'],'unchanged')
        for before,after in ((b'5.1.10',b'5.1.11'),(b'20/11/2026',b'21/11/2026'),
                             (b'<h3>NDMS 5.1 Beta 4</h3>',b'')):
            delta=m.firmware_delta(s,raw.replace(before,after))
            self.assertEqual(delta['status'],'candidate_for_review')
            self.assertTrue(delta['removed'])
        changed_heading=raw.replace(b'5.1.10',b'5.1.11')
        inconsistent=dict(s,sha256=hashlib.sha256(changed_heading).hexdigest())
        with self.assertRaisesRegex(m.CheckError,'baseline_coverage_mismatch'):
            m.firmware_delta(inconsistent,changed_heading)
        bad=raw.replace(b'5.1.10',b'5.2 Novel 1')
        with self.assertRaises(m.firmware.EvidenceError): m.firmware_delta(s,bad)

    def test_changed_preview_dev_labels_and_builds_remain_separate_candidates(self):
        for channel in ('preview','dev'):
            source=next(s for s in self.ledger['sources'] if s['id']=='NC-3812-'+channel+'-notes')
            label={'preview':'Preview','dev':'Development'}[channel]
            text='<h3>NDMS release notes for Netcraze Hopper SE (NC-3812) in the '+label+' Channel</h3>'
            for version,date in [['5.2.0','2026-12-02']]+source['facts']:
                text+='<h3>NDMS '+version+'</h3>'
                if date: text+='<span class="date">'+dt.date.fromisoformat(date).strftime('%d/%m/%Y')+'</span>'
            delta=m.firmware_delta(source,text.encode())
            self.assertEqual(delta['status'],'candidate_for_review')
            self.assertTrue(delta['current_heading_changed'])
            self.assertEqual([x['display_version'] for x in delta['added']],['5.2.0'])
            self.assertIsNone(delta['added'][0]['exact_build'])
        raw=(ROOT / 'tests/fixtures/firmware/archive.html').read_bytes()
        s=self.archive_source()
        s['facts']=[r['filename'] for r in m.firmware.parse_archive(raw.decode(),'NC-3812','5.02')]
        s['sha256']=hashlib.sha256(raw).hexdigest()
        changed=raw+b'<a href="/NC-3812/5.02/NC-3812_preview_5.02.C.0.0-2.bin">x</a><a href="/NC-3812/5.02/NC-3812_draft_5.02.C.0.0-2.bin">x</a>'
        delta=m.firmware_delta(s,changed)
        self.assertEqual(delta['status'],'candidate_for_review')
        self.assertEqual({x['channel'] for x in delta['added']},{'preview','dev'})
        self.assertEqual({x['exact_build'] for x in delta['added']},{'5.02.C.0.0-2'})
        self.assertTrue(all(x['display_version'] is None for x in delta['added']))

    def test_notes_unknown_headings_and_wrong_model_channel_fail_closed(self):
        s = dict(kind='release_notes', sha256='0'*64, models=['NC-1013'], channel='main', facts=[['5.1.10','2026-11-20'], ['5.1 Beta 4', None]])
        raw = (ROOT / 'tests/fixtures/firmware/notes-main.html').read_bytes()
        self.assertEqual(m.firmware_delta(s, raw)['status'], 'unchanged')
        for old, new in ((b'NDMS</span>&nbsp;5.1.10',b'NDMS</span>&nbsp;5.1 Novel 1'),
                         (b'NC-1013', b'NC-3812'), (b'Main Channel', b'Preview Channel'),
                         (b'NDMS</span>&nbsp;5.1.10', b'NetcrazeOS</span>&nbsp;5.2'),
                         (b'</h3><p>', b'</h3><h3>Firmware 5.2</h3><p>'),
                         (b'Main Channel', b'Main Channel and Development Channel')):
            with self.assertRaises((m.CheckError, m.firmware.EvidenceError)): m.firmware_delta(s, raw.replace(old,new))

    def test_sources_come_only_from_dated_ledger(self):
        all_sources = m.sources(self.ledger)
        self.assertGreater(len(all_sources), 45)
        self.assertLess(len(all_sources) + 3, m.MAX_REQUESTS)
        self.assertTrue(all(s['models'] == ['NC-3812'] for s in m.sources(self.ledger, 'NC-3812')))
        with self.assertRaises(m.CheckError): m.sources(self.ledger, 'KN-3812')
        ledger = copy.deepcopy(self.ledger)
        next(s for s in ledger['sources'] if s['kind'] == 'archive')['location'] = 'https://osvault.netcraze.ru/private?token=synthetic'
        with self.assertRaises(m.CheckError): m.sources(ledger)

    def test_fresh_process_cli_fixture_report_no_product_test_transport(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp).resolve() / 'report.json'
            code = """
import importlib.util,json,sys
from pathlib import Path
s=importlib.util.spec_from_file_location('u',sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
p=(m.ROOT/'manifests/xray-artifacts.json').read_bytes(); ledger=m.firmware.load()
m.baseline=lambda: ('0'*40,ledger,json.loads(p),p)
m.revalidate=lambda *args: None
m.sources=lambda *args: []
r=json.loads(Path(sys.argv[2]).read_bytes())
class F:
 def __init__(self,*a): self.requests=0
 def get(self,url):
  self.requests+=1
  return json.dumps([r] if '?' in url else r).encode()
m.Fetcher=F
raise SystemExit(m.main(['--output',sys.argv[3]]))
"""
            result = subprocess.run([sys.executable, '-c', code, str(ENTRY), str(FIX), str(output)], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(output.read_bytes())['status'], 'unchanged')
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            result = subprocess.run([sys.executable, '-c', code, str(ENTRY), str(FIX), str(output)], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(str(output).encode(), result.stdout + result.stderr)


class TransportTests(unittest.TestCase):
    def fetch(self, response, **kwargs):
        requests = []
        f = m.Fetcher([m.API + '/latest'], resolver=resolver,
                      connection_factory=factory_for([response], requests), **kwargs)
        return f, requests

    def test_exact_https_get_without_auth_and_closes(self):
        response = Response(body=b'{}', headers={'Content-Length':'2'})
        f, calls = self.fetch(response)
        self.assertEqual(f.get(m.API + '/latest'), b'{}')
        self.assertTrue(response.closed)
        self.assertEqual(calls[0][0], 'GET')
        self.assertNotIn('Authorization', calls[0][2])
        self.assertEqual(f.requests, 1)

    def test_http_rate_limits_redirects_encoding_framing_truncation(self):
        for status, headers, reason in [(404,{},'http_error'), (429,{},'rate_limited'),(403,{},'rate_limited'),
            (302,{'Location':'http://127.0.0.1/secret'},'http_error'),(200,{'Content-Length':'99'},'body_truncated'),
            (200,{'Content-Length':str(m.MAX_BODY+1)},'body_too_large'),(200,{'Content-Encoding':'gzip'},'response_encoding'),
            (200,{'Content-Length':'2','Transfer-Encoding':'chunked'},'response_framing')]:
            f, calls = self.fetch(Response(status=status,body=b'{}',headers=headers))
            with self.assertRaisesRegex(m.CheckError, reason): f.get(m.API + '/latest')
            self.assertEqual(len(calls), 1)

    def test_destination_dns_tls_and_request_deadline_bounds(self):
        f, calls = self.fetch(Response())
        for url in ('http://api.github.com/repos/XTLS/Xray-core/releases/latest', 'https://127.0.0.1/', m.API + '/latest?token=synthetic'):
            with self.assertRaisesRegex(m.CheckError, 'destination_rejected'): f.get(url)
        self.assertEqual(calls, [])
        f.resolver = lambda *a, **k: ['127.0.0.1']
        with self.assertRaisesRegex(m.CheckError, 'destination_rejected'): f.get(m.API + '/latest')
        f.resolver = resolver
        f.factory = mock.Mock(side_effect=RuntimeError('private-sentinel'))
        with self.assertRaisesRegex(m.CheckError, 'tls_error'): f.get(m.API + '/latest')
        self.assertEqual(f.factory.call_count, 1)
        f.requests = m.MAX_REQUESTS
        with self.assertRaisesRegex(m.CheckError, 'budget_exhausted'): f.get(m.API + '/latest')
        f.requests = 0; f.total = m.MAX_TOTAL
        with self.assertRaisesRegex(m.CheckError, 'budget_exhausted'): f.get(m.API + '/latest')
        f.total = 0; f.deadline = 0
        with self.assertRaisesRegex(m.CheckError, 'budget_exhausted'): f.get(m.API + '/latest')

    def test_oversize_body_and_dns_error_are_sanitized(self):
        f, _ = self.fetch(Response(body=b'x'*16))
        with mock.patch.object(m, 'MAX_BODY', 8):
            with self.assertRaisesRegex(m.CheckError, 'network_unverified'): f.get(m.API + '/latest')
        f.resolver = mock.Mock(side_effect=RuntimeError('private-sentinel'))
        with self.assertRaisesRegex(m.CheckError, '^network_unverified$'): f.get(m.API + '/latest')


class DeliveryTests(unittest.TestCase):
    def test_maintenance_files_excluded_from_runtime_and_portable_gui(self):
        import routerkit_package_schema as package
        s = importlib.util.spec_from_file_location('desktop_packaging', ROOT / 'desktop/packaging/build.py')
        build = importlib.util.module_from_spec(s); s.loader.exec_module(build)
        names = ['tools/maintenance/upstream_check.py', '.github/workflows/upstream-check.yml',
                 'tests/test_upstream_check.py', 'tests/fixtures/upstream/xray-release.json',
                 'docs/upstream-check.md', 'docs/upstream-check.ru.md', 'tests/fixtures/upstream/notes-main-sections.html']
        for name in names:
            self.assertFalse(package.allowed_content(name), name)
            self.assertFalse(build.allowed(name), name)
        import routerkit_package as builder
        with tempfile.TemporaryDirectory() as tmp:
            metadata = builder.build(ROOT, tmp, version='1.0.0', sequence=1, expires=2100000000,
                source_commit='0'*40,
                package_url='https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/test-only/routerkit.tar')
            with tarfile.open(Path(tmp) / 'routerkit.tar') as archive:
                payload_names = set(archive.getnames())
            self.assertTrue(builder.REQUIRED <= payload_names)
            self.assertEqual(set(metadata['files']), payload_names)
            self.assertFalse(payload_names.intersection(names))
            self.assertFalse(any(n.startswith(('tools/', 'tests/')) for n in payload_names))

    def test_manual_workflow_has_no_polling_secrets_or_mutation_permissions(self):
        text = (ROOT / '.github/workflows/upstream-check.yml').read_text()
        self.assertIn('workflow_dispatch:', text)
        for forbidden in ('schedule:', 'push:', 'pull_request:', 'secrets.', 'contents: write', 'inputs.'):
            self.assertNotIn(forbidden, text)
        self.assertIn('contents: read', text)
        self.assertIn('check_public_data.py', text)
        self.assertIn('content_findings', text)


if __name__ == '__main__':
    unittest.main()
