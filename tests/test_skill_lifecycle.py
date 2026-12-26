"""Controlled lifecycle integration against the original public release bytes."""
import copy
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import cloud_bootstrap as bootstrap
from scripts import project_skill_lock as locks
from scripts import skill_dist_support as support
from scripts import skill_lifecycle as lifecycle
from scripts import skill_update_discovery as discovery
from scripts import skill_freeze as freeze


RC1, RC2, RC3 = ['v3.1.0-rc.1', 'v3.1.0-rc.2', 'v3.1.0-rc.3']
MODULE = 'embedded-c-module'
REPO = 'Mr-Monologue/universal-git-governance'
CATALOG = support.ROOT / 'catalog/bootstrap-v1.json'
FIXTURES = support.ROOT / 'tests/fixtures/bootstrap'


def file_bytes(path):
    return {f.relative_to(path): f.read_bytes() for f in path.rglob('*') if f.is_file()}


def interrupt_upgrade(args, approved_plan, responses, stop_at):
    rename = Path.rename

    def stop_after_publish(path, destination):
        result = rename(path, destination)
        if path.name == 'new' and Path(destination).name == MODULE:
            os._exit(73)
        return result

    unlink = Path.unlink

    def stop_during_cleanup(path, *options, **kwargs):
        result = unlink(path, *options, **kwargs)
        if 'old' in path.parts and any(part.startswith('txn-') for part in path.parts):
            os._exit(73)
        return result

    if stop_at == 'cleanup':
        hook = patch.object(Path, 'unlink', stop_during_cleanup)
    elif stop_at in ('publish', 'recover-publish'):
        hook = patch.object(Path, 'rename', stop_after_publish)
    else:
        hook = patch.object(lifecycle, '_commit_pin', side_effect=lambda *_: os._exit(73))
    with hook:
        if stop_at == 'recover-publish':
            lifecycle.recover(*args[:3], approved_plan=approved_plan, fetch=responses.__getitem__)
        else:
            lifecycle.execute(*args, approved_plan=approved_plan, authorization='Owner approval 017C',
                              fetch=responses.__getitem__)


class LifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = CATALOG.read_bytes()
        cls.digest = support.sha(raw)
        cls.catalog = bootstrap.discover(raw, cls.digest, REPO)
        cls.manifests = discovery.load_manifests(cls.catalog)
        cls.responses = {}
        for tag, manifest in cls.manifests.items():
            base = f'https://github.com/{REPO}/releases/download/{tag}/'
            cls.responses[base + 'packages.json'] = (FIXTURES / tag / 'packages.json').read_bytes()
            api = f'https://api.github.com/repos/{REPO}/releases/tags/{tag}'
            cls.responses[api] = (FIXTURES / tag / 'release.json').read_bytes()
            for row in manifest['skills']:
                cls.responses[base + row['filename']] = (FIXTURES / 'assets' / (row['sha256'] + '.blob')).read_bytes()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='life-')
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.skills = self.project / '.agents/skills'
        self.lock_path = self.project / '.agents/skills.lock.json'

    @staticmethod
    def policy(mode='controlled'):
        return {'mode': mode, 'release_channels': ['preview'], 'skill_channels': ['stable', 'preview']}

    def row(self, tag, name=MODULE):
        return next(item for item in self.manifests[tag]['skills'] if item['name'] == name)

    def selections(self, tag, names):
        return [name + '@' + self.row(tag, name)['version'] for name in names]

    def install(self, tag=RC1, names=(MODULE,), policy=None, rules=()):
        bootstrap.install(self.catalog, tag, self.selections(tag, names), 'preview', self.project,
                          True, self.responses.__getitem__)
        policy = policy or self.policy()
        locks.prepare_lock(self.project, self.catalog, self.manifests, tag, list(names), rules=list(rules),
                           apply=True, policy_spec=policy)

    def args(self, tag, names, action):
        return (self.project, self.catalog, self.manifests, action, tag, self.selections(tag, names))

    def preview(self, tag=RC2, names=(MODULE,), action='upgrade', **kwargs):
        return lifecycle.preview(*self.args(tag, names, action), **kwargs)

    def execute(self, plan, tag=RC2, names=(MODULE,), action='upgrade',
                authorization='Owner approval 017C', fetch=None, **kwargs):
        return lifecycle.execute(*self.args(tag, names, action), approved_plan=plan['plan_sha256'],
                                 authorization=authorization, fetch=fetch or self.responses.__getitem__, **kwargs)

    def assert_installed(self, tag, name=MODULE):
        locked = json.loads(self.lock_path.read_bytes())
        self.assertEqual(locked['skills'][name]['release_tag'], tag)
        self.assertEqual(locked['skills'][name]['sha256'], self.row(tag, name)['sha256'])
        files = file_bytes(self.skills / name)
        hashes = {p.as_posix(): support.sha(data) for p, data in files.items()}
        self.assertEqual(hashes, self.catalog['releases'][tag]['inventories'][name])
        local = locks.inspect_project(self.project, self.catalog, self.manifests)
        self.assertEqual(local['skills'][name]['receipt'], 'VERIFIED')
        self.assertEqual(local['skills'][name]['status'], 'MATCHED')

    def test_rc4_project_selective_candidate_migration_and_recovery(self):
        """Serve real pinned RC.4 bytes and a local staging fixture, never a simulated public release."""
        from scripts import stage_bootstrap_release as stage

        previous, candidate = 'v3.1.0-rc.4', 'v3.1.0-rc.6'
        names = tuple(row['name'] for row in self.manifests[previous]['skills'])
        self.assertEqual(len(names), 5)
        self.assertNotIn('software-architecture', names)
        assets = stage.stage_assets(support.ROOT, candidate, 'b' * 40)
        raw = assets['bootstrap-v1.json']
        self.catalog = bootstrap.discover(raw, support.sha(raw), REPO)
        current = bootstrap.validate_manifest(self.catalog, candidate, assets['packages.json'])
        self.manifests = {**self.manifests, candidate: current}
        base = f'https://github.com/{REPO}/releases/download/{candidate}/'
        api = f'https://api.github.com/repos/{REPO}/releases/tags/{candidate}'
        metadata = [{'name': k, 'size': len(v), 'browser_download_url': base + k}
                    for k, v in assets.items()]
        self.responses = {**self.responses, **{base + k: v for k, v in assets.items()},
                          api: support.encoded(dict(tag_name=candidate, draft=False,
                                                    prerelease=True, assets=metadata))}
        rules = self.project / 'AGENTS.md'
        rules.write_bytes(b'Custom local instructions')
        self.install(previous, names, rules=['AGENTS.md'])
        original = file_bytes(self.project)
        with self.assertRaises(ValueError):
            bootstrap.resolve(self.catalog, previous, ['software-architecture@0.1.0'],
                              'preview', self.responses.__getitem__)
        plan = self.preview(candidate, names)
        self.assertEqual(original, file_bytes(self.project))
        stable = self.skills / 'git-governance/SKILL.md'
        timestamp = stable.stat().st_mtime_ns
        with self.assertRaisesRegex(ValueError, 'rule impact'):
            self.execute(plan, candidate, names)
        plan = self.preview(candidate, names, rule_approval=True)
        result = self.execute(plan, candidate, names, rule_approval=True)
        self.assertEqual(result['status'], 'SUCCESS')
        self.assertEqual(stable.stat().st_mtime_ns, timestamp)
        for name in names:
            self.assert_installed(previous if name == 'git-governance' else candidate, name)
        self.assertFalse((self.skills / 'software-architecture').exists())
        self.assertEqual(rules.read_bytes(), original[Path('AGENTS.md')])

        changed = tuple(name for name in names if name != 'git-governance')
        rollback = self.preview(previous, changed, 'rollback', rule_approval=True)
        self.assertEqual(self.execute(rollback, previous, changed, 'rollback', rule_approval=True)['status'], 'SUCCESS')
        for name in names:
            self.assert_installed(previous, name)
        self.assertEqual(rules.read_bytes(), original[Path('AGENTS.md')])

    def test_exact_upgrade_and_historical_rollback(self):
        self.install()
        before = file_bytes(self.project)
        plan = self.preview()
        self.assertEqual(self.preview(), plan)
        self.assertEqual(file_bytes(self.project), before)
        with self.assertRaises(ValueError):
            self.execute(dict(plan, plan_sha256='0' * 64))
        with self.assertRaises(ValueError):
            self.execute(plan, authorization=None)
        self.assert_installed(RC1)
        self.assertEqual(self.execute(plan)['status'], 'SUCCESS')
        self.assert_installed(RC2)
        rollback = self.preview(RC1, action='rollback')
        self.assertEqual(self.execute(rollback, RC1, action='rollback')['status'], 'SUCCESS')
        self.assert_installed(RC1)

    def test_identical_release_assets_and_optional_additions(self):
        names = ('embedded-c-module', 'git-governance', 'embedded-project-init')
        self.install(RC2, names)
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in [self.lock_path, *self.skills.rglob('*')] if p.is_file()}
        plan = self.preview(RC3, names)
        report = self.execute(plan, RC3, names)
        self.assertTrue(all(item['status'] == 'UNCHANGED' for item in report['packages']))
        after = {p: (p.read_bytes(), p.stat().st_mtime_ns)
                 for p in [self.lock_path, *self.skills.rglob('*')] if p.is_file()}
        self.assertEqual(after, before)
        with self.assertRaises(ValueError):
            self.preview(RC3, ('engineering-workflow',))
        self.assertFalse((self.skills / 'engineering-workflow').exists())

    def test_freeze_survives_fresh_process_and_respects_task_completion(self):
        self.install()
        sample = support.ROOT / 'examples/workflow/w03'
        contract, state = self.project / 'contract.json', self.project / 'state.json'
        shutil.copyfile(sample / 'contract.json', contract)
        shutil.copyfile(sample / 'reviewing.json', state)
        locked = json.loads(self.lock_path.read_bytes())
        freeze.register_freeze(self.project, locked, contract, state, apply=True)
        args = [sys.executable, '-B', str(support.ROOT / 'scripts/cloud_bootstrap.py'), '--repository', REPO,
                '--catalog-file', str(CATALOG), '--catalog-sha256', self.digest, '--project', str(self.project),
                '--project-action', 'freeze']
        child = subprocess.run(args, cwd=self.project, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertIn(json.loads(contract.read_bytes())['task_id'], child.stdout)
        with self.assertRaises(ValueError):
            self.execute(self.preview())
        self.assert_installed(RC1)
        shutil.copyfile(sample / 'accepted.json', state)
        self.assertEqual(self.execute(self.preview())['status'], 'SUCCESS')
        self.assert_installed(RC2)

    def test_freeze_exception_requires_owner_and_impact(self):
        self.install()
        sample = support.ROOT / 'examples/workflow/w03'
        contract, state = self.project / 'contract.json', self.project / 'state.json'
        shutil.copyfile(sample / 'contract.json', contract)
        shutil.copyfile(sample / 'reviewing.json', state)
        freeze.register_freeze(self.project, json.loads(self.lock_path.read_bytes()), contract, state, apply=True)
        exception = {'tasks': [json.loads(contract.read_bytes())['task_id']], 'authorization': 'Owner exception',
                     'evidence_impact': 'Repeat C module quality checks.', 'session_impact': 'Reload each role.'}
        with self.assertRaises(ValueError):
            self.execute(self.preview(), exception={'tasks': exception['tasks']})
        plan = self.preview(exception=exception)
        self.assertEqual(self.execute(plan, exception=exception)['status'], 'SUCCESS')
        self.assert_installed(RC2)

    def test_rule_approval_and_post_preview_drift(self):
        rules = self.project / 'AGENTS.md'
        rules.write_text('Owner-specific review rule.', encoding='utf-8')
        self.install(rules=['AGENTS.md'])
        with self.assertRaises(ValueError):
            self.execute(self.preview())
        approved = self.preview(rule_approval=True)
        saved = rules.read_bytes()
        self.assertEqual(self.execute(approved, rule_approval=True)['status'], 'SUCCESS')
        self.assertEqual(rules.read_bytes(), saved)
        rollback = self.preview(RC1, action='rollback', rule_approval=True)
        custom = self.skills / MODULE / 'custom.txt'
        custom.write_text('owner edit', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.execute(rollback, RC1, action='rollback', rule_approval=True)
        self.assertEqual(custom.read_text(encoding='utf-8'), 'owner edit')
        self.assertEqual(json.loads(self.lock_path.read_bytes())['skills'][MODULE]['release_tag'], RC2)

    def test_preauthorized_exact_identity_and_channels(self):
        policy = self.policy('preauthorized')
        policy['grants'] = [{'skill': MODULE, 'from_sha256': self.row(RC1)['sha256'],
                             'to_sha256': self.row(RC2)['sha256'], 'from_version': '0.1.0',
                             'to_version': '0.1.1', 'release_tag': RC2, 'authorization': 'Owner allowance',
                             'compatibility_evidence': 'Approved identical C API test matrix.',
                             'condition': 'clean_managed'}]
        self.install(policy=policy)
        with self.assertRaises(ValueError):
            self.execute(self.preview(RC3), RC3, authorization=None)
        with self.assertRaises(ValueError):
            lifecycle.preview(self.project, self.catalog, self.manifests, 'upgrade', 'untrusted-tag', [MODULE+'@0.1.1'])
        self.assertEqual(self.execute(self.preview(), authorization=None)['status'], 'SUCCESS')
        self.assert_installed(RC2)

    def test_disallowed_channel_and_same_version_collision(self):
        policy = self.policy()
        policy['release_channels'] = ['stable']
        self.install(RC2, policy=policy)
        with self.assertRaises(ValueError):
            self.execute(self.preview(RC1, action='rollback'), RC1, action='rollback')
        self.assert_installed(RC2)
        altered = copy.deepcopy(self.manifests)
        target = next(item for item in altered[RC3]['skills'] if item['name'] == MODULE)
        target['sha256'] = 'f' * 64  # Controlled collision fixture, never used for a download.
        with self.assertRaises(ValueError):
            lifecycle.preview(self.project, self.catalog, altered, 'upgrade', RC3, [MODULE + '@0.1.1'])
        self.assert_installed(RC2)

    def test_network_and_lock_write_failure_preserve_approved_package(self):
        self.install()
        plan = self.preview()
        def offline(_url):
            raise OSError('simulated transport failure')
        self.assertEqual(self.execute(plan, fetch=offline)['status'], 'FAILED')
        self.assert_installed(RC1)
        original = lifecycle._commit_pin
        calls = []
        def fail_once(*args, **kwargs):
            if not calls:
                calls.append('injected write failure')
                raise OSError('simulated lock write failure')
            return original(*args, **kwargs)
        with patch.object(lifecycle, '_commit_pin', side_effect=fail_once):
            result = self.execute(plan)
        self.assertTrue(calls)
        self.assertEqual(result['status'], 'FAILED')
        self.assert_installed(RC1)

    def crash_worker(self, plan, stop_at):
        worker = multiprocessing.get_context('spawn').Process(
            target=interrupt_upgrade,
            args=(self.args(RC2, (MODULE,), 'upgrade'), plan['plan_sha256'], self.responses, stop_at))
        worker.start()
        try:
            worker.join(60)
            self.assertEqual(worker.exitcode, 73, f'Expected hard exit at {stop_at}')
        finally:
            if worker.is_alive():
                worker.terminate()
                worker.join()
            worker.close()

    def test_interrupted_inner_transaction_restores_original_package_and_receipt(self):
        self.install()
        plan = self.preview()
        self.crash_worker(plan, 'publish')
        receipt = self.skills / '.skill-dist' / (MODULE + '.json')
        self.assertFalse(receipt.exists())
        self.assertTrue((self.skills / MODULE / 'SKILL.md').is_file())
        self.assertEqual(lifecycle.recovery_status(self.project, self.catalog, self.manifests)['status'],
                         'RECOVERY_REQUIRED')
        recovered = lifecycle.recover(self.project, self.catalog, self.manifests, approved_plan=plan['plan_sha256'])
        self.assertEqual(recovered['status'], 'RECOVERED')
        self.assert_installed(RC1)

    def test_restart_after_partial_backup_cleanup(self):
        self.install()
        plan = self.preview()
        self.crash_worker(plan, 'cleanup')
        self.assertEqual(lifecycle.recovery_status(self.project, self.catalog, self.manifests)['status'],
                         'RECOVERY_REQUIRED')
        result = lifecycle.recover(self.project, self.catalog, self.manifests, approved_plan=plan['plan_sha256'])
        self.assertEqual(result['status'], 'RECOVERED')
        self.assert_installed(RC1)
        self.assertEqual(self.preview(), plan)

    def test_restart_after_interrupted_reverse_transaction(self):
        self.install()
        plan = self.preview()
        self.crash_worker(plan, 'lock')
        self.crash_worker(plan, 'recover-publish')
        self.assertEqual(lifecycle.recovery_status(self.project, self.catalog, self.manifests)['status'],
                         'RECOVERY_REQUIRED')
        result = lifecycle.recover(self.project, self.catalog, self.manifests, approved_plan=plan['plan_sha256'])
        self.assertEqual(result['status'], 'RECOVERED')
        self.assert_installed(RC1)
        self.assertEqual(self.preview(), plan)

    def test_interrupted_lock_commit_is_detected_and_recoverable(self):
        self.install()
        plan = self.preview()
        self.crash_worker(plan, 'lock')
        status = lifecycle.recovery_status(self.project, self.catalog, self.manifests)
        self.assertEqual(status['status'], 'RECOVERY_REQUIRED')
        self.assertEqual(json.loads(self.lock_path.read_bytes())['skills'][MODULE]['version'], '0.1.0')
        custom = self.skills / MODULE / 'owner-note.txt'
        custom.write_bytes(b'Preserve changes after process interruption.')
        def recover():
            return lifecycle.recover(self.project, self.catalog, self.manifests, approved_plan=plan['plan_sha256'],
                                     fetch=self.responses.__getitem__)
        self.assertEqual(recover()['status'], 'RECOVERY_REQUIRED')
        self.assertEqual(custom.read_bytes(), b'Preserve changes after process interruption.')
        custom.unlink()  # Owner removes the test conflict before retrying.
        self.assertEqual(recover()['status'], 'RECOVERED')
        self.assert_installed(RC1)


if __name__ == '__main__':
    unittest.main()
