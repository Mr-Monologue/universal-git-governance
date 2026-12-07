"""Build deterministic standard-library-only Bootstrap zipapp; never publish it."""
import argparse
import io
import json
from pathlib import Path
import sys
import zipfile

if __package__:
    from . import skill_dist as dist
    from . import skill_dist_support as support
else:
    import skill_dist as dist
    import skill_dist_support as support

MODULES = ('cloud_bootstrap.py', 'skill_dist.py', 'skill_dist_support.py', 'markdown_checks.py',
           'project_skill_lock.py', 'skill_update_discovery.py', 'skill_freeze.py', 'skill_lifecycle.py')


def payload(root=support.ROOT, *, catalog_bytes=None, new_manifests=None):
    if catalog_bytes is None:
        catalog_bytes = (root / 'catalog/bootstrap-v1.json').read_bytes()
    files = {'__main__.py': b'from scripts.cloud_bootstrap import main\nraise SystemExit(main())\n',
             'scripts/__init__.py': b'', 'LICENSE': (root / 'LICENSE').read_bytes(),
             'catalog/bootstrap-v1.json': catalog_bytes}
    files.update({'scripts/' + name: (root / 'scripts' / name).read_bytes() for name in MODULES})
    files['scripts/workflow_state.py'] = (
        root / 'skills/engineering-workflow/scripts/validate_state.py').read_bytes()
    catalog = json.loads(catalog_bytes, object_pairs_hook=support.unique)
    for tag, pin in catalog['releases'].items():
        support.relative(tag)
        raw = (new_manifests or {}).get(tag)
        if raw is None:
            raw = (root / 'tests/fixtures/bootstrap' / tag / 'packages.json').read_bytes()
        support.require(support.sha(raw) == pin['manifest_sha256'], f'Frozen manifest mismatch: {tag}')
        files[f'scripts/release_manifests/{tag}/packages.json'] = raw
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
        for key, value in sorted(files.items()):
            info = zipfile.ZipInfo(key, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, value)
    return stream.getvalue()


def build(output):
    output = support.safe_path(output)
    data = payload()
    products = {output: data, Path(str(output) + '.sha256'):
                (support.sha(data) + '  ' + output.name + '\n').encode('utf-8')}
    for path, content in products.items():
        support.safe_path(path)
        support.require(not path.exists() or (path.is_file() and path.read_bytes() == content), 'Build output conflict')
    dirs, files = [], []
    try:
        dist.mkdirs(output.parent, dirs)
        for path, content in products.items():
            if not path.exists():
                dist.write_new(path, content, files)
    except BaseException:
        for path in reversed(files):
            support.safe_path(path).unlink()
        for path in reversed(dirs):
            support.safe_path(path).rmdir()
        raise
    return support.sha(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    print(build(args.output))
