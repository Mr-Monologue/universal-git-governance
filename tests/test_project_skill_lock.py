"""017B acceptance using historical release bytes and a temporary consumer project."""
import copy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import cloud_bootstrap as bootstrap
from scripts import skill_dist_support as support
from scripts import skill_update_discovery as discovery


RC1, RC2, RC3 = ('v3.1.0-rc.1', 'v3.1.0-rc.2', 'v3.1.0-rc.3')
CATALOG = support.ROOT / 'catalog/bootstrap-v1.json'
FIXTURES = support.ROOT / 'tests/fixtures/bootstrap'
REPO = 'Mr-Monologue/universal-git-governance'


def snapshot(root):
    return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in root.rglob('*')}


class SkillLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = CATALOG.read_bytes()
        cls.digest = support.sha(raw)
        cls.catalog = bootstrap.discover(raw, cls.digest, REPO)
        cls.manifests = {tag: json.loads((FIXTURES / tag / 'packages.json').read_bytes())
                         for tag in (RC1, RC2, RC3)}
        cls.metadata = {tag: json.loads((FIXTURES / tag / 'release.json').read_bytes())
                        for tag in cls.manifests}

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='lock-')
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.lock_file = self.project / '.agents/skills.lock.json'
        self.rules = self.project / 'AGENTS.md'
        self.rules.write_text('Use approved project rules.', encoding='utf-8')

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        argv = ['--repository', REPO, '--catalog-file', str(CATALOG), '--catalog-sha256', self.digest,
                '--project', str(self.project), *args]
        with redirect_stdout(out), redirect_stderr(err):
            result = bootstrap.main(argv)
        self.assertEqual(result, 0, err.getvalue())
        return json.loads(out.getvalue())

    def install(self, tag):
        metadata = self.metadata[tag]
        manifest = self.manifests[tag]
        source = f'https://github.com/{REPO}/releases/download/{tag}/'
        responses = {f'https://api.github.com/repos/{REPO}/releases/tags/{tag}': support.encoded(metadata),
                     source + 'packages.json': (FIXTURES / tag / 'packages.json').read_bytes()}
        selected = []
        for item in manifest['skills']:
            responses[source + item['filename']] = (FIXTURES / 'assets' / (item['sha256'] + '.blob')).read_bytes()
            selected.append(item['name'] + '@' + item['version'])
        result = bootstrap.install(self.catalog, tag, selected, 'preview', self.project, True, responses.__getitem__)
        self.assertTrue(all(item['VALIDATE'] == 'PASS' for item in result['skills']))

    def lock(self, tag, apply=False, policy='notify'):
        args = ['--project-action', 'lock', '--tag', tag, '--update-policy', policy,
                '--allow-release-channel', 'preview', '--allow-skill-channel', 'stable',
                '--allow-skill-channel', 'preview', '--rule', 'AGENTS.md']
        for item in self.manifests[tag]['skills']:
            args.extend(['--skill', item['name'] + '@' + item['version']])
        return self.cli(*args, *(['--apply'] if apply else []))['lock_action']

    def query(self, releases, *, extra=()):
        response = {f'https://api.github.com/repos/{REPO}/releases?per_page=100&page=1':
                    support.encoded([self.metadata[t] for t in releases] + list(extra))}
        for tag in releases:
            source = f'https://github.com/{REPO}/releases/download/{tag}/packages.json'
            response[source] = (FIXTURES / tag / 'packages.json').read_bytes()
        return discovery.discover_updates(self.catalog, self.manifests,
                                          json.loads(self.lock_file.read_bytes()), response.__getitem__)

    def test_rc3_lock_preview_write_and_repeat(self):
        self.install(RC3)
        before = snapshot(self.project)
        preview = self.lock(RC3)
        self.assertEqual(preview['status'], 'PREVIEW')
        self.assertEqual(snapshot(self.project), before)
        result = self.lock(RC3, apply=True)
        self.assertEqual(result['status'], 'WRITTEN')
        data = json.loads(self.lock_file.read_bytes())
        self.assertEqual(data, preview['lock'])
        self.assertEqual(data, result['lock'])
        self.assertEqual(data['repository'], REPO)
        expected = {item['name']: item for item in self.manifests[RC3]['skills']}
        self.assertEqual(set(data['skills']), set(expected))
        for name, item in data['skills'].items():
            self.assertEqual(item['version'], expected[name]['version'])
            self.assertEqual(item['channel'], expected[name]['status'])
            self.assertEqual(item['sha256'], expected[name]['sha256'])
            self.assertEqual(item['release_tag'], RC3)
            self.assertEqual(item['release_commit'], self.catalog['releases'][RC3]['commit'])
        after = snapshot(self.project)
        self.assertEqual(self.lock(RC3, apply=True)['status'], 'UNCHANGED')
        inventory = self.cli('--project-action', 'inventory')
        self.assertEqual(inventory['local']['status'], 'OK')
        self.assertEqual(inventory['cloud']['status'], 'NOT_RUN')
        self.assertEqual(inventory['runtime_evidence']['invoked'], 'NOT_RUN')
        self.assertEqual(snapshot(self.project), after)

    def test_adopt_prior_release_identical_packages_and_optional_additions(self):
        self.install(RC2)
        receipts = self.project / '.agents/skills/.skill-dist'
        for path in receipts.glob('*.json'):
            path.unlink()
        before = snapshot(self.project)
        local = self.cli('--project-action', 'inventory')['local']
        self.assertEqual(local['status'], 'UNLOCKED')
        row = local['skills']['embedded-c-module']
        self.assertEqual(row['status'], 'UNMANAGED')
        self.assertEqual(set(row['matching_releases']), {RC2, RC3, 'v3.1.0-rc.4'})
        self.assertEqual(snapshot(self.project), before)
        self.lock(RC2, apply=True)
        after = snapshot(self.project)
        stable = dict(self.metadata[RC3], tag_name='v3.0.0', prerelease=False)
        cloud = self.query([RC3, RC2], extra=[stable])
        self.assertEqual(cloud['status'], 'CURRENT')
        self.assertEqual(set(cloud['checked_releases']), {RC2, RC3})
        self.assertEqual(cloud['unverified_releases'], ['v3.0.0'])
        self.assertEqual(cloud['updates'], [])
        self.assertEqual(cloud['conflicts'], [])
        self.assertEqual({i['name'] for i in cloud['new_skills']}, {'engineering-workflow', 'agent-code-review'})
        unknown = dict(self.metadata[RC3], tag_name='v3.1.0-rc.99')
        with_unverified = self.query([RC3, RC2], extra=[unknown])
        self.assertEqual(with_unverified['status'], 'UNKNOWN')
        self.assertEqual(set(with_unverified['checked_releases']), {RC2, RC3})
        self.assertEqual(with_unverified['unverified_releases'], ['v3.1.0-rc.99'])
        self.assertEqual(with_unverified['updates'], [])
        self.assertEqual(snapshot(self.project), after)

    def test_real_rc1_to_rc2_version_update_and_fixed_policy(self):
        self.install(RC1)
        self.lock(RC1, apply=True)
        cloud = self.query([RC1, RC2])
        self.assertEqual(cloud['status'], 'UPDATES_AVAILABLE')
        self.assertEqual([(i['name'], i['version']) for i in cloud['updates']], [('embedded-c-module', '0.1.1')])
        self.assertEqual(cloud['conflicts'], [])
        self.lock(RC1, apply=True, policy='fixed')
        self.assertEqual(self.query([RC1, RC2])['status'], 'FIXED')

    def test_missing_drift_and_rule_status_are_read_only(self):
        self.install(RC3)
        self.lock(RC3, apply=True)
        root = self.project / '.agents/skills'
        (root / 'embedded-c-module/README.md').write_bytes(b'project-local edit')
        (root / 'agent-code-review').rename(self.project / 'saved-review')
        self.rules.unlink()
        before = snapshot(self.project)
        local = self.cli('--project-action', 'inventory')['local']
        self.assertEqual(local['status'], 'ATTENTION')
        self.assertEqual(local['skills']['embedded-c-module']['status'], 'DRIFT')
        self.assertEqual(local['skills']['agent-code-review']['status'], 'MISSING')
        self.assertEqual(local['rules']['AGENTS.md'], 'MISSING')
        self.assertEqual(snapshot(self.project), before)

    def test_same_version_different_digest_reports_conflict(self):
        self.install(RC2)
        self.lock(RC2, apply=True)
        lock = json.loads(self.lock_file.read_bytes())
        # Synthetic collision scenario, kept separate from public-release acceptance.
        altered = copy.deepcopy(lock['skills'])
        target = 'embedded-c-module'
        altered[target]['sha256'] = 'a' * 64
        packages = [dict(item, name=name) for name, item in altered.items()]
        updates, conflicts, _ = discovery.compare_packages(lock['skills'], packages)
        self.assertEqual(updates, [])
        self.assertEqual({item['name'] for item in conflicts}, {target})

    def test_offline_updates_preserve_verified_local_state(self):
        self.install(RC3)
        self.lock(RC3, apply=True)
        before = snapshot(self.project)
        def offline(url):
            raise OSError('simulated offline')

        discover = discovery.discover_updates
        with patch.object(discovery, 'discover_updates',
                          side_effect=lambda catalog, manifests, lock: discover(catalog, manifests, lock, offline)):
            result = self.cli('--project-action', 'updates')
        self.assertEqual(result['local']['status'], 'OK')
        self.assertEqual(result['cloud']['status'], 'UNKNOWN')
        self.assertEqual(snapshot(self.project), before)


if __name__ == '__main__':
    unittest.main()
