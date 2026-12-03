#!/usr/bin/env python3
"""Manual official-source metadata drift check. No target access or mutation."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import routerkit_firmware_compatibility as firmware
import routerkit_profile_network as network
import check_public_data as privacy

API = 'https://api.github.com/repos/XTLS/Xray-core/releases'
RELEASES = 'https://github.com/XTLS/Xray-core/releases/'
ARCHIVE = 'Xray-linux-arm64-v8a.zip'
TAG = re.compile(r'v(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\Z')
MAX_BODY = 3 * 1024 * 1024
MAX_REQUESTS = 64
MAX_TOTAL = 96 * 1024 * 1024
RUN_SECONDS = 180
REQUEST_SECONDS = 8
SCHEMA = 'routerkit.upstream-drift.v1'


class CheckError(ValueError):
    """Only fixed code-owned reason markers may cross the reporting boundary."""


def need(ok, reason='schema_unknown'):
    if not ok:
        raise CheckError(reason)


def decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result)
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise CheckError('schema_unknown') from None


def version(tag):
    need(isinstance(tag, str) and TAG.fullmatch(tag) is not None)
    return tuple(int(v) for v in tag[1:].split('.'))


def release(value):
    """Select only validated public identities; never copy bodies/authors/errors."""
    need(isinstance(value, dict))
    tag = value.get('tag_name')
    version(tag)
    need(value.get('draft') is False and type(value.get('prerelease')) is bool)
    need(value.get('html_url') == RELEASES + 'tag/' + tag)
    published = value.get('published_at')
    need(isinstance(published, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', published) is not None)
    try:
        dt.datetime.strptime(published, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        raise CheckError('schema_unknown') from None
    assets = value.get('assets')
    need(isinstance(assets, list) and 0 < len(assets) < 256)
    names = [a.get('name') if isinstance(a, dict) else None for a in assets]
    need(all(isinstance(n, str) and len(n) <= 160 for n in names))
    need(len(names) == len(set(names)), 'artifact_ambiguous')
    chosen = []
    for name in (ARCHIVE, ARCHIVE + '.dgst'):
        need(names.count(name) == 1, 'artifact_missing')
        a = assets[names.index(name)]
        need(a.get('browser_download_url') == RELEASES + 'download/' + tag + '/' + name, 'artifact_identity')
        need(a.get('state') == 'uploaded' and type(a.get('size')) is int and 0 < a['size'] <= 128 * 1024 * 1024, 'artifact_identity')
        digest = a.get('digest')
        need(digest is None or isinstance(digest, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', digest) is not None, 'artifact_identity')
        chosen.append({'name': name, 'size': a['size'], 'metadata_sha256': digest[7:] if digest else None})
    return {'tag': tag, 'prerelease': value['prerelease'], 'published_at': published,
            'release_url': RELEASES + 'tag/' + tag, 'artifacts': chosen}


class Fetcher:
    """Fixed-source GET using shared pinned-peer DNS/TLS/address primitives.

    No proxies, credentials, cookies, retries, arbitrary destinations or redirects.
    The shared connection owns a hard deadline guard, including slow body reads.
    """
    def __init__(self, urls, *, resolver=network.resolve_addresses_bounded,
                 connection_factory=network._default_connection_factory, clock=time.monotonic):
        self.urls = frozenset(urls)
        self.resolver, self.factory, self.clock = resolver, connection_factory, clock
        self.deadline = clock() + RUN_SECONDS
        self.requests = self.total = 0

    def get(self, url):
        need(url in self.urls, 'destination_rejected')
        u = urlsplit(url)
        need(u.scheme == 'https' and u.netloc in {'api.github.com', 'support.netcraze.ru', 'osvault.netcraze.ru'}
             and not u.fragment and not u.username and not u.password, 'destination_rejected')
        need(self.requests < MAX_REQUESTS and self.total < MAX_TOTAL and self.clock() < self.deadline, 'budget_exhausted')
        self.requests += 1
        deadline = min(self.deadline, self.clock() + REQUEST_SECONDS)
        response = connection = guard = None
        try:
            v = network.validate_https_url(url)
            addresses = network.validate_address_set(self.resolver(v.hostname, 443,
                timeout=min(network.DNS_TIMEOUT, network._remaining(deadline, self.clock))))
            # One connection attempt: a failed TLS/address attempt never triggers a retry.
            response, connection, guard = network._request_one_hop(v, addresses[:1],
                connection_factory=self.factory, deadline=deadline, clock=self.clock)
            status = getattr(response, 'status', None)
            if status in (403, 429):
                raise CheckError('rate_limited')
            need(status == 200, 'http_error')  # includes all redirects; no Location is followed
            encoding = network._header(response, 'Content-Encoding')
            need(encoding is None or encoding.strip().lower() == 'identity', 'response_encoding')
            length = network._content_length(response)
            transfer = network._header(response, 'Transfer-Encoding')
            need(transfer is None or transfer.strip().lower() == 'chunked' and length is None, 'response_framing')
            limit = min(MAX_BODY, MAX_TOTAL - self.total)
            need(length is None or length <= limit, 'body_too_large')
            self.total += limit  # Reserve even if body acquisition fails after reading.
            raw = network._read_body_bounded(response, connection, maximum=limit, deadline=deadline, clock=self.clock)
            self.total -= limit - len(raw)
            need(length is None or len(raw) == length, 'body_truncated')
            return raw
        except CheckError:
            raise
        except network.DestinationPolicyError:
            raise CheckError('destination_rejected') from None
        except network.TlsConnectionError:
            raise CheckError('tls_error') from None
        except network.ProfileNetworkError:
            raise CheckError('network_unverified') from None
        except Exception:
            raise CheckError('network_unverified') from None
        finally:
            preserve = network._has_active_cancellation()
            for obj, method in ((guard, 'stop'), (response, 'close'), (connection, 'close')):
                if obj is not None:
                    network._best_effort_cleanup(getattr(obj, method), preserve_cancellation=preserve)


def baseline():
    revision = subprocess.check_output(['git', '--no-replace-objects', '-C', str(ROOT), 'rev-parse', 'HEAD'], stderr=subprocess.DEVNULL, timeout=10).decode().strip()
    need(firmware.COMMIT.fullmatch(revision) is not None, 'baseline_invalid')
    # Refuse tracked drift. Reports bind committed owners, pin and ledger bytes.
    need(subprocess.run(['git', '--no-replace-objects', '-C', str(ROOT), 'diff', '--quiet', 'HEAD', '--'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10).returncode == 0, 'baseline_dirty')
    ledger_raw = firmware.repository_blob(ROOT, revision, 'hardware/routerkit-firmware-compatibility.v1.json', 2 * 1024 * 1024)
    ledger = decode(ledger_raw)
    firmware.validate(ledger)
    firmware.verify_repository(ledger, ROOT)
    pin_raw = firmware.repository_blob(ROOT, revision, 'manifests/xray-artifacts.json', 16384)
    pin = decode(pin_raw)
    tag = pin['upstream']['release_tag']
    version(tag)
    need(pin['upstream']['repository'] == 'XTLS/Xray-core' and pin['upstream']['release_url'] == RELEASES + 'tag/' + tag, 'baseline_invalid')
    artifact = pin['artifacts']['linux-arm64']
    need(artifact['filename'] == ARCHIVE and artifact['download_url'] == RELEASES + 'download/' + tag + '/' + ARCHIVE, 'baseline_invalid')
    need(firmware.HASH.fullmatch(artifact['sha256']) is not None, 'baseline_invalid')
    return revision, ledger, pin, pin_raw


def revalidate(revision, ledger, pin_raw):
    """Bounded final check; no network, target execution or second evidence audit."""
    def head():
        return subprocess.check_output(['git', '--no-replace-objects', '-C', str(ROOT), 'rev-parse', 'HEAD'],
            stderr=subprocess.DEVNULL, timeout=10).decode().strip()
    need(head() == revision, 'baseline_changed')
    clean = subprocess.run(['git', '--no-replace-objects', '-C', str(ROOT), 'diff', '--quiet', revision, '--'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    need(clean.returncode == 0, 'baseline_changed')
    canonical_ledger = firmware.repository_blob(ROOT, revision, 'hardware/routerkit-firmware-compatibility.v1.json', 2 * 1024 * 1024)
    canonical_pin = firmware.repository_blob(ROOT, revision, 'manifests/xray-artifacts.json', 16384)
    need(decode(canonical_ledger) == ledger and canonical_pin == pin_raw and head() == revision, 'baseline_changed')


def output_parent(path):
    """Pin a no-symlink directory chain before networking; never resolve then reopen.

    Platforms without no-follow directory descriptors may use stdout only. Each
    next directory is opened relative to its pinned parent, so replacing an
    ancestor with a symlink cannot redirect the eventual exclusive create.
    """
    path = Path(os.path.abspath(path))
    need(path != Path('/opt') and Path('/opt') not in path.parents, 'output_rejected')
    need(os.open in os.supports_dir_fd and hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY'), 'output_platform_unsupported')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:-1]:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd, path.name
    except BaseException:
        os.close(fd)
        raise


def write_report(directory, name, raw):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
    fd = os.open(name, flags, 0o600, dir_fd=directory)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def sources(ledger, model=None):
    candidates = {m['model'] for m in ledger['models'] if m['classification'] == 'source_reviewed_candidate'}
    need(model is None or model in candidates, 'model_unknown')
    selected = [s for s in ledger['sources'] if s['kind'] in {'archive', 'release_notes'}
                and (model is None or s['models'] == [model])]
    need(0 < len(selected) <= 60, 'baseline_invalid')
    for s in selected:
        need(len(s['models']) == 1 and s['models'][0] in candidates, 'baseline_invalid')
        u = urlsplit(s['location'])
        pattern = (r'/[a-z0-9-]+/nc-[0-9]+/en/[0-9]+-latest-(?:main|preview|development)-release.html'
                   if s['kind'] == 'release_notes' else r'/' + s['models'][0] + r'/[0-9]+\.[0-9]{2}/')
        need(u.scheme == 'https' and u.netloc == ('support.netcraze.ru' if s['kind'] == 'release_notes' else 'osvault.netcraze.ru')
             and not u.query and not u.fragment and re.fullmatch(pattern, u.path) is not None, 'baseline_invalid')
    return selected


def firmware_delta(source, raw):
    model = source['models'][0]
    text = raw.decode('utf-8')
    if source['kind'] == 'archive':
        rows = firmware.parse_archive(text, model, urlsplit(source['location']).path.split('/')[-2])
        before = {tuple(sorted(firmware.parse_filename(n, model).items())) for n in source['facts']}
        after = {tuple(sorted({k: v for k, v in r.items() if k != 'filename'}.items())) for r in rows}
        need(len(after) == len(rows), 'identity_ambiguous')
        first_changed = False
    else:
        p = firmware.PublicHTML(); p.feed(text)
        rows = firmware.parse_notes(text, model, source['channel'])
        # No unrecognized heading may hide a newer release above known rows.
        channel = {'main': 'Main', 'preview': 'Preview', 'dev': 'Development'}[source['channel']]
        titles = [h for h, _ in p.headings if 'release notes for' in h]
        need(len(titles) == 1 and re.fullmatch(r'NDMS release notes for Netcraze [A-Za-z0-9 +.-]+ \('
             + re.escape(model) + r'\) in the ' + channel + r' Channel', titles[0]) is not None)
        headings = list(p.headings)
        # Exact decorative sections observed in NC-3812 Main on 2026-12-03.
        # Keep all other headings fail-closed; never treat them as release labels.
        if model == 'NC-3812' and source['channel'] == 'main':
            decorations = []
            for i, (heading, date_index) in enumerate(headings):
                if heading == 'What’s new?':
                    need(i == 1 and date_index == 0 and headings[i - 1][0] == titles[0]
                         and i + 1 < len(headings) and headings[i + 1][0].startswith('NDMS '))
                    decorations.append(i)
                elif heading == 'Important':
                    need(i > 0 and i + 1 < len(headings)
                         and headings[i - 1][0] == 'NDMS 5.1.9' and headings[i + 1][0] == 'NDMS 5.1.8'
                         and date_index == headings[i + 1][1])
                    decorations.append(i)
            headings = [h for i, h in enumerate(headings) if i not in decorations]
        need(len(headings) == len(rows) + 1)
        before = {tuple(sorted(dict(model=model, channel=source['channel'], display_version=v, exact_build=None, released_at=d).items())) for v, d in source['facts']}
        after = {tuple(sorted(r.items())) for r in rows}
        first_changed = [rows[0]['display_version'], rows[0]['released_at']] != source['facts'][0]
    added, removed = after - before, before - after
    outside_reviewed = len(added)
    need(isinstance(source.get('sha256'), str) and firmware.HASH.fullmatch(source['sha256']) is not None)
    same_bytes = hashlib.sha256(raw).hexdigest() == source['sha256']
    if same_bytes:
        # The dated ledger deliberately reviews a subset of a captured page.
        # Identical source bytes cannot make its already-present extras drift.
        # Still parse first and reject contradictions with reviewed facts.
        need(not removed and not first_changed, 'baseline_coverage_mismatch')
        added = set()
    return {'comparison_scope': 'reviewed_metadata', 'source_bytes_unchanged': same_bytes,
            'baseline_reviewed_count': len(before), 'matched_reviewed_count': len(before & after),
            'outside_reviewed_count': outside_reviewed,
            'added_semantics': 'newly_observed_facts_not_publication_time',
            'status': 'candidate_for_review' if added or removed or first_changed else 'unchanged',
            'added': [dict(r) for r in sorted(added, key=repr)], 'removed': [dict(r) for r in sorted(removed, key=repr)],
            'current_heading_changed': first_changed, 'observed_count': len(rows)}


def run(revision, ledger, pin, pin_raw, selected, fetch):
    tag = pin['upstream']['release_tag']
    report = {'schema': SCHEMA, 'observed_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
              'repository_revision': revision, 'ledger_revision': ledger['routerkit_revision'], 'ledger_as_of': ledger['as_of'],
              'pin_sha256': hashlib.sha256(pin_raw).hexdigest(), 'status': 'unchanged',
              'hardware': 'not_tested', 'write_authorized': False, 'remote_configured': False,
              'scope': 'official_metadata_only', 'checks': []}

    def check(kind, url, parser):
        row = {'kind': kind, 'source_url': url, 'status': 'unverified'}
        try:
            raw = fetch.get(url)
            row.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
            row.update(parser(raw))
        except CheckError as e:
            row['reason'] = str(e)
        except (firmware.EvidenceError, ValueError, UnicodeError, KeyError, TypeError, RecursionError):
            row['reason'] = 'schema_unknown'
        report['checks'].append(row)
        return row

    def pinned_consistency(r):
        if r['tag'] == tag:
            need(not r['prerelease'], 'pinned_identity')
            digest = r['artifacts'][0]['metadata_sha256']
            need(digest is None or digest == pin['artifacts']['linux-arm64']['sha256'], 'pinned_digest_mismatch')
        return r

    def pinned(raw):
        r = pinned_consistency(release(decode(raw)))
        need(r['tag'] == tag and not r['prerelease'], 'pinned_identity')
        return {'status': 'unchanged', 'release': r, 'archive_verified': False}

    check('xray_pinned', API + '/tags/' + tag, pinned)

    def latest(raw):
        r = pinned_consistency(release(decode(raw)))
        need(not r['prerelease'], 'stable_identity')
        comparison = (version(r['tag']) > version(tag)) - (version(r['tag']) < version(tag))
        return {'status': 'candidate_for_review' if comparison > 0 else 'rollback_needs_review' if comparison < 0 else 'unchanged',
                'release': r, 'archive_verified': False}

    check('xray_latest_stable', API + '/latest', latest)

    def recent(raw):
        values = decode(raw)
        need(isinstance(values, list) and 0 < len(values) <= 20, 'release_window_incomplete')
        releases = [pinned_consistency(release(v)) for v in values]
        need(len({r['tag'] for r in releases}) == len(releases), 'release_ambiguous')
        preview = [r for r in releases if r['prerelease']]
        return {'status': 'candidate_for_review' if any(version(r['tag']) > version(tag) for r in releases) else 'unchanged',
                'recent_count': len(releases), 'prereleases': preview, 'scope': 'bounded_recent_window', 'archive_verified': False}

    check('xray_recent_releases', API + '?per_page=20&page=1', recent)
    for s in selected:
        row = check('netcraze_' + s['kind'], s['location'], lambda raw, s=s: firmware_delta(s, raw))
        row.update(model=s['models'][0], channel=s['channel'], baseline_sha256=s['sha256'])
    states = {r['status'] for r in report['checks']}
    report['status'] = ('unverified' if 'unverified' in states else 'review_required'
                        if states - {'unchanged'} else 'unchanged')
    report['request_count'] = fetch.requests
    return report


def public_bytes(report):
    raw = (json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True) + '\n').encode()
    need(len(raw) <= MAX_BODY and not list(privacy.content_findings(raw)), 'report_privacy_rejected')
    return raw


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"schema":"routerkit.upstream-drift.v1","status":"unverified","reason":"arguments_invalid"}\n')


def main(argv=None):
    parser = SafeParser(description=__doc__)
    parser.add_argument('--model', choices=['NC-1012', 'NC-1013', 'NC-1812', 'NC-2312', 'NC-3611', 'NC-3811', 'NC-3812', 'NC-4110', 'NC-4210'], help='Limit dated sources to one model; default all nine')
    parser.add_argument('--output', type=Path, help='Create a new private sanitized JSON report; never overwrite')
    args = parser.parse_args(argv)
    directory = None
    try:
        if args.output:
            directory, name = output_parent(args.output)
        revision, ledger, pin, pin_raw = baseline()
        selected = sources(ledger, args.model)
        urls = [API + '/tags/' + pin['upstream']['release_tag'], API + '/latest', API + '?per_page=20&page=1'] + [s['location'] for s in selected]
        report = run(revision, ledger, pin, pin_raw, selected, Fetcher(urls))
        raw = public_bytes(report)
        revalidate(revision, ledger, pin_raw)
        if args.output:
            # No cache/raw pages are persisted. Output is exclusive, private, bounded JSON.
            write_report(directory, name, raw)
        else:
            sys.stdout.buffer.write(raw)
        return 2 if report['status'] == 'unverified' else 3 if report['status'] == 'review_required' else 0
    except CheckError as error:
        print(json.dumps({'schema': SCHEMA, 'status': 'unverified', 'reason': str(error)}))
        return 2
    except Exception:
        # Never print raw exception, local path, upstream body or ambient identity.
        print('{"schema":"routerkit.upstream-drift.v1","status":"unverified","reason":"local_input_or_report_error"}')
        return 2
    finally:
        if directory is not None:
            os.close(directory)


if __name__ == '__main__':
    raise SystemExit(main())
