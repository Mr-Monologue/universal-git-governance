"""Workflow lifecycle admission using isolated consumer projects and frozen releases."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import build_bootstrap, cloud_bootstrap as cloud, project_skill_lock as locks
from scripts import skill_dist as dist, skill_dist_support as support, skill_freeze as freeze
from scripts import skill_lifecycle as lifecycle, skill_update_discovery as discovery


RC1, RC2, RC3 = ('v3.1.0-rc.1', 'v3.1.0-rc.2', 'v3.1.0-rc.3')
NAME = 'embedded-c-module'
SOURCE = support.ROOT / 'catalog/bootstrap-v1.json'
FIXTURES = support.ROOT / 'tests/fixtures/bootstrap'
REPO = 'Mr-Monologue/universal-git-governance'
SAMPLE = support.ROOT / 'examples/workflow/w03'


def snapshot(root):
    return {path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None
            for path in root.rglob('*')}


class LifecyclePreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runtime = tempfile.TemporaryDirectory(prefix='wf-runtime-')
        cls.addClassCleanup(runtime.cleanup)
        root = Path(runtime.name)
        cls.runner = root / 'cloud-bootstrap.pyz'
        cls.runner_sha = build_bootstrap.build(cls.runner)
        installation = root / '.agents/skills'
        dist.manage('install', 'engineering-workflow', installation, True)
        cls.entry = installation / 'engineering-workflow/scripts/preflight.py'
        raw = SOURCE.read_bytes()
        cls.catalog_sha = support.sha(raw)
        cls.catalog = cloud.discover(raw, cls.catalog_sha, REPO)
        cls.manifests = discovery.load_manifests(cls.catalog)
        cls.releases = []
        cls.responses = {}
        for tag in (RC1, RC2, RC3):
            metadata = (FIXTURES / tag / 'release.json').read_bytes()
            cls.releases.append(json.loads(metadata))
            cls.responses[f'https://api.github.com/repos/{REPO}/releases/tags/{tag}'] = metadata
            source = f'https://github.com/{REPO}/releases/download/{tag}/'
            cls.responses[source + 'packages.json'] = (FIXTURES / tag / 'packages.json').read_bytes()
            module = cls.row(tag)
            cls.responses[source + module['filename']] = (FIXTURES / 'assets' / (module['sha256'] + '.blob')).read_bytes()
        cls.responses[f'https://api.github.com/repos/{REPO}/releases?per_page=100&page=1'] = support.encoded(cls.releases)

    @classmethod
    def row(cls, tag):
        return next(item for item in cls.manifests[tag]['skills'] if item['name'] == NAME)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='wf-project-')
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.runner_dir = self.project / '.agents/bootstrap'
        self.runner_dir.mkdir(parents=True)
        shutil.copyfile(self.runner, self.runner_dir / 'cloud-bootstrap.pyz')
        shutil.copyfile(SOURCE, self.runner_dir / 'bootstrap-v1.json')
        self.contract = self.project / 'contract.json'
        self.state = self.project / 'state.json'
        shutil.copyfile(SAMPLE / 'contract.json', self.contract)
        shutil.copyfile(SAMPLE / 'reviewing.json', self.state)
        self.task_id = json.loads(self.contract.read_bytes())['task_id']
        self.lock_file = self.project / '.agents/skills.lock.json'

    def install(self, tag):
        selected = NAME + '@' + self.row(tag)['version']
        cloud.install(self.catalog, tag, [selected], 'preview', self.project, True, self.responses.__getitem__)

    def set_lock(self, tag, mode):
        channels = ['preview']
        if mode in ('controlled', 'preauthorized'):
            policy = {'mode': mode, 'release_channels': channels, 'skill_channels': channels}
            if mode == 'preauthorized':
                policy['grants'] = [{'skill': NAME, 'from_version': '0.1.0', 'to_version': '0.1.1',
                                     'from_sha256': self.row(RC1)['sha256'], 'to_sha256': self.row(RC2)['sha256'],
                                     'release_tag': RC3, 'authorization': 'Approved RC.1 to RC.3 migration',
                                     'condition': 'clean_managed', 'compatibility_evidence': 'RC.2 host tests'}]
            return locks.prepare_lock(self.project, self.catalog, self.manifests, tag, [NAME],
                                      policy_spec=policy, apply=True)['lock']
        return locks.prepare_lock(self.project, self.catalog, self.manifests, tag, [NAME], mode,
                                  channels, channels, apply=True)['lock']

    def profile(self, role='Implementer', tag=RC1):
        fields = {'Implementer': ['contract', 'domain', 'standards', 'tools'],
                  'Reviewer': ['contract', 'scope', 'independence', 'budget'],
                  'Orchestrator': ['workflow', 'git', 'domain', 'coordination']}[role]
        return {'task_id': self.task_id, 'session': 'acceptance-session', 'role': role,
                'capabilities': {k: {'result': 'PASS', 'evidence': 'test role record'} for k in fields},
                'skills': [{'name': NAME, 'version': self.row(tag)['version'], 'required_levels': ['INSTALLED']}]}

    def check(self, profile, event='start', code=0):
        # Put the test profile outside the project we compare for read-only admission.
        with tempfile.TemporaryDirectory(prefix='wf-input-') as tmp:
            path = Path(tmp) / 'profile.json'
            path.write_bytes(support.encoded(profile))
            argv = [sys.executable, '-I', '-S', '-B', str(self.entry), str(path), '--project', str(self.project),
                    '--event', event, '--offline', '--json', '--runner-sha256', self.runner_sha,
                    '--catalog-sha256', self.catalog_sha]
            result = subprocess.run(argv, cwd=tmp, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_installed_entry_start_and_offline_are_read_only(self):
        self.install(RC3)
        self.set_lock(RC3, 'notify')
        before = snapshot(self.project)
        report = self.check(self.profile(tag=RC3))
        self.assertTrue(report['ready'])
        self.assertEqual(report['lifecycle']['cloud']['status'], 'UNKNOWN')
        self.assertEqual(snapshot(self.project), before)

    def test_frozen_role_handover_requires_matching_baseline(self):
        self.install(RC1)
        lock = self.set_lock(RC1, 'notify')
        freeze.register_freeze(self.project, lock, self.contract, self.state, apply=True)
        before = snapshot(self.project)
        original = self.check(self.profile())['lifecycle']['freeze_sha256']
        for event, role in [('resume', 'Implementer'), ('handover', 'Reviewer')]:
            with self.subTest(event=event):
                profile = dict(self.profile(role), freeze_sha256=original)
                report = self.check(profile, event)
                self.assertTrue(report['ready'])
                self.assertEqual(report['lifecycle']['freeze'], 'FROZEN')
        mismatch = dict(self.profile('Reviewer'), freeze_sha256=original)
        mismatch['skills'][0]['evidence'] = {'INVOKED': {'result': 'PASS', 'reference': 'sample session',
            'session': mismatch['session'], 'version': '0.1.1', 'path': str(self.project / '.agents/skills' / NAME)}}
        self.assertFalse(self.check(mismatch, 'handover', code=1)['ready'])
        self.assertFalse(self.check(self.profile(), 'complete', code=1)['ready'])
        self.assertEqual(snapshot(self.project), before)
        shutil.copyfile(SAMPLE / 'accepted.json', self.state)
        handoff = dict(self.profile(), freeze_sha256=original)
        for event in ('complete', 'switch'):
            self.assertFalse(self.check(self.profile(), event, code=1)['ready'])
        done = self.check(handoff, 'complete')
        self.assertIn('stop', [item['action'] for item in done['lifecycle']['actions']])
        self.assertEqual(self.check(handoff, 'switch')['lifecycle']['freeze'], 'CLEAR')
        with tempfile.TemporaryDirectory(prefix='wf-handover-') as tmp:
            second = Path(tmp)
            shutil.copytree(self.runner_dir, second / '.agents/bootstrap')
            shutil.copyfile(self.contract, second / 'contract.json')
            shutil.copyfile(SAMPLE / 'reviewing.json', second / 'state.json')
            with mock.patch.object(self, 'project', second):
                self.install(RC2)
                second_lock = self.set_lock(RC2, 'notify')
                handoff = dict(self.profile('Reviewer', RC2), freeze_sha256=original)
                self.assertFalse(self.check(handoff, 'handover', code=1)['ready'])
                freeze.register_freeze(second, second_lock, second / 'contract.json', second / 'state.json', apply=True)
                report = self.check(handoff, 'handover', code=1)
                self.assertFalse(report['ready'])
                self.assertNotEqual(original, self.check(self.profile(tag=RC2))['lifecycle']['freeze_sha256'])
                shutil.copyfile(SAMPLE / 'accepted.json', second / 'state.json')
                for event in ('complete', 'switch'):
                    report = self.check(handoff, event, code=1)
                    self.assertFalse(report['ready'])
                    self.assertTrue(any('freeze_sha256' in message for message in report['gaps']))

    def test_registration_checks_all_locked_packages_while_resume_checks_role(self):
        self.install(RC1)
        self.set_lock(RC1, 'fixed')
        git_row = next(s for s in self.manifests[RC1]['skills'] if s['name'] == 'git-governance')
        uri = f"https://github.com/{REPO}/releases/download/{RC1}/{git_row['filename']}"
        responses = dict(self.responses)
        responses[uri] = (FIXTURES / 'assets' / (git_row['sha256'] + '.blob')).read_bytes()
        cloud.install(self.catalog, RC1, ['git-governance@3.0.0'], 'preview', self.project, True, responses.__getitem__)
        lock = locks.prepare_lock(self.project, self.catalog, self.manifests, RC1, ['git-governance'], apply=True)['lock']
        installed = self.project / '.agents/skills/git-governance'
        parked = self.project / 'parked-git'
        installed.rename(parked)
        before = snapshot(self.project)
        result = self.check(self.profile(), code=1)
        self.assertTrue(any('git-governance' in gap for gap in result['gaps']))
        self.assertNotIn('register_freeze', [action['action'] for action in result['lifecycle']['actions']])
        self.assertEqual(snapshot(self.project), before)
        parked.rename(installed)
        freeze.register_freeze(self.project, lock, self.contract, self.state, apply=True)
        anchor = self.check(self.profile())['lifecycle']['freeze_sha256']
        installed.rename(parked)
        self.assertTrue(self.check(dict(self.profile(), freeze_sha256=anchor), 'resume')['ready'])

    def assess_updates(self, profile, responses):
        path = self.entry.with_name('lifecycle_preflight.py')
        spec = importlib.util.spec_from_file_location('installed_lifecycle_preflight', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        report = {'actions': []}
        gaps = []
        lock = json.loads(self.lock_file.read_bytes())
        with module.verified_runner(self.project, self.runner_sha, self.catalog_sha) as run:
            def execute(action, *selection):
                if action == 'updates':
                    result = discovery.discover_updates(self.catalog, self.manifests, lock, responses.__getitem__)
                    return {'cloud': result}
                return run(action, *selection)
            module.assess(self.project, profile, 'start', False, execute, report, gaps)
        self.assertEqual(gaps, [])
        return report

    def test_policy_decisions_and_real_preauthorized_execution(self):
        self.install(RC1)
        for policy, expected in [('fixed', None), ('notify', 'inform_update'),
                                 ('controlled', 'request_owner'), ('preauthorized', 'delegate_upgrade')]:
            with self.subTest(policy=policy):
                self.set_lock(RC1, policy)
                rule = self.project / 'AGENTS.md'
                if policy == 'controlled':
                    rule.write_bytes(b'Custom approval policy remains with Owner.')
                before = snapshot(self.project)
                report = self.assess_updates(self.profile('Orchestrator'), self.responses)
                self.assertEqual(snapshot(self.project), before)
                recommendations = [item for item in report['actions'] if item.get('skill') == NAME]
                if policy == 'fixed':
                    self.assertEqual(report['cloud']['status'], 'FIXED')
                    self.assertEqual(recommendations, [])
                    continue
                self.assertEqual([item['action'] for item in recommendations], [expected])
                if policy == 'controlled':
                    intent = recommendations[0]
                    preview = lifecycle.preview(self.project, self.catalog, self.manifests, 'upgrade', RC3,
                                                [NAME + '@0.1.1'])
                    self.assertEqual(intent['plan_sha256'], preview['plan_sha256'])
                    self.assertEqual(intent['plan'], preview['plan'])
                    self.assertTrue(intent['rule_impact']['approval_required'])
                    self.assertIn('AGENTS.md', intent['rule_impact']['rule_files'])
                    rule.unlink()
                if policy == 'preauthorized':
                    intent = recommendations[0]
                    self.assertEqual(intent['executor'], 'Implementer')
                    self.assertEqual(intent['target']['release_tag'], RC3)
                    done = lifecycle.execute(self.project, self.catalog, self.manifests, 'upgrade', RC3,
                                             [NAME + '@0.1.1'], approved_plan=intent['plan_sha256'],
                                             fetch=self.responses.__getitem__)
                    self.assertEqual(done['status'], 'SUCCESS')
                    local = locks.inspect_project(self.project, self.catalog, self.manifests)
                    self.assertEqual(local['status'], 'OK')
                    self.assertEqual(local['lock']['skills'][NAME]['sha256'], self.row(RC3)['sha256'])
                    self.assertEqual(local['skills'][NAME]['receipt'], 'VERIFIED')

    def test_unknown_prerelease_does_not_block_local_or_offer_untrusted_install(self):
        self.install(RC3)
        self.set_lock(RC3, 'notify')
        responses = dict(self.responses)
        releases = self.releases + [dict(self.releases[-1], tag_name='v3.1.0-rc.99')]
        responses[f'https://api.github.com/repos/{REPO}/releases?per_page=100&page=1'] = support.encoded(releases)
        before = snapshot(self.project)
        report = self.assess_updates(self.profile(tag=RC3), responses)
        self.assertEqual(report['cloud']['status'], 'UNKNOWN')
        self.assertEqual(report['cloud']['unverified_releases'], ['v3.1.0-rc.99'])
        self.assertFalse(any(item['action'] == 'delegate_upgrade' for item in report['actions']))
        self.assertEqual(snapshot(self.project), before)

    def test_interrupted_transaction_refers_operator_to_recovery(self):
        self.install(RC1)
        self.set_lock(RC1, 'controlled')
        unknown = self.project / '.agents/skills/.skill-dist/unknown-owner-file'
        unknown.write_bytes(b'Keep for manual inspection.')
        before = snapshot(self.project)
        stranded = self.check(self.profile(), code=1)
        self.assertNotIn('recover', [a['action'] for a in stranded['lifecycle']['actions']])
        self.assertTrue(any('operation-status' in gap for gap in stranded['gaps']))
        self.assertEqual(snapshot(self.project), before)
        unknown.unlink()
        args = (self.project, self.catalog, self.manifests, 'upgrade', RC2, [NAME + '@0.1.1'])
        plan = lifecycle.preview(*args)
        with mock.patch.object(lifecycle, '_commit_pin', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            lifecycle.execute(*args, approved_plan=plan['plan_sha256'], authorization='Owner approval',
                              fetch=self.responses.__getitem__)
        before = snapshot(self.project)
        report = self.check(self.profile(), code=1)
        self.assertFalse(report['ready'])
        recovery, = [item for item in report['lifecycle']['actions'] if item['action'] == 'recover']
        self.assertEqual(recovery['plan_sha256'], plan['plan_sha256'])
        op = lifecycle.recovery_status(self.project, self.catalog, self.manifests)
        self.assertEqual([recovery['operation_id']], op['pending'])
        self.assertEqual(snapshot(self.project), before)

    def test_legacy_project_and_explicit_deployment_gap(self):
        self.install(RC3)
        profile = self.profile(tag=RC3)
        row = self.row(RC3)
        profile['skills'][0].update(archive=str(FIXTURES / 'assets' / (row['sha256'] + '.blob')), sha256=row['sha256'])
        self.assertTrue(self.check(profile)['ready'])
        self.set_lock(RC3, 'fixed')
        (self.runner_dir / 'cloud-bootstrap.pyz').unlink()
        before = snapshot(self.project)
        report = self.check(profile, code=2)
        self.assertFalse(report['ready'])
        self.assertIn('deploy_runner', [item['action'] for item in report['lifecycle']['actions']])
        self.assertEqual(snapshot(self.project), before)


if __name__ == '__main__':
    unittest.main()
