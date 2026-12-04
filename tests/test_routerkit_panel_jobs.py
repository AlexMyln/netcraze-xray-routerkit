"""Deterministic receipt publication interleavings; synthetic private roots only."""
import fcntl
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import types
import unittest
from unittest.mock import patch

from tests.test_routerkit_panel import PrivateRoot, SCRIPTS, c, home, panel


class ReceiptTests(PrivateRoot):
    identifier = 'a' * 32

    def jobs(self):
        jobs = panel.Jobs(self.root, lambda _: None)
        jobs.submit({'request_id': self.identifier, 'action': 'health', 'params': {}})
        return jobs

    def test_normal_completion_control(self):
        jobs = self.jobs()
        self.assertEqual(jobs.poll(self.identifier)['state'], 'queued')
        panel.Jobs(self.root).finish(self.identifier, {'result': 'HEALTHY'})
        receipt = jobs.poll(self.identifier)
        self.assertEqual((receipt['state'], receipt['result']), ('complete', {'result': 'HEALTHY'}))

    def publication_during_read(self, method, occurrence, operation='finish'):
        jobs = self.jobs()
        legacy = None
        if operation == 'legacy':
            # Immutable pre-fix owner bytes, including its actual finish path.
            data = subprocess.check_output(['git', '--no-replace-objects', 'show',
                'd2ad5cd8fecdbe051f7d9fa21dc90e09ba509335:scripts/routerkit_panel.py'], cwd=SCRIPTS.parent)
            legacy = types.ModuleType('historical_panel_owner')
            exec(compile(data, 'historical_panel_owner.py', 'exec'), legacy.__dict__)
        receipt_path = self.root / panel.JOBS / (self.identifier + '.json')
        if operation == 'reconcile':
            item = home.private_json(self.root, str(receipt_path.relative_to(self.root)))
            item['created'] = 1
            home.put(self.root, str(receipt_path.relative_to(self.root)), item)
        read_ready, resume_read, writer_progress = (threading.Event() for _ in range(3))
        outcomes, errors = [], []
        lstat, replace, flock = Path.lstat, os.replace, fcntl.flock
        count = 0

        def paused_lstat(path, *args, **kwargs):
            nonlocal count
            if path == receipt_path and threading.current_thread().name == 'receipt-reader':
                count += 1
                if count == occurrence:
                    # Frozen c.read has already opened/read the old inode. The
                    # writer now either replaces it (old code) or waits on the
                    # independent receipt lock (fixed code).
                    read_ready.set()
                    if not resume_read.wait(5):
                        raise AssertionError('reader rendezvous timed out')
            return lstat(path, *args, **kwargs)

        def observed_replace(source, destination):
            result = replace(source, destination)
            if Path(destination) == receipt_path and threading.current_thread().name == 'receipt-writer':
                writer_progress.set()
            return result

        def observed_flock(fd, operation):
            if threading.current_thread().name == 'receipt-writer' and not operation & fcntl.LOCK_NB:
                writer_progress.set()
            return flock(fd, operation)

        def reader():
            try:
                outcomes.append(getattr(jobs, method)(self.identifier))
            except BaseException as exc:
                errors.append(exc)

        def writer():
            try:
                other = panel.Jobs(self.root)
                if operation == 'reconcile':
                    other.reconcile()
                elif operation == 'run':
                    class Backend:
                        def execute(self, request):
                            return {'result': 'HEALTHY'}
                    with patch.object(c, 'active', return_value=({'release': 'synthetic'}, self.root)), patch.object(c, 'epoch', return_value=(os.getpid(), 'synthetic', 1, 1)):
                        other.run(self.identifier, Backend())
                else:
                    (legacy.Jobs(self.root) if legacy else other).finish(self.identifier, {'result': 'HEALTHY'})
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=reader, name='receipt-reader'),
                   threading.Thread(target=writer, name='receipt-writer')]
        with patch.object(Path, 'lstat', paused_lstat), patch.object(os, 'replace', observed_replace), patch.object(fcntl, 'flock', observed_flock):
            try:
                threads[0].start()
                self.assertTrue(read_ready.wait(5), 'read did not reach frozen identity check')
                threads[1].start()
                self.assertTrue(writer_progress.wait(5), 'writer neither published nor reached receipt lock')
            finally:
                resume_read.set()
                for thread in threads:
                    if thread.ident is not None:
                        thread.join(5)
            self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual([getattr(exc, 'code', type(exc).__name__) for exc in errors], ['FILE_DRIFT'] if legacy else [])
        if legacy:
            self.assertEqual(outcomes, [])  # Fail closed; no success-shaped fallback.
        else:
            self.assertEqual(outcomes[0]['id'], self.identifier)
            self.assertIn(outcomes[0]['state'], ('queued', 'complete'))
            self.assertLessEqual(set(outcomes[0]), {'id', 'state', 'action', 'created', 'result'})
        self.assertEqual(jobs.read(self.identifier)['state'], 'failed' if operation == 'reconcile' else 'complete')

    def test_poll_and_detached_finish_cannot_replace_an_open_receipt(self):
        self.publication_during_read('poll', 2)

    def test_direct_read_and_other_jobs_instance_finish_are_serialized(self):
        self.publication_during_read('read', 1)

    def test_running_claim_publication_is_serialized_with_poll(self):
        self.publication_during_read('poll', 2, 'run')

    def test_unknown_outcome_publication_is_serialized_with_direct_read(self):
        self.publication_during_read('read', 1, 'reconcile')

    def test_historical_uncoordinated_finish_remains_fail_closed_without_replay(self):
        self.publication_during_read('poll', 2, 'legacy')
        self.assertEqual(panel.Jobs(self.root).read(self.identifier)['result'], {'result': 'HEALTHY'})
        self.assertFalse((self.root / panel.JOBS / (self.identifier + '.request')).exists())

    def test_directory_replacement_or_unlink_after_open_is_rejected(self):
        directory = self.root / panel.JOBS
        jobs = panel.Jobs(self.root)
        flock = fcntl.flock
        for mode in ('replace', 'unlink'):
            with self.subTest(mode=mode):
                c.mkdir(self.root, directory)
                def changed(fd, operation):
                    if mode == 'replace':
                        directory.rename(directory.with_name('old-jobs'))
                        directory.mkdir(mode=0o700)
                    else:
                        directory.rmdir()
                    return flock(fd, operation)
                with patch.object(fcntl, 'flock', changed):
                    self.error('UNSAFE_DIRECTORY', lambda: jobs.read(self.identifier))
                self.assertFalse(panel._RECEIPTS_HELD)
                if directory.exists():
                    directory.rmdir()

    def test_receipt_nesting_is_scoped_to_same_pid_thread_and_root(self):
        jobs = self.jobs()
        flock = fcntl.flock
        with patch.object(fcntl, 'flock', wraps=flock) as observed:
            with jobs.receipts():
                panel.Jobs(self.root).read(self.identifier)
            self.assertEqual(observed.call_count, 1)
        other_root = self.root / 'other-root'
        other_root.mkdir(mode=0o700)
        c.mkdir(other_root, other_root / panel.JOBS)
        with jobs.receipts(), panel.Jobs(other_root).receipts():
            self.assertEqual(len(panel._RECEIPTS_HELD), 2)
        with jobs.receipts(), patch.object(os, 'getpid', return_value=os.getpid() + 1), patch.object(fcntl, 'flock', side_effect=RuntimeError('new PID must acquire its own lock')) as observed:
            with self.assertRaisesRegex(RuntimeError, 'new PID'):
                jobs.read(self.identifier)
            observed.assert_called_once()
        self.assertFalse(panel._RECEIPTS_HELD)

    def test_lock_order_and_execution_and_launch_release_receipt_lock(self):
        mutation = c.mutation
        key = (os.getpid(), threading.get_ident(), str(self.root))
        @panel.contextlib.contextmanager
        def ordered(root):
            self.assertFalse(key in panel._RECEIPTS_HELD and key not in c._HELD, 'receipt-to-mutator lock inversion')
            with mutation(root):
                yield
        def launch(identifier):
            self.assertNotIn(key, panel._RECEIPTS_HELD)
            self.assertNotIn(key, c._HELD)
        jobs = panel.Jobs(self.root, launch)
        case = self
        class Backend:
            def execute(self, request):
                case.assertNotIn(key, panel._RECEIPTS_HELD)
                with c.mutation(case.root):
                    return {'result': 'HEALTHY'}
        with patch.object(c, 'mutation', ordered), patch.object(c, 'active', return_value=({'release': 'synthetic'}, self.root)), patch.object(c, 'epoch', return_value=(os.getpid(), 'synthetic', 1, 1)):
            jobs.submit({'request_id': self.identifier, 'action': 'health', 'params': {}})
            jobs.run(self.identifier, Backend())
            jobs.poll(self.identifier)

    def test_finish_serializes_with_retention_idempotency_and_reconciliation(self):
        for operation in ('retention', 'idempotency', 'reconcile'):
            with self.subTest(operation=operation):
                identifier = {'retention': 'a', 'idempotency': 'b', 'reconcile': 'c'}[operation] * 32
                jobs = panel.Jobs(self.root, lambda _: None)
                jobs.submit({'request_id': identifier, 'action': 'health', 'params': {}})
                path = self.root / panel.JOBS / (identifier + '.json')
                item = home.private_json(self.root, str(path.relative_to(self.root)))
                item['created'] = 1
                home.put(self.root, str(path.relative_to(self.root)), item)
                ready, resume, waiter = (threading.Event() for _ in range(3))
                errors, outcomes = [], []
                replace, flock = os.replace, fcntl.flock
                def paused_replace(source, destination):
                    if Path(destination) == path and threading.current_thread().name == 'terminal-writer':
                        ready.set()
                        if not resume.wait(5):
                            raise AssertionError('terminal publication rendezvous timed out')
                    return replace(source, destination)
                def waiting_lock(fd, flags):
                    if threading.current_thread().name == 'receipt-waiter' and not flags & fcntl.LOCK_NB:
                        waiter.set()
                    return flock(fd, flags)
                def finish():
                    try:
                        jobs.finish(identifier, {'result': 'HEALTHY'})
                    except BaseException as exc:
                        errors.append(exc)
                def compete():
                    try:
                        if operation == 'reconcile':
                            jobs.reconcile()
                        else:
                            next_id = 'd' * 32 if operation == 'retention' else identifier
                            outcomes.append(jobs.submit({'request_id': next_id, 'action': 'health', 'params': {}}))
                    except BaseException as exc:
                        errors.append(exc)
                threads = [threading.Thread(target=finish, name='terminal-writer'), threading.Thread(target=compete, name='receipt-waiter')]
                with patch.object(os, 'replace', paused_replace), patch.object(fcntl, 'flock', waiting_lock), patch.object(panel, 'MAX_JOBS', 1 if operation == 'retention' else panel.MAX_JOBS):
                    try:
                        threads[0].start()
                        self.assertTrue(ready.wait(5))
                        threads[1].start()
                        self.assertTrue(waiter.wait(5))
                    finally:
                        resume.set()
                        for thread in threads:
                            if thread.ident is not None:
                                thread.join(5)
                    self.assertTrue(all(not thread.is_alive() for thread in threads))
                self.assertEqual(errors, [])
                if operation == 'retention':
                    self.error('JOB_NOT_FOUND', lambda: jobs.read(identifier))
                    jobs.finish('d' * 32, {'result': 'HEALTHY'})
                else:
                    self.assertEqual(jobs.read(identifier)['result'], {'result': 'HEALTHY'})
                if operation == 'idempotency':
                    self.assertEqual(outcomes[0]['state'], 'complete')

    def test_detached_process_finish_waits_for_reader(self):
        jobs = self.jobs()
        receipt_path = self.root / panel.JOBS / (self.identifier + '.json')
        ready, resume = threading.Event(), threading.Event()
        result, errors = [], []
        lstat = Path.lstat

        def pause(path, *args, **kwargs):
            if path == receipt_path and threading.current_thread().name == 'process-reader':
                ready.set()
                if not resume.wait(5):
                    raise AssertionError('reader rendezvous timed out')
            return lstat(path, *args, **kwargs)

        def read():
            try:
                result.append(jobs.read(self.identifier))
            except BaseException as exc:
                errors.append(exc)

        # The child signals immediately before its real blocking flock. It
        # cannot publish until the parent completes frozen c.read's lstat.
        code = '''import sys,os,fcntl
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import routerkit_panel as p
original=fcntl.flock
def observed(fd,operation):
 os.write(int(sys.argv[4]),b'L')
 return original(fd,operation)
fcntl.flock=observed
p.Jobs(Path(sys.argv[2])).finish(sys.argv[3],{'result':'HEALTHY'})
'''
        read_fd, write_fd = os.pipe()
        child = None
        thread = threading.Thread(target=read, name='process-reader')
        try:
            with patch.object(Path, 'lstat', pause):
                thread.start()
                self.assertTrue(ready.wait(5))
                child = subprocess.Popen([sys.executable, '-I', '-B', '-c', code, str(SCRIPTS), str(self.root), self.identifier, str(write_fd)], pass_fds=(write_fd,), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                self.assertTrue(select.select([read_fd], [], [], 5)[0], 'child did not reach receipt lock')
                self.assertEqual(os.read(read_fd, 1), b'L')
                resume.set()
                thread.join(5)
                _, stderr = child.communicate(timeout=5)
                self.assertEqual(child.returncode, 0, stderr)
        finally:
            resume.set()
            thread.join(5)
            if child is not None and child.poll() is None:
                child.kill(); child.communicate()
            os.close(read_fd); os.close(write_fd)
        self.assertEqual(errors, [])
        self.assertEqual(result[0]['state'], 'queued')
        self.assertEqual(jobs.read(self.identifier)['result'], {'result': 'HEALTHY'})

    def test_live_poll_survives_busy_common_mutator_without_recovery(self):
        jobs = self.jobs()
        path = panel.JOBS + '/' + self.identifier + '.json'
        item = home.private_json(self.root, path)
        item.update(state='running', pid=[123, 'synthetic', 1, 1], created=1)
        home.put(self.root, path, item)
        before = (self.root / path).read_bytes()
        code = '''import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import routerkit_control as c
with c.mutation(Path(sys.argv[2])):
 sys.stdout.write('L');sys.stdout.flush();sys.stdin.read(1)
'''
        child = subprocess.Popen([sys.executable, '-I', '-B', '-c', code, str(SCRIPTS), str(self.root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertTrue(select.select([child.stdout], [], [], 5)[0])
            self.assertEqual(child.stdout.read(1), b'L')
            with patch.object(jobs, 'reconcile_locked') as reconcile, patch.object(c, 'recover') as recover:
                self.assertEqual(jobs.poll(self.identifier)['state'], 'running')
                reconcile.assert_not_called(); recover.assert_not_called()
            self.assertEqual((self.root / path).read_bytes(), before)
        finally:
            child.communicate(input=b'X', timeout=5)
        self.assertEqual(child.returncode, 0)

    def test_failed_worker_and_launch_leave_durable_idempotent_receipts(self):
        launches = []
        def launch(identifier):
            launches.append(identifier)
            raise OSError('private synthetic detail')
        jobs = panel.Jobs(self.root, launch)
        request = {'request_id': self.identifier, 'action': 'health', 'params': {}}
        self.error('JOB_LAUNCH_FAILED', lambda: jobs.submit(request))
        receipt = jobs.submit(request)
        self.assertEqual((receipt['state'], receipt['result']), ('failed', {'result': 'JOB_LAUNCH_FAILED'}))
        self.assertEqual(launches, [self.identifier])
        request['request_id'] = 'b' * 32
        jobs.launch = lambda _: None
        jobs.submit(request)
        class Backend:
            def execute(self, request):
                raise ValueError('private synthetic detail')
        with patch.object(c, 'active', return_value=({'release': 'synthetic'}, self.root)), patch.object(c, 'epoch', return_value=(os.getpid(), 'synthetic', 1, 1)):
            jobs.run('b' * 32, Backend())
        self.assertEqual(jobs.poll('b' * 32)['result'], {'result': 'OPERATION_FAILED'})
        self.error('JOB_ALREADY_CLAIMED', lambda: jobs.run('b' * 32, Backend()))
        self.assertFalse(list((self.root / panel.JOBS).glob('*.request')))

    def test_retention_is_bounded_and_preserves_unrecognized_files(self):
        jobs = self.jobs()
        jobs.finish(self.identifier, {'result': 'HEALTHY'})
        path = panel.JOBS + '/' + self.identifier + '.json'
        item = home.private_json(self.root, path)
        item['created'] = 1
        home.put(self.root, path, item)
        sentinel = self.put(panel.JOBS + '/unrecognized', b'private synthetic sentinel')
        with patch.object(panel, 'MAX_JOBS', 2):
            for identifier in ('b' * 32, 'c' * 32):
                jobs.submit({'request_id': identifier, 'action': 'health', 'params': {}})
                jobs.finish(identifier, {'result': 'HEALTHY'})
        self.error('JOB_NOT_FOUND', lambda: jobs.read(self.identifier))
        self.assertEqual(len(list((self.root / panel.JOBS).glob('*.json'))), 2)
        self.assertEqual(sentinel.read_bytes(), b'private synthetic sentinel')

    def test_read_and_completed_poll_do_not_create_or_rewrite_state(self):
        jobs = self.jobs()
        jobs.finish(self.identifier, {'result': 'HEALTHY'})
        def snapshot():
            return {path.relative_to(self.root): (path.read_bytes(), path.stat().st_mode, path.stat().st_ino, path.stat().st_mtime_ns)
                    for path in self.root.rglob('*') if path.is_file()}
        before = snapshot()
        self.assertEqual(jobs.read(self.identifier), jobs.poll(self.identifier))
        self.assertEqual(snapshot(), before)

    def test_receipt_security_errors_and_uncoordinated_drift_still_fail_closed(self):
        jobs = self.jobs()
        path = self.root / panel.JOBS / (self.identifier + '.json')
        path.chmod(0o644)
        self.error('PRIVATE_STATE_REQUIRED', lambda: jobs.poll(self.identifier))
        path.chmod(0o600)
        alias = path.with_suffix('.alias')
        os.link(path, alias)
        self.error('UNSAFE_FILE', lambda: jobs.read(self.identifier))
        alias.unlink()
        before = path.read_bytes()
        path.unlink(); path.symlink_to(alias)
        with self.assertRaises(OSError):
            jobs.read(self.identifier)
        path.unlink(); self.put(str(path.relative_to(self.root)), before)
        lstat = Path.lstat
        changed = False
        def drift(candidate, *args, **kwargs):
            nonlocal changed
            if candidate == path and not changed:
                changed = True
                # Not a cooperating Jobs writer: the strict frozen reader
                # must reject even byte-identical replacement, without retry.
                home.put(self.root, str(path.relative_to(self.root)), c.decode(before))
            return lstat(candidate, *args, **kwargs)
        with patch.object(Path, 'lstat', drift):
            self.error('FILE_DRIFT', lambda: jobs.read(self.identifier))
        path.parent.chmod(0o777)
        self.error('UNSAFE_DIRECTORY', lambda: jobs.read(self.identifier))
        path.parent.chmod(0o700)

    def test_missing_read_creates_no_receipt_directory(self):
        self.error('JOB_NOT_FOUND', lambda: panel.Jobs(self.root).read(self.identifier))
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
