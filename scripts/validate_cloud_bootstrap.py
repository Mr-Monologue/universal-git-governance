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


def validate():
    raw = (support.ROOT / 'catalog/bootstrap-v1.json').read_bytes()
    data = cloud.discover(raw, support.sha(raw), 'Mr-Monologue/universal-git-governance')
    local = support.catalog()
    pin = data['releases']['v3.1.0-rc.3']
    support.require(pin['inventories'].keys() == local.keys(), 'Incomplete RC.3 inventory')
    for name, item in local.items():
        support.require(data['skills'][name]['channel'] == item['channel'], 'Catalog channel drift')
        bundle = support.package(name)
        support.require({key: support.sha(value) for key, value in bundle['files'].items()} == pin['inventories'][name],
                        'Pinned release inventory differs from current Skill: update explicitly, never silently')
    support.require(build.payload() == build.payload(), 'Non-deterministic bootstrap zipapp')
    print('PASS: Bootstrap v1 catalog, RC.3 five-package inventory, channels and deterministic standalone runner')


if __name__ == '__main__':
    try:
        validate()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        sys.exit(1)
