"""Deterministic cloud protocol + isolated real package/transaction tests. No live Agent."""
import copy
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import cloud_bootstrap as cloud
from scripts import build_bootstrap as build
from scripts import skill_dist as dist
from scripts import skill_dist_support as support


FIXTURES = support.ROOT / 'tests/fixtures/bootstrap'


def frozen_release(tag):
    directory = FIXTURES / tag
    raw = (directory / 'packages.json').read_bytes()
    manifest = json.loads(raw)
    release = json.loads((directory / 'release.json').read_bytes())
    assets = {item['filename']: (FIXTURES / 'assets' / (item['sha256'] + '.blob')).read_bytes()
              for item in manifest['skills']}
    return raw, release, assets


class BootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (support.ROOT / 'catalog/bootstrap-v1.json').read_bytes()
        cls.catalog = cloud.discover(cls.raw, support.sha(cls.raw), 'Mr-Monologue/universal-git-governance')
        cls.tag = 'v3.1.0-rc.3'
        cls.manifest_bytes, cls.release, cls.packages = frozen_release(cls.tag)
        cls.manifest = json.loads(cls.manifest_bytes)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='bootstrap-isolated-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.project = self.base / 'project'
        self.project.mkdir()
        self.data = copy.deepcopy(self.catalog)
        self.assets = dict(self.packages)
        self.assets['packages.json'] = self.manifest_bytes
        self.api = copy.deepcopy(self.release)
        self.selections = [f'{i["name"]}@{i["version"]}' for i in self.manifest['skills']]

    def fetch(self, url):
        if '/releases/tags/' in url:
            return support.encoded(self.api)
        return self.assets[url.rsplit('/', 1)[-1]]

    def run_install(self, apply=False, selections=None):
        return cloud.install(self.data, self.tag, selections or self.selections, 'preview', self.project, apply, self.fetch)

    def test_historical_inventories_use_their_own_frozen_assets(self):
        for tag, version in [('v3.1.0-rc.1', '0.1.0'), ('v3.1.0-rc.2', '0.1.1')]:
            with self.subTest(tag=tag):
                raw, release, assets = frozen_release(tag)
                api_url = f"https://api.github.com/repos/{self.catalog['repository']}/releases/tags/{tag}"
                asset_url = f"https://github.com/{self.catalog['repository']}/releases/download/{tag}/"
                responses = {api_url: support.encoded(release), asset_url + 'packages.json': raw}
                responses.update({asset_url + name: data for name, data in assets.items()})
                selections = ['git-governance@3.0.0', 'embedded-c-module@' + version, 'embedded-project-init@0.1.0']
                result = cloud.install(self.data, tag, selections, 'preview', self.project, False, responses.__getitem__)
                self.assertEqual([r['skill'] + '@' + r['version'] for r in result['skills']], selections)
                for missing in ('engineering-workflow@0.1.0', 'agent-code-review@0.1.0'):
                    with self.assertRaises(ValueError):
                        cloud.install(self.data, tag, [missing], 'preview', self.project, True, responses.__getitem__)
                self.assertEqual(list(self.project.iterdir()), [])

    def test_five_package_dry_run_install_repeat_verify(self):
        before = list(self.project.iterdir())
        result = self.run_install()
        self.assertEqual(before, list(self.project.iterdir()))
        self.assertTrue(all(s['INSTALLED'] == 'NOT RUN' for s in result['skills']))
        self.run_install(True)
        result = self.run_install(True)
        self.assertTrue(all(s['result'].startswith('UNCHANGED') for s in result['skills']))
        self.assertEqual(len(result['skills']), 5)
        for name in self.catalog['releases'][self.tag]['inventories']:
            dist.verify(name, self.project / '.agents/skills')
        self.assertTrue(all(s['DISCOVERED'] == s['INVOKED'] == 'NOT RUN' for s in result['skills']))

    def test_trust_anchor_and_recommendations(self):
        for digest, repo in [('0'*64,self.catalog['repository']), (support.sha(self.raw),'other/repo')]:
            with self.assertRaises(ValueError):
                cloud.discover(self.raw,digest,repo)
        choices = cloud.recommend(self.catalog,'robotics')
        self.assertEqual(choices[0]['name'],'embedded-project-init')
        self.assertFalse(choices[0]['authorized'])
        with self.assertRaises(ValueError):
            cloud.recommend(self.catalog,'unknown')

    def test_bad_versions_skills_channels_and_assets(self):
        for selected in [['missing@1.0.0'],['git-governance@9.0.0'],[self.selections[0]]*2]:
            with self.subTest(selected=selected), self.assertRaises(ValueError):
                self.run_install(True,selected)
        with self.assertRaises(ValueError):
            cloud.resolve(self.data,self.tag,self.selections,'stable',self.fetch)
        with self.assertRaises(ValueError):
            cloud.resolve(self.data,'latest',self.selections,'preview',self.fetch)
        self.api['assets'].pop(0)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            self.run_install(True)
        self.assertEqual(list(self.project.iterdir()),[])

    def test_stable_release_is_separate_from_preview_skill_channel(self):
        tag='v3.1.0'
        data=copy.deepcopy(self.data)
        pin=data['releases'].pop(self.tag)
        pin['channel']='stable'
        manifest=copy.deepcopy(self.manifest)
        manifest['release_tag']=manifest['repository_version']=tag
        raw=support.encoded(manifest)
        pin['manifest_sha256']=support.sha(raw)
        data['releases'][tag]=pin
        api=copy.deepcopy(self.api); api['tag_name']=tag; api['prerelease']=False
        for a in api['assets']:
            a['browser_download_url']=a['browser_download_url'].replace(self.tag,tag)
            if a['name']=='packages.json': a['size']=len(raw)
        def fetch(url):
            if '/releases/tags/' in url: return support.encoded(api)
            if url.endswith('packages.json'): return raw
            return self.fetch(url)
        _,_,items=cloud.resolve(data,tag,self.selections,'stable',fetch)
        self.assertEqual({i['name'] for i in items if i['status'] == 'stable'}, {'git-governance'})
        self.assertEqual(sum(i['status'] == 'preview' for i in items), 4)
        with self.assertRaises(ValueError): cloud.resolve(data,tag,self.selections,'preview',fetch)

    def test_hash_manifest_and_download_failures_leave_project_untouched(self):
        original=dict(self.assets)
        for name in list(self.assets):
            self.assets=dict(original); self.assets[name]+=b'bad'
            with self.subTest(name=name),self.assertRaises(ValueError): self.run_install(True)
            self.assertEqual(list(self.project.iterdir()),[])
        self.assets=original
        def broken(url):
            if url.endswith('.zip'): raise OSError('download interrupted')
            return self.fetch(url)
        with self.assertRaises(OSError):
            cloud.install(self.data,self.tag,self.selections,'preview',self.project,True,broken)
        self.assertEqual(list(self.project.iterdir()),[])

    def test_existing_unknown_or_modified_files_are_preserved(self):
        target=self.project/'.agents/skills/git-governance'
        target.mkdir(parents=True); (target/'SKILL.md').write_text('private')
        with self.assertRaises(ValueError): self.run_install(True)
        self.assertEqual((target/'SKILL.md').read_text(),'private')
        self.assertFalse((target.parent/'embedded-c-module').exists())

    def test_modified_managed_content_is_not_overwritten(self):
        self.run_install(True)
        path=self.project/'.agents/skills/embedded-c-module/SKILL.md'
        path.write_bytes(b'edited')
        with self.assertRaises(ValueError): self.run_install(True)
        self.assertEqual(path.read_bytes(),b'edited')

    def test_zip_traversal_symlink_collision_and_incomplete_inventory(self):
        item=self.manifest['skills'][0]; name=item['name']
        cases=[('../escape',b'x',0o100644), (name+'/link',b'../outside',stat.S_IFLNK|0o777),
               (name+'/NUL',b'x',0o100644), (name+'/a',b'x',0o100644)]
        for path,content,mode in cases:
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w') as z:
                for key in ('SKILL.md','LICENSE'):
                    z.writestr(name+'/'+key,'minimal')
                entry=zipfile.ZipInfo(path);entry.create_system=3;entry.external_attr=mode<<16
                z.writestr(entry,content)
            payload=stream.getvalue(); changed=dict(item,sha256=support.sha(payload),size_bytes=len(payload))
            with self.subTest(path=path),self.assertRaises(ValueError):
                cloud.verified_bundle(changed,payload,self.data['releases'][self.tag]['inventories'][name])
        self.assertEqual(list(self.project.iterdir()),[])

    def test_install_interrupt_rolls_back_current_skill(self):
        original=dist.write_new
        def fail(path,content,created):
            original(path,content,created)
            if path.name=='SKILL.md': raise OSError('installation interrupted')
        with patch.object(dist,'write_new',fail),self.assertRaises(OSError): self.run_install(True)
        self.assertEqual(list(self.project.iterdir()),[])
        self.run_install(True)

    def test_batch_failure_reports_per_skill_recovery_and_rerun(self):
        original=dist.manage_bundle
        def fail(action,name,target,bundle,apply=False,root=support.ROOT):
            if apply and name=='embedded-c-module': raise OSError('second skill interrupted')
            return original(action,name,target,bundle,apply,root)
        with patch.object(dist,'manage_bundle',fail),self.assertRaises(OSError): self.run_install(True)
        dist.verify('git-governance',self.project/'.agents/skills')
        self.run_install(True)

    def test_asset_redirect_and_duplicate_metadata_rejected(self):
        self.api['assets'][0]['browser_download_url']='https://evil.invalid/package'
        with self.assertRaises(ValueError): self.run_install(True)
        with self.assertRaises(ValueError): cloud.decode(b'{"a":1,"a":2}')
        with self.assertRaises(ValueError): cloud.download('http://github.com/insecure')
        with self.assertRaises(ValueError):
            cloud.RestrictedRedirect().redirect_request(None,None,302,'',{},'https://evil.invalid/a')

    def test_expanded_size_and_case_collisions_rejected_before_install(self):
        name='git-governance'
        for names in ([name+'/SKILL.md',name+'/skill.md',name+'/LICENSE'],
                      [name+'/a',name+'/a/b',name+'/SKILL.md',name+'/LICENSE']):
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as archive:
                for key in names: archive.writestr(key,b'text')
            with self.assertRaises(ValueError): support.validate_archive(out.getvalue(),name)
        entry=zipfile.ZipInfo(name+'/huge');entry.file_size=50_000_001
        with patch.object(zipfile.ZipFile,'infolist',return_value=[entry]):
            with self.assertRaisesRegex(ValueError,'total expanded'):
                support.validate_archive(next(iter(self.packages.values())),name)

    def test_http_read_failure_and_oversize_are_reported(self):
        from http.client import IncompleteRead
        from unittest.mock import MagicMock
        response=MagicMock()
        response.__enter__.return_value=response
        response.read.return_value=b'x'*11
        opener=MagicMock();opener.open.return_value=response
        with patch.object(cloud,'LIMIT',10),patch.object(cloud,'build_opener',return_value=opener):
            with self.assertRaisesRegex(ValueError,'too large'): cloud.download('https://github.com/test')
        catalog=self.base/'catalog.json';catalog.write_bytes(self.raw)
        argv=['--repository',self.catalog['repository'],'--catalog-file',str(catalog),
              '--catalog-sha256',support.sha(self.raw),'--tag',self.tag,'--release-channel','preview',
              '--skill',self.selections[0],'--project',str(self.project),'--apply']
        with patch.object(cloud,'download',side_effect=IncompleteRead(b'partial',100)),patch('sys.stderr',new_callable=io.StringIO) as err:
            self.assertEqual(cloud.main(argv),1)
            self.assertEqual(json.loads(err.getvalue())['status'],'FAIL')
        self.assertEqual(list(self.project.iterdir()),[])

    def test_standalone_zipapp_offline_e2e_without_source_or_site_packages(self):
        artifact=self.base/'bootstrap.pyz'; build.build(artifact)
        self.assertEqual(artifact.read_bytes(),build.payload())
        catalog=self.base/'catalog.json';catalog.write_bytes(self.raw)
        fixture=self.base/'responses';fixture.mkdir()
        (fixture/'release.json').write_bytes(support.encoded(self.api))
        for key,value in self.assets.items(): (fixture/key).write_bytes(value)
        args=[sys.executable,'-I','-S','-B',str(artifact),'--repository',self.catalog['repository'],
              '--catalog-file',str(catalog),'--catalog-sha256',support.sha(self.raw),'--tag',self.tag,
              '--release-channel','preview','--project',str(self.project),'--fixture-dir',str(fixture)]
        for selected in self.selections: args+=['--skill',selected]
        for apply in (False,True,True):
            p=subprocess.run(args+(['--apply'] if apply else []),cwd=self.base,capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(p.returncode,0,p.stderr)
            report=json.loads(p.stdout); self.assertEqual(report['transport'],'SIMULATED')
            self.assertTrue(all(s['INVOKED']=='NOT RUN' for s in report['skills']))
        for item in self.manifest['skills']:
            installed = self.project / '.agents/skills' / item['name']
            files, _ = support.tree(installed)
            self.assertEqual({k: support.sha(v) for k, v in files.items()},
                             self.catalog['releases'][self.tag]['inventories'][item['name']])


if __name__=='__main__': unittest.main()
