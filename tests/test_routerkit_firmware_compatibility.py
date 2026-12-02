"""Evidence binding and source extraction tests, never firmware-labelled runtime tests."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import routerkit_firmware_compatibility as f

FIXTURES = ROOT / 'tests/fixtures/firmware'


class FirmwareEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = f.load()

    def fresh(self):
        return copy.deepcopy(self.ledger)

    def hardware_shape(self):
        data = self.fresh()
        record = dict(model='NC-3812', channel='main', display_version='5.1.10', exact_build='5.01.C.10.0-0',
                      routerkit_revision=data['routerkit_revision'], xray_version=data['xray']['version'],
                      xray_archive_sha256=data['xray']['archive_sha256'], observed_at=data['as_of'],
                      source='synthetic-hardware-shape', operations=['bootstrap_install'],
                      limitations=['In-memory schema test only; no real hardware evidence'])
        source = dict(id=record['source'], kind='hardware_record', location='docs/hardware/synthetic-example.md',
                      revision=data['routerkit_revision'], retrieved_at=data['as_of'], sha256='0'*64,
                      models=['NC-3812'], channel='main', facts={k:v for k,v in record.items() if k!='source'})
        data['hardware'].append(record)
        data['sources'].append(source)
        return data, record, source

    def query(self, **changes):
        args = dict(model='NC-3812', channel='main', display_version='5.1.10',
                    exact_build='5.01.C.10.0-0', revision=self.ledger['routerkit_revision'],
                    operation='bootstrap_install')
        args.update(changes)
        return f.query(self.ledger, **args)

    def test_current_catalog_inventoried_before_exclusions(self):
        self.assertEqual(len(self.ledger['models']), 40)
        candidates = {x['model'] for x in self.ledger['models'] if x['classification'] == 'source_reviewed_candidate'}
        self.assertEqual(candidates, {'NC-1012','NC-1013','NC-1812','NC-2312','NC-3611','NC-3811','NC-3812','NC-4110','NC-4210'})
        self.assertEqual(self.ledger['hardware'], [])

    def test_source_candidate_never_claims_current_hardware_or_authorization(self):
        result = self.query()
        self.assertEqual(result['status'], 'source_reviewed_candidate')
        self.assertEqual(result['hardware'], 'needs_canary')
        self.assertIs(result['write_authorized'], False)

    def test_unknown_tuple_does_not_match_a_prefix_sibling_channel_or_revision(self):
        for changed in ({'model':'NC-9999'}, {'display_version':'5.1.100'},
                        {'exact_build':'5.01.C.10.0-1'}, {'channel':'preview'},
                        {'revision':'0'*40}):
            with self.subTest(changed=changed):
                self.assertEqual(self.query(**changed)['status'], 'unknown_needs_review')
        for invalid in ('5.1.10suffix', '5.1.10 ', '>=5.1.5', '5.' + '1'*5000):
            with self.assertRaises(f.EvidenceError): self.query(display_version=invalid)
        with self.assertRaises(f.EvidenceError): self.query(model='KN-3812')

    def test_excluded_isa_and_no_usb_cannot_become_firmware_candidates(self):
        for model in ('NC-1913', 'NC-4310', 'NAP-730', 'NS-1005M'):
            self.assertEqual(self.query(model=model)['status'], 'excluded_by_prerequisites')
        result = self.query(channel='lts-4.3', display_version='4.3.10', exact_build='4.03.C.10.0-1')
        self.assertEqual(result['status'], 'unsupported_firmware_scope')

    def test_native_and_remote_implementation_gates_are_explicit(self):
        native = self.query(operation='native_policy')
        self.assertEqual(native['native_contract'], 'unsupported_exact_contract_needs_review')
        old = self.query(operation='native_policy', display_version='5.1.5', exact_build='5.01.C.5.0-0')
        self.assertEqual(old['native_contract'], 'nc3812-netcrazeos-5.1.5')
        self.assertEqual(old['hardware'], 'needs_canary')
        self.assertIn('hardware-20260909', old['historical_context'])
        self.assertEqual(self.query(operation='panel_remote')['status'], 'unsupported_capability_handoff')

    def test_new_native_syntax_contract_does_not_promote_dated_hardware_ledger(self):
        import routerkit_netcraze_live as native
        self.assertIn('nc3812-netcrazeos-5.1.8', native.SUPPORTED_CONTRACTS)
        self.assertEqual(self.ledger['routerkit_revision'], '137b4a80acfab48b7ce9687633980ef14f15f96f')
        identity = dict(model='NC-3812', channel='main', display_version='5.1.8',
                        exact_build='5.01.C.8.0-2', revision=self.ledger['routerkit_revision'])
        packet = f.packet(self.ledger, identity)
        self.assertEqual(self.ledger['hardware'], [])
        for row in packet['matrix']:
            self.assertNotEqual(row['hardware'], 'currently_hardware_validated')
            self.assertFalse(row['write_authorized'])
        native_row = next(r for r in packet['matrix'] if r['operation'] == 'native_policy')
        self.assertEqual(native_row['native_contract'], 'unsupported_exact_contract_needs_review')
        for changed in ({'channel': 'preview'}, {'model': 'NC-3811'}, {'display_version': '5.1.80'},
                        {'exact_build': '5.01.C.8.0-3'}, {'revision': '0' * 40}):
            row = self.query(operation='native_policy', **{**identity, **changed})
            self.assertNotEqual(row['hardware'], 'currently_hardware_validated')
            self.assertFalse(row['write_authorized'])

    def test_every_operation_honors_a_capability_handoff(self):
        data = self.fresh()
        next(o for o in data['operations'] if o['operation'] == 'bootstrap_install')['implementation_gate'] = 'capability_handoff'
        result = f.query(data, model='NC-3812', channel='main', display_version='5.1.10',
                         exact_build='5.01.C.10.0-0', revision=data['routerkit_revision'], operation='bootstrap_install')
        self.assertEqual(result['status'], 'unsupported_capability_handoff')
        self.assertFalse(result['write_authorized'])

    def test_lower_firmware_bound_does_not_depend_on_a_channel_label(self):
        for channel in ('main', 'preview', 'dev', 'lts-4.3'):
            result = self.query(channel=channel, display_version='4.3.10', exact_build='4.03.C.10.0-1')
            self.assertEqual(result['status'], 'unsupported_firmware_scope')
        self.assertEqual(self.query(display_version='5.1.4', exact_build='5.01.C.4.0-0')['status'],
                         'unsupported_firmware_scope')

    def test_cli_rejects_changed_pinned_repository_hash(self):
        data = self.fresh()
        next(s for s in data['sources'] if s['id'] == 'contract-bootstrap_install')['sha256'] = '0' * 64
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ledger.json'
            path.write_text(json.dumps(data))
            result = subprocess.run([sys.executable, str(ROOT/'scripts/routerkit_firmware_compatibility.py'),
                                     '--manifest', str(path), 'validate'], capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(b'f04ec', result.stderr)

    def test_notes_cannot_supply_build_and_archive_cannot_invent_display(self):
        data = self.fresh(); data['releases'][0]['exact_build'] = '5.01.C.10.0-0'
        with self.assertRaises(f.EvidenceError): f.validate(data)
        data = self.fresh()
        row = next(x for x in data['archives'] if x['display_version'] is None)
        row['display_version'] = '5.2 Beta 5'
        with self.assertRaises(f.EvidenceError): f.validate(data)
        result = self.query(channel='preview', display_version='5.2 Beta 5', exact_build='5.02.B.5.0-4')
        self.assertEqual(result['status'], 'unknown_needs_review')

    def test_cross_model_channel_and_source_kind_binding_is_strict(self):
        for mutate in ('model', 'channel', 'kind'):
            data = self.fresh(); row = data['releases'][0]
            if mutate == 'model': row['model'] = 'NC-3811'
            elif mutate == 'channel': row['channel'] = 'preview'
            else: next(x for x in data['sources'] if x['id'] == row['source'])['kind'] = 'product'
            with self.subTest(mutate=mutate), self.assertRaises(f.EvidenceError): f.validate(data)

    def test_source_fact_binding_and_coverage_reject_independent_edits(self):
        for mutation in ('version', 'remove', 'current', 'filename', 'architecture', 'storage'):
            data = self.fresh()
            if mutation == 'version': data['releases'][0]['display_version'] = '5.1.100'
            elif mutation == 'remove': data['archives'].pop()
            elif mutation == 'current': data['releases'][0]['current'] = False
            elif mutation == 'filename': data['archives'][0]['exact_build'] = '4.03.C.10.0-9'
            elif mutation == 'architecture': next(x for x in data['models'] if x['model']=='NC-1913')['architecture'] = 'aarch64'
            else: next(x for x in data['models'] if x['model']=='NC-4310')['usb_storage'] = True
            with self.subTest(mutation=mutation), self.assertRaises(f.EvidenceError): f.validate(data)

    def test_synthetic_and_historical_evidence_cannot_promote_hardware(self):
        data = self.fresh(); data['synthetic'][0]['firmware_scope'] = ['5.1.10']
        with self.assertRaises(f.EvidenceError): f.validate(data)
        data = self.fresh(); historical = copy.deepcopy(data['historical'][0])
        historical.update(channel='main', routerkit_revision=data['routerkit_revision'], xray_version=data['xray']['version'],
                          xray_archive_sha256=data['xray']['archive_sha256'])
        data['hardware'].append(historical)
        with self.assertRaises(f.EvidenceError): f.validate(data)
        data = self.fresh(); data['hardware'].append(dict(historical, source=data['synthetic'][0]['source']))
        with self.assertRaises(f.EvidenceError): f.validate(data)

    def test_unknown_fields_duplicate_keys_and_access_bearing_source_rejected(self):
        data = self.fresh(); data['support_all_newer'] = True
        with self.assertRaises(f.EvidenceError): f.validate(data)
        data = self.fresh(); data['sources'][0]['location'] += '?token=synthetic'
        with self.assertRaises(f.EvidenceError): f.validate(data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'duplicate.json';path.write_text('{"schema":1,"schema":2}')
            with self.assertRaises(f.EvidenceError): f.load(path)

    def test_current_hardware_requires_eligible_model_and_exact_source_facts(self):
        data, record, source = self.hardware_shape()
        f.validate(data)
        identity=dict(model='NC-3812',channel='main',display_version='5.1.10',exact_build='5.01.C.10.0-0',
                      revision=data['routerkit_revision'],operation='bootstrap_install')
        self.assertEqual(f.query(data,**identity)['hardware'],'currently_hardware_validated')
        record['exact_build']='5.01.C.10.0-1'
        with self.assertRaises(f.EvidenceError):f.validate(data)
        record['exact_build']='5.01.C.10.0-0';record['model']='NC-1913';source['models']=['NC-1913']
        source['facts']={k:v for k,v in record.items() if k!='source'}
        with self.assertRaises(f.EvidenceError):f.validate(data)

    def test_hardware_cannot_override_pin_floor_or_implementation_gates(self):
        for field, value in (('xray_archive_sha256', '0'*64),
                             ('display_version', '5.1.4'), ('channel', 'lts-4.3'),
                             ('operations', ['panel_remote']), ('operations', ['native_policy'])):
            data, record, source = self.hardware_shape()
            record[field] = value
            source['channel'] = record['channel']
            source['facts'] = {k:v for k,v in record.items() if k!='source'}
            with self.subTest(field=field, value=value), self.assertRaises(f.EvidenceError):
                f.validate(data)
        data, record, source = self.hardware_shape()
        next(o for o in data['operations'] if o['operation'] == 'bootstrap_install')['implementation_gate'] = 'capability_handoff'
        with self.assertRaises(f.EvidenceError):
            f.validate(data)

    def test_shape_only_hardware_without_a_real_pinned_report_is_not_cli_evidence(self):
        data, _, _ = self.hardware_shape()
        f.validate(data)  # Pure schema validation does not attest a hardware event.
        with self.assertRaises(f.EvidenceError):
            f.verify_repository(data)

    def test_repository_proof_uses_pinned_history_and_checks_the_xray_archive(self):
        f.verify_repository(self.ledger)
        data = self.fresh()
        data['xray']['archive_sha256'] = '0'*64
        f.validate(data)
        with self.assertRaises(f.EvidenceError):
            f.verify_repository(data)
        data = self.fresh()
        source = next(s for s in data['sources'] if s['kind'] == 'historical_record')
        source['revision'] = '81a62d9c5c429d2bca64b8d9a506120e51a8401e'
        f.validate(data)
        f.verify_repository(data)  # Evidence publication can follow the tested runtime.
        source = next(s for s in data['sources'] if s['kind'] == 'source_contract')
        source['revision'] = '0'*40
        with self.assertRaises(f.EvidenceError):
            f.validate(data)

    def test_packet_is_offline_nonexecuting_and_does_not_auto_enroll_native_or_cloud(self):
        identity = dict(model='NC-3812', channel='main', display_version='5.1.10', exact_build='5.01.C.10.0-0', revision=self.ledger['routerkit_revision'])
        result = f.packet(self.ledger, identity)
        self.assertEqual(len(result['matrix']), len(f.OPS))
        self.assertEqual(len(result['steps']), len(f.OPS))
        self.assertTrue(all(x['write_authorized'] is False for x in result['matrix']))
        self.assertIn('No router', result['authorization'])
        self.assertEqual(result['evidence']['xray'], self.ledger['xray'])
        self.assertTrue(result['matches_reviewed_revision'])
        identity['revision'] = '0'*40
        self.assertFalse(f.packet(self.ledger, identity)['matches_reviewed_revision'])

    def test_cli_returns_handoff_for_unvalidated_query_and_zero_for_packet(self):
        args = ['--model','NC-3812','--channel','main','--display-version','5.1.10','--exact-build','5.01.C.10.0-0','--routerkit-revision',self.ledger['routerkit_revision']]
        query = subprocess.run([sys.executable,str(ROOT/'scripts/routerkit_firmware_compatibility.py'),'query',*args,'--operation','bootstrap_install'],capture_output=True)
        self.assertEqual(query.returncode,4)
        self.assertEqual(json.loads(query.stdout)['hardware'],'needs_canary')
        packet = subprocess.run([sys.executable,str(ROOT/'scripts/routerkit_firmware_compatibility.py'),'packet',*args],capture_output=True)
        self.assertEqual(packet.returncode,0,packet.stderr)
        self.assertEqual(json.loads(packet.stdout)['identity']['model'],'NC-3812')


class VendorExtractionTests(unittest.TestCase):
    def test_unknown_release_heading_cannot_silently_keep_an_older_current_version(self):
        text = (FIXTURES/'notes-main.html').read_text()
        for heading in ('NDMS 6.0 Nightly 1', 'NDMS: 6.0', 'NDMS'):
            changed = text.replace('<h3><span>NDMS</span>', '<h3>' + heading + '</h3><h3><span>NDMS</span>')
            with self.subTest(heading=heading), self.assertRaises(f.EvidenceError):
                f.parse_notes(changed, 'NC-1013', 'main')

    def test_notes_preserve_unknown_build_and_undated_tail_without_guessing(self):
        rows = f.parse_notes((FIXTURES/'notes-main.html').read_text(),'NC-1013','main')
        self.assertEqual(rows[0]['released_at'],'2026-11-20')
        self.assertEqual(rows[0]['display_version'],'5.1.10')
        self.assertIsNone(rows[0]['exact_build'])
        self.assertIsNone(rows[1]['released_at'])
        for model,channel in [('NC-1012','main'),('NC-1013','preview')]:
            with self.assertRaises(f.EvidenceError):f.parse_notes((FIXTURES/'notes-main.html').read_text(),model,channel)

    def test_archive_preserves_channels_alias_and_unknown_display(self):
        rows=f.parse_archive((FIXTURES/'archive.html').read_text(),'NC-3812','5.02')
        self.assertEqual([x['channel'] for x in rows],['dev','preview','preview'])
        self.assertEqual([x['display_version'] for x in rows],[None,None,'5.2'])
        self.assertEqual(rows[0]['exact_build'],'5.02.B.5.0-4')
        with self.assertRaises(f.EvidenceError):f.parse_archive((FIXTURES/'archive.html').read_text(),'NC-1012','5.02')
        with self.assertRaises(f.EvidenceError):f.parse_archive((FIXTURES/'archive.html').read_text(),'NC-3812','5.01')

    def test_unknown_filename_relative_traversal_channel_or_version_suffix_fails(self):
        for filename in ['NC-3812_latest_5.02.B.5.0-4.bin','NC-3812_preview_5.02.B.5.0-4-extra.bin','KN-3812_preview_5.02.B.5.0-4.bin','NC-3812_preview_5.02.B.5.0-4.bin?x=1']:
            with self.assertRaises(f.EvidenceError):f.parse_filename(filename,'NC-3812')
        text=(FIXTURES/'archive.html').read_text().replace('/NC-3812/5.02/','/NC-3812/5.02/../',1)
        with self.assertRaises(f.EvidenceError):f.parse_archive(text,'NC-3812','5.02')
        text=(FIXTURES/'archive.html').read_text().replace('.bin"','.bin?token=synthetic"',1)
        with self.assertRaises(f.EvidenceError):f.parse_archive(text,'NC-3812','5.02')


class RepositoryBlobTests(unittest.TestCase):
    def test_replace_refs_cannot_substitute_pinned_source_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL).strip()
            git('init', '-q')
            git('config', 'user.name', 'RouterKit Test')
            git('config', 'user.email', "noreply@github.com")
            path = root/'docs/report.md'
            path.parent.mkdir()
            path.write_bytes(b'original public source\n')
            git('add', 'docs/report.md'); git('commit', '-q', '-m', 'Original synthetic source')
            original = git('rev-parse', 'HEAD').decode()
            path.write_bytes(b'replacement public source\n')
            git('add', 'docs/report.md'); git('commit', '-q', '-m', 'Replacement synthetic source')
            replacement = git('rev-parse', 'HEAD').decode()
            git('replace', original, replacement)
            self.assertEqual(git('show', original+':docs/report.md'), b'replacement public source')
            self.assertEqual(f.repository_blob(root, original, 'docs/report.md'), b'original public source\n')


if __name__ == '__main__': unittest.main()
