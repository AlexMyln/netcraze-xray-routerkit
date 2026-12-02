"""GUI stage transport over typed native operations and authenticated seed jobs.

Only reads reconnect automatically. Every write has a durable intent and a
specific status/readback path. Unknown outcomes never become permission to replay.
"""
import re
import secrets
import time

from routerkit_seed import VerifiedSeed, SeedError, sha, load
from routerkit_native_identity import registered, reference, NativeIdentityError
from routerkit_first_install_protocol import request_digest
from .core import digest, snapshot, disk_binding, STAGES
from .errors import InstallError, require
from .native_install import NativeInstall
from .private import Store
from .reconnect import Session, TRANSIENT
from .seed_channel import SeedChannel
from . import native_schema as schema

WAIT = TRANSIENT | {"OPERATION_STILL_RUNNING", "SEED_NOT_READY", "SEED_REMOUNT_PENDING", "BUSY", "COMPONENT_REBOOT_PROOF_REQUIRED"}


class NativeStages:
    def __init__(self, wire, store, seed, login, password, *, seed_factory=SeedChannel, timeout=180, interval=1):
        require(isinstance(seed, VerifiedSeed) and seed.metadata.get('schema') == 'routerkit.seed.v2', "VERIFIED_SEED_REQUIRED")
        self.store = Store(store.directory / 'adapter')
        self.api = NativeInstall(Session(wire, login, password, timeout=min(45, timeout), interval=interval),
                                 Store(store.directory / 'native'), seed)
        self.session, self.seed, self.seed_factory = self.api.channel, seed, seed_factory
        self.timeout, self.interval = timeout, interval
        self.channel = None
        self.cancel = None
        self.progress = lambda _: None
        self.stage = 'checkpoint'
        self.evidence = seed.evidence
        with self.store.locked():
            state = self.store.read()
            if state is None:
                state = {'schema': 1, 'seed': sha(seed.data), 'target': None, 'origin': wire.host,
                         'boot': secrets.token_hex(32), 'uptime': None, 'volume': None, 'proof': None,
                         'certificate': None, 'jobs': {}}
                self.store.write(state)
            require(state.get('schema') == 1 and state.get('seed') == sha(seed.data)
                    and isinstance(state.get('jobs'), dict) and len(state['jobs']) <= 16, 'CONFIRMED_INSTALL_BUNDLE_CHANGED')
            self.session.exact = state['target']
            if state['origin'] != wire.host:
                require(not any(j['stage'] in ('upload', 'activate', 'runtime', 'reboot', 'native', 'panel')
                                for j in state['jobs'].values()), 'SEED_ADDRESS_REENROLLMENT_REQUIRED')
                state['origin'] = wire.host
                self.store.write(state)

    def configure_wait(self, cancel, progress):
        self.cancel, self.progress = cancel, progress
        self.session.cancel = cancel
        self.session.progress = lambda: progress(self.stage)

    def close(self):
        if self.channel:
            self.channel.close()
        self.session.dispose()

    def state(self):
        return self.store.read()

    def save(self, state):
        self.store.write(state)

    def wait(self, read, *, unchanged=False):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self.session.ensure()
                return read()
            except InstallError as error:
                transient = error.code in WAIT or unchanged and error.code in ('OPERATION_OUTCOME_UNKNOWN', 'NATIVE_FORMAT_READBACK_REQUIRED')
                if error.code == 'ORDINARY_NETWORK_UNHEALTHY':
                    transient = any(j['state'] == 'running' and j['stage'] in ('components', 'reboot')
                                    for j in self.state()['jobs'].values())
                if not transient or time.monotonic() >= deadline:
                    raise
                self.session.pause()

    def _snapshot(self, state):
        exact = self.session.identity()
        require(state['target'] is None or exact == state['target'], 'TARGET_OR_USB_CHANGED')
        try:
            self.seed.eligible(exact, 'snapshot')
        except SeedError as error:
            raise InstallError(str(error)) from None
        roles = schema.contract(self.seed.metadata['native_contract'], exact)
        health = schema.network(self.session.read('mode'), self.session.read('internet'), self.session.read('interfaces'), roles)
        current_uptime = self.session.read('system')['uptime']
        if state['uptime'] is not None and current_uptime < state['uptime']:
            state['boot'] = secrets.token_hex(32)
        state['uptime'], state['target'] = current_uptime, exact
        self.session.exact = exact
        inventory = self.api.inventory()
        running = self.session.read('opkg')
        require(isinstance(running, dict), 'OPT_STATE_UNPROVEN')
        volume = running.get('disk', {}).get('disk')
        opt = {'disk': None, 'filesystem': None, 'mount': None}
        runtime = 'absent'
        if volume:
            require(isinstance(volume, str) and volume.endswith(':/'), 'OPT_STATE_UNPROVEN')
            found = [(d, p) for d in inventory for p in d['partitions'] if p['uuid'] + ':/' == volume]
            require(len(found) == 1, 'OPT_STORAGE_CHANGED')
            disk, part = found[0]
            require(part['state'] == 'MOUNTED', 'SEED_REMOUNT_PENDING')
            opt = {'disk': disk['id'], 'filesystem': part['fstype'], 'mount': '/opt'}
            runtime = 'entware'
        catalog = self.session.read('components')
        require(isinstance(catalog, dict) and isinstance(catalog.get('component'), dict), 'NATIVE_COMPONENT_CONTRACT_REQUIRED')
        installed = [name for name, entry in catalog['component'].items() if entry.get('installed') == exact['release']]
        if state['proof'] is not None and state['volume'] is not None and opt['mount'] is not None:
            # A current seed read re-proves USB identity after remount/reboot.
            proof = self.seed_channel(state).observe()
            self.proof(proof, state)
            state['proof'], state['boot'] = proof, proof['boot']
            runtime = proof['runtime']
        disks = []
        for d in inventory:
            fs = [p['fstype'] for p in d['partitions'] if p['fstype'] != 'swap']
            filesystem = fs[0] if len(fs) == 1 and fs[0] in ('fat', 'ntfs', 'ext4') else 'none' if not fs else 'other'
            disks.append({'id': d['id'], 'serial': d['serial'], 'port': str(d['port']) if d['port'] is not None else 'internal',
                'bytes': d['bytes'], 'internal': d['bus'] != 'usb' or not d['removable'],
                'system': any('opkg' in p['used_by'] for p in d['partitions']) and state['volume'] is None,
                'mounted': any(p['state'] == 'MOUNTED' for p in d['partitions']), 'filesystem': filesystem})
        normalized = {'target': {'router_id': exact['identity_sha256'], 'model': exact['model'], 'display': exact['title'],
            'build': exact['release'], 'channel': exact['sandbox'], 'arch': exact['arch']},
            'boot': state['boot'], 'network': health, 'components': installed, 'disks': disks, 'runtime': runtime, 'opt': opt}
        return snapshot(normalized)

    def snapshot(self):
        with self.store.locked():
            state = self.state()
            value = self.wait(lambda: self._snapshot(state))
            self.save(state)
            return value

    def storage_plan(self, value, binding):
        state = self.state()
        require(disk_binding(value, binding['usb']['id']) == binding, 'TARGET_OR_USB_CHANGED')
        plan = self.api.storage_plan(state['target'], binding['usb']['id'])
        require({k: plan['disk'][k] for k in ('id', 'serial', 'bytes')} ==
                {k: binding['usb'][k] for k in ('id', 'serial', 'bytes')}
                and str(plan['disk']['port']) == binding['usb']['port'], 'TARGET_OR_USB_CHANGED')
        return plan

    def eligible(self, value):
        self.api._gate(self.state()['target'], 'snapshot')

    def devices(self):
        status, _, data = self.session._exchange('GET', '/ci/startup-config', None, 'application/octet-stream', 65536)
        self.api._status(status)
        try:
            rows = registered(data.decode())
        except (UnicodeError, NativeIdentityError, ValueError):
            raise InstallError('REGISTERED_INVENTORY_UNPROVEN') from None
        return [{'id': reference(mac), 'label': label} for mac, label in rows.items()]

    def checkpoint(self, _identifier):
        value = self.api.store.read('checkpoint.json')
        require(value is not None, 'STARTUP_CHECKPOINT_MISSING')
        return value

    def proof(self, value, state):
        require(isinstance(value, dict) and set(value) == {'schema', 'runtime', 'running', 'autostart', 'storage', 'boot'}
                and value['schema'] == 1 and value['runtime'] in ('entware', 'routerkit')
                and type(value['running']) is bool and type(value['autostart']) is bool
                and isinstance(value['boot'], str) and re.fullmatch(r'[a-f0-9]{64}', value['boot']), 'SEED_PROOF_INVALID')
        storage = value['storage']
        require(isinstance(storage, dict) and set(storage) == {'device', 'major', 'minor', 'filesystem_id'}
                and re.fullmatch(r'/dev/sd[a-z][1-9]', storage['device'])
                and all(type(storage[k]) is int and 0 <= storage[k] < 2**32 for k in ('major', 'minor'))
                and storage['filesystem_id'] == state['volume'].replace('-', '').lower(), 'OPT_STORAGE_CHANGED')
        require(state['proof'] is None or state['proof']['storage'] == storage, 'OPT_STORAGE_CHANGED')
        if value['runtime'] == 'routerkit':
            require(value['running'] and value['autostart'], 'FIRST_INSTALL_RUNTIME_RECOVERY_REQUIRED')
        return value

    def seed_channel(self, state):
        if self.channel is None or self.channel.token is None:
            format_job = self.find(state, 'format')
            channel = self.seed_factory(self.api, state['target'], format_job['steps']['format']['id'])
            fingerprint = channel.certificate_sha256
            require(state['certificate'] is None or state['certificate'] == fingerprint, 'SEED_CERTIFICATE_CHANGED')
            state['certificate'] = fingerprint
            self.save(state)
            self.channel = channel
        return self.channel

    def find(self, state, stage):
        rows = [j for j in state['jobs'].values() if j['stage'] == stage]
        require(len(rows) == 1, 'INSTALL_STAGE_RECEIPT_REQUIRED')
        return rows[0]

    def once(self, state, job, key, start, query):
        step = job['steps'].get(key)
        if step is None:
            step = {'id': secrets.token_hex(16), 'state': 'pending', 'result': None}
            job['steps'][key] = step
            self.save(state)
            try:
                result = start(step['id'])
            except InstallError as error:
                if error.code not in WAIT | {'OPERATION_OUTCOME_UNKNOWN'}:
                    raise
                result = self.wait(lambda: query(step['id']), unchanged=True)
        elif step['state'] == 'done':
            return step['result']
        else:
            result = self.wait(lambda: query(step['id']), unchanged=True)
        step.update(state='done', result=result)
        self.save(state)
        return result

    def remote(self, state, job, key, action, params):
        channel = self.seed_channel(state)
        if key not in job['steps']:
            require(params is not None, 'SOURCE_REENTRY_REQUIRED' if action == 'runtime' else 'PANEL_PASSWORD_REQUIRED')
            proof = self.wait(channel.observe)
            self.proof(proof, state)
            step = {'id': secrets.token_hex(16), 'state': 'pending', 'result': None,
                    'digest': request_digest(action, params, proof['storage']), 'action': action}
            job['steps'][key] = step
            self.save(state)
            try:
                response = channel.job(step['id'], {'action': action, 'params': params})
            except InstallError as error:
                if error.code not in WAIT:
                    raise
                response = None
        else:
            step = job['steps'][key]
            if step['state'] == 'done':
                return step['result']
            response = None
        def status():
            nonlocal response
            value = response if response is not None else channel.job(step['id'])
            response = None
            require(value['state'] not in ('unknown', 'recovery'), 'OPERATION_OUTCOME_UNKNOWN')
            require(value.get('request_digest') == step['digest'] and value.get('action') == action, 'OPERATION_RECEIPT_MISMATCH')
            require(value['state'] == 'done', 'OPERATION_STILL_RUNNING')
            return value['result']
        result = self.wait(status)
        step.update(state='done', result=result)
        self.save(state)
        return result

    def submit(self, identifier, request):
        with self.store.locked():
            state = self.state()
            require(identifier not in state['jobs'] and len(state['jobs']) < len(STAGES), 'NATIVE_OUTCOME_QUERY_REQUIRED')
            stage, args = request['stage'], request['args']
            require(stage in STAGES and disk_binding(self._snapshot(state), args['binding']['usb']['id']) == args['binding'], 'TARGET_OR_USB_CHANGED')
            job = {'id': identifier, 'stage': stage, 'request_digest': digest(request), 'binding': args['binding'],
                   'steps': {}, 'state': 'running', 'result': None,
                   'devices': args.get('devices'), 'previous_boot': args.get('previous_boot'), 'storage_plan': args.get('storage_plan')}
            state['jobs'][identifier] = job
            self.save(state)
            return self.advance(state, job, args)

    def operation(self, identifier):
        return self.resume(identifier)

    def resume(self, identifier, *, selection=None, panel_password=None):
        with self.store.locked():
            state = self.state()
            require(identifier in state['jobs'], 'OPERATION_OUTCOME_UNKNOWN')
            job = state['jobs'][identifier]
            if job['stage'] == 'panel' and 'panel' not in job['steps']:
                require(panel_password and digest({'stage': 'panel', 'args': {'binding': job['binding'], 'password': panel_password}})
                        == job['request_digest'], 'CONFIRMED_PANEL_SCOPE_CHANGED')
            return self.advance(state, job, {'selection': selection, 'password': panel_password})

    def advance(self, state, job, args):
        self.stage = stage = job['stage']
        self.session.ensure()
        exact = state['target']
        format_id = lambda: self.find(state, 'format')['steps']['format']['id']
        once = lambda key, start, query: self.once(state, job, key, start, query)
        if job['state'] == 'done':
            return {k: job[k] for k in ('id', 'stage', 'request_digest', 'state', 'result')}
        if stage == 'checkpoint':
            self.api.checkpoint(exact)
            result = {'saved_checkpoint': True}
        elif stage == 'components':
            plan = once('queue', lambda i: self.api.queue_components(i, exact), self.api.queue_status)
            if plan.get('changed'):
                def commit(i):
                    self.api.commit_components(i, exact, job['steps']['queue']['id'])
                    return self.wait(lambda: self.api.component_status(i))
                once('commit', commit, self.api.component_status)
            current = self.wait(lambda: self._snapshot(state))
            require(all(n in current['components'] for n in schema.REQUIRED), 'COMPONENT_READBACK_MISMATCH')
            result = {'components': current['components']}
        elif stage == 'format':
            disk = schema.external(self.api.inventory(), job['binding']['usb']['id'])
            plan = job.get('storage_plan')
            if plan is not None and any(p['state'] == 'MOUNTED' for p in plan['partitions']):
                once('unmount', lambda i: self.api.unmount(i, exact, plan), self.api.unmount_status)
            value = once('format', lambda i: self.api.initialize(i, exact, disk['id'], schema.identity(disk), storage_plan=plan, unmount_id=job['steps'].get('unmount', {}).get('id')), self.api.format_status)
            state['volume'] = value['volume']
            result = {'disk': disk['id'], 'filesystem': 'ext4', 'volume': value['volume']}
        elif stage == 'upload':
            value = once('upload', lambda i: self.api.upload_seed(i, exact, format_id()), self.api.upload_status)
            result = {**value, 'uploaded': True}
        elif stage == 'activate':
            upload_id = self.find(state, 'upload')['steps']['upload']['id']
            once('activate', lambda i: self.api.activate(i, exact, format_id(), upload_id), self.api.activation_status)
            proof = self.wait(lambda: self.seed_channel(state).observe())
            state['proof'] = self.proof(proof, state)
            state['boot'] = proof['boot']
            result = {'disk': job['binding']['usb']['id'], 'filesystem': 'ext4', 'mount': '/opt'}
        elif stage == 'runtime':
            result = self.remote(state, job, 'runtime', 'runtime', {'selection': args['selection']} if args.get('selection') is not None else None)
            require(result.get('runtime') == 'verified' and result.get('autostart') is True and result.get('adopted') is True, 'FIRST_INSTALL_RUNTIME_RECOVERY_REQUIRED')
            proof = self.wait(lambda: self.seed_channel(state).observe())
            state['proof'] = self.proof(proof, state)
        elif stage == 'reboot':
            channel = self.seed_channel(state)
            runtime_id = self.find(state, 'runtime')['steps']['runtime']['id']
            once('initrc', lambda i: self.api.normal_initrc(i, exact, format_id(), channel, runtime_id), self.api.initrc_status)
            if 'boot_before' not in job:
                job['boot_before'] = self.proof(channel.observe(), state)['boot']
                self.save(state)
            def boot_status(i):
                self.wait(lambda: self._snapshot(state))
                proof = self.proof(channel.observe(), state)
                require(proof['boot'] != job['boot_before'], 'OPERATION_STILL_RUNNING')
                return self.api.reboot_status(i, proof)
            def reboot(i):
                self.api.reboot(i, exact, job['steps']['initrc']['id'], previous_boot=job['boot_before'])
                return self.wait(lambda: boot_status(i))
            once('reboot', reboot, boot_status)
            verified = self.remote(state, job, 'verify', 'verify', {})
            proof = self.proof(channel.observe(), state)
            require(verified == proof and proof['runtime'] == 'routerkit', 'BOOT_CHANGED_DURING_RECOVERY')
            state['proof'], state['boot'] = proof, proof['boot']
            result = {'boot': proof['boot'], 'runtime_verified': True}
        elif stage == 'native':
            result = self.remote(state, job, 'native', 'native', {'devices': job['devices']})
        else:
            result = self.remote(state, job, 'panel', 'panel', {'bind': self.session.host, 'password': args['password']}
                                 if args.get('password') else None)
        job.update(state='done', result=result)
        self.save(state)
        return {k: job[k] for k in ('id', 'stage', 'request_digest', 'state', 'result')}

    def verify(self, stage, result, binding):
        value = self.snapshot()
        require(disk_binding(value, binding['usb']['id']) == binding, 'TARGET_OR_USB_CHANGED')
        if stage == 'format':
            require(result.get('volume') == self.state()['volume'], 'OPT_STORAGE_CHANGED')
        elif stage == 'upload':
            require(result.get('sha256') == sha(self.seed.data), 'NATIVE_UPLOAD_CORRUPT')
        elif stage in ('runtime', 'reboot', 'native', 'panel'):
            require(value['runtime'] == 'routerkit' and self.state()['proof']['running'], 'FIRST_INSTALL_RUNTIME_RECOVERY_REQUIRED')
        if stage == 'native':
            require(result.get('default_changed') is False and result.get('selected_count') == len(self.find(self.state(), 'native')['devices']), 'NATIVE_READBACK_FAILED')
        if stage == 'panel':
            require(result.get('origin') == 'https://' + self.session.host + ':8443'
                    and isinstance(result.get('certificate_sha256'), str) and re.fullmatch(r'[a-f0-9]{64}', result['certificate_sha256']), 'PANEL_HANDOFF_INVALID')

    def finish(self, handoff):
        with self.store.locked():
            state = self.state()
            panel = self.find(state, 'panel')
            identifier = panel['steps']['panel']['id']
            expected = {'schema': 1, 'panel_job': identifier, 'handoff': handoff}
            def completed():
                self.api._volume(self.find(state, 'format')['steps']['format']['id'], state['target'], 'seed-enroll')
                status, _, data = self.session._exchange('GET', '/ci/' + state['volume'] + ':/etc/routerkit-seed/service/complete.json', None, 'application/json', 16384)
                if status == 404:
                    return False
                self.api._status(status)
                require(load(data) == expected, 'SEED_HANDOFF_REVIEW_REQUIRED')
                return True
            if completed():
                return
            try:
                self.seed_channel(state).complete(identifier)
            except InstallError as error:
                if error.code not in WAIT:
                    raise
            require(completed(), 'SEED_HANDOFF_REVIEW_REQUIRED')
