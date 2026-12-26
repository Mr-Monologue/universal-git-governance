"""Check the directed trust chain for an unpublished candidate, using fixed fixture identities."""
import json
import zipfile
from io import BytesIO
import unittest

from scripts import cloud_bootstrap as cloud
from scripts import skill_dist_support as support
from scripts import stage_bootstrap_release as stage


class StagingTests(unittest.TestCase):
    def test_new_candidate_does_not_change_historical_releases_or_same_version_assets(self):
        tag = 'v3.1.0-rc.6'
        commit = 'a' * 40  # Protocol fixture, never a release or source commit claim.
        assets = stage.stage_assets(support.ROOT, tag, commit)
        raw = assets['bootstrap-v1.json']
        catalog = cloud.discover(raw, support.sha(raw), 'Mr-Monologue/universal-git-governance')
        historical = support.read_json(support.ROOT / 'catalog/bootstrap-v1.json')
        self.assertEqual(historical['releases'], {k: v for k, v in catalog['releases'].items() if k != tag})
        current = cloud.validate_manifest(catalog, tag, assets['packages.json'])
        self.assertEqual(current['release_commit'], commit)
        previous = support.read_json(support.ROOT / 'tests/fixtures/bootstrap/v3.1.0-rc.3/packages.json')
        old = {item['name']: item for item in previous['skills']}
        changed = {'engineering-workflow': '0.1.3', 'agent-code-review': '0.1.2',
                   'embedded-c-module': '0.1.3', 'embedded-project-init': '0.1.1'}
        self.assertEqual({item['name'] for item in current['skills']}, set(old) | {'software-architecture'})
        for item in current['skills']:
            if item['name'] == 'software-architecture':
                self.assertEqual(item['version'], '0.1.0')
                self.assertEqual(item['sha256'], support.sha(assets[item['filename']]))
            elif item['name'] in changed:
                self.assertEqual(item['version'], changed[item['name']])
                self.assertNotEqual(item['sha256'], old[item['name']]['sha256'])
            else:
                self.assertEqual(item, old[item['name']])
        with zipfile.ZipFile(BytesIO(assets[f'cloud-bootstrap-{tag}.pyz'])) as runner:
            self.assertEqual(runner.read('catalog/bootstrap-v1.json'), raw)
            self.assertEqual(runner.read(f'scripts/release_manifests/{tag}/packages.json'), assets['packages.json'])
        checksums = json.loads(assets['checksums.json'])
        self.assertEqual(checksums['assets'], {
            k: {'size_bytes': len(v), 'sha256': support.sha(v)} for k, v in assets.items() if k != 'checksums.json'})
