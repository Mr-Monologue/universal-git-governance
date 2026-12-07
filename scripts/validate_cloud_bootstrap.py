"""Read-only Bootstrap Catalog drift and deterministic runner validation."""
import sys
if __package__:
    from . import cloud_bootstrap as cloud
    from . import build_bootstrap as build
    from . import skill_dist_support as support
else:
    import cloud_bootstrap as cloud
    import build_bootstrap as build
    import skill_dist_support as support


def frozen_versions(root, data):
    directory = root / 'tests/fixtures/bootstrap'
    versions = {}
    for tag, pin in data['releases'].items():
        raw = (directory / tag / 'packages.json').read_bytes()
        manifest = cloud.validate_manifest(data, tag, raw)
        for item in manifest['skills']:
            name = item['name']
            payload = (directory / 'assets' / (item['sha256'] + '.blob')).read_bytes()
            cloud.verified_bundle(item, payload, pin['inventories'][name])
            identity = (name, item['version'])
            support.require(versions.setdefault(identity, item['sha256']) == item['sha256'],
                            'Published version has conflicting digests: ' + name)
    return versions


def validate():
    raw = (support.ROOT / 'catalog/bootstrap-v1.json').read_bytes()
    data = cloud.discover(raw, support.sha(raw), 'Mr-Monologue/universal-git-governance')
    versions = frozen_versions(support.ROOT, data)
    for name, item in support.catalog().items():
        support.require(data['skills'][name]['channel'] == item['channel'], 'Catalog channel drift')
        bundle = support.package(name)
        published = versions.get((name, bundle['version']))
        if published:
            support.require(support.sha(support.archive(bundle)) == published,
                            'Published Skill version changed: ' + name)
    support.require(build.payload() == build.payload(), 'Non-deterministic bootstrap zipapp')
    print('PASS: historical assets, published version identities and deterministic standalone runner')


if __name__ == '__main__':
    try:
        validate()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        sys.exit(1)
