"""Stage immutable Preview assets from the checked-out commit. Never publish them."""
import argparse
import io
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

if __package__:
    from . import build_bootstrap, cloud_bootstrap as cloud, skill_dist_support as support
    from .validate_cloud_bootstrap import frozen_versions
else:
    import build_bootstrap
    import cloud_bootstrap as cloud
    import skill_dist_support as support
    from validate_cloud_bootstrap import frozen_versions


def stage_assets(root, tag, commit):
    support.require(re.fullmatch(r'v\d+\.\d+\.\d+-rc\.\d+', tag) and re.fullmatch('[0-9a-f]{40}', commit),
                    'Exact Preview tag and source commit required')
    catalog = support.read_json(root / 'catalog/bootstrap-v1.json')
    support.require(tag not in catalog['releases'], 'Refusing to replace an existing release')
    published = frozen_versions(root, catalog)
    assets, inventory, entries = {}, {}, []
    for name in support.catalog(root):
        bundle = support.package(name, root)
        version, channel = bundle['version'], bundle['channel']
        filename = f'{name}-{version}-{channel}.zip'
        payload = support.archive(bundle)
        digest = support.sha(payload)
        support.require(published.get((name, version), digest) == digest,
                        'Published Skill version changed: ' + name)
        assets[filename] = payload
        inventory[name] = {key: support.sha(value) for key, value in bundle['files'].items()}
        entries.append({'name': name, 'version': version, 'status': channel, 'filename': filename,
                        'size_bytes': len(payload), 'sha256': digest})

    manifest = support.encoded({'repository_version': tag, 'release_tag': tag,
                                'release_commit': commit, 'skills': entries})
    catalog['releases'][tag] = {'channel': 'preview', 'commit': commit,
                                'inventories': inventory, 'manifest_sha256': support.sha(manifest)}
    raw = support.encoded(catalog)
    cloud.discover(raw, support.sha(raw), catalog['repository'])
    cloud.validate_manifest(catalog, tag, manifest)
    assets['packages.json'] = manifest
    assets['bootstrap-v1.json'] = raw
    assets[f'cloud-bootstrap-{tag}.pyz'] = build_bootstrap.payload(
        root, catalog_bytes=raw, new_manifests={tag: manifest})
    instructions = (root / 'templates/workflow/project-deployment.md').read_text(encoding='utf-8')
    assets['deployment.md'] = instructions.replace(
        '](../../', f"](https://github.com/{catalog['repository']}/blob/{commit}/").encode('utf-8')
    assets['checksums.json'] = support.encoded({
        'schema_version': 1, 'repository': catalog['repository'], 'release_tag': tag,
        'source_commit': commit,
        'assets': {k: {'size_bytes': len(v), 'sha256': support.sha(v)} for k, v in assets.items()}})
    return assets


def stage(output, tag):
    root = support.ROOT
    output = support.safe_path(output)
    support.require(not output.exists() and output.parent.is_dir(), 'Provide a fresh staging directory')
    def git(*args):
        return subprocess.check_output(['git', '-C', str(root), *args])
    commit = git('rev-parse', 'HEAD').decode('ascii').strip()
    tracked = git('status', '--porcelain', '--untracked-files=all', '--', 'scripts').strip()
    support.require(not tracked, 'Commit the build tools before staging release bytes')
    with tempfile.TemporaryDirectory() as directory:
        snapshot = Path(directory)
        with zipfile.ZipFile(io.BytesIO(git('archive', '--format=zip', commit))) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                file = support.safe_path(snapshot / member.filename)
                support.require(file.is_relative_to(snapshot) and (member.external_attr >> 16) & 0o170000
                                in (0, 0o100000), 'Unsafe source archive member')
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(archive.read(member))
        assets = stage_assets(snapshot, tag, commit)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        pending = Path(directory) / 'assets'
        pending.mkdir()
        for filename, payload in assets.items():
            (pending / filename).write_bytes(payload)
        pending.rename(output)
    print('source_commit:', commit)
    print('checksums.json SHA-256:', support.sha(assets['checksums.json']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--tag', required=True)
    args = parser.parse_args()
    try:
        stage(args.output, args.tag)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
