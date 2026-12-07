"""Read-only comparison of project-approved pins and public GitHub releases."""
from collections import defaultdict
from http.client import HTTPException
import re
from zipimport import zipimporter

if __package__:
    from . import cloud_bootstrap as cloud
    from . import skill_dist_support as support
else:
    import cloud_bootstrap as cloud
    import skill_dist_support as support


def load_manifests(catalog):
    """Authenticate the original release bytes before using local metadata offline."""
    manifests = {}
    for tag in catalog['releases']:
        support.require(re.fullmatch(r'v\d+\.\d+\.\d+(?:-rc\.\d+)?', tag),
                        'VERSION: invalid catalog tag')
        if isinstance(__loader__, zipimporter):
            member = f'scripts/release_manifests/{tag}/packages.json'
            raw = __loader__.get_data(member)
        else:
            path = support.ROOT / 'tests/fixtures/bootstrap' / tag / 'packages.json'
            raw = support.safe_path(path).read_bytes()
        manifests[tag] = cloud.validate_manifest(catalog, tag, raw)
    return manifests


def published_releases(repository, fetch):
    """Page through public releases; a partial response cannot establish currency."""
    releases = {}
    page = 1
    while True:
        url = f'https://api.github.com/repos/{repository}/releases?per_page=100&page={page}'
        data = cloud.decode(fetch(url))
        support.require(isinstance(data, list) and len(data) <= 100, 'RELEASE: invalid release page')
        for item in data:
            support.require(isinstance(item, dict) and type(item.get('draft')) is bool,
                            'RELEASE: invalid release record')
            if item['draft']:
                continue
            tag = item['tag_name']
            support.require(isinstance(tag, str) and tag and tag not in releases,
                            'RELEASE: duplicate or invalid public tag')
            releases[tag] = item
        if len(data) < 100:
            return releases
        page += 1


def version_key(version):
    return tuple(int(part) for part in version.split('.'))


def release_key(tag):
    version, _, rc = tag[1:].partition('-rc.')
    return version_key(version), not bool(rc), int(rc or '0')


def available_packages(catalog, manifests, releases, policy, fetch):
    """Reuse the pinned installer checks, reading only metadata and manifests."""
    checked, packages = [], []
    for tag in sorted(catalog['releases'], key=release_key):
        pin = catalog['releases'][tag]
        if tag not in releases or pin['channel'] not in policy['release_channels']:
            continue
        tag_api = f"https://api.github.com/repos/{catalog['repository']}/releases/tags/{tag}"

        def release_fetch(url):
            if url == tag_api:
                return support.encoded(releases[tag])
            return fetch(url)

        selections = [f"{item['name']}@{item['version']}" for item in manifests[tag]['skills']]
        _, _, entries = cloud.resolve(catalog, tag, selections, pin['channel'], release_fetch)
        checked.append(tag)
        for entry in entries:
            if entry['status'] in policy['skill_channels']:
                packages.append({'name': entry['name'], 'version': entry['version'],
                                 'release_tag': tag, 'release_commit': pin['commit'],
                                 'channel': entry['status'], 'sha256': entry['sha256']})
    return checked, packages


def compare_packages(locked, packages):
    by_name = defaultdict(list)
    for entry in packages:
        by_name[entry['name']].append(entry)
    updates, conflicts, additions = [], [], []
    for name, choices in sorted(by_name.items()):
        current = locked.get(name)
        if current:
            choices = [item for item in choices
                       if version_key(item['version']) >= version_key(current['version'])]
        if not choices:
            continue
        hashes = defaultdict(set)
        if current:
            hashes[current['version']].add(current['sha256'])
        for item in choices:
            hashes[item['version']].add(item['sha256'])
        ambiguous = {version for version, values in hashes.items() if len(values) > 1}
        if ambiguous:
            conflicts.extend(item for item in choices if item['version'] in ambiguous)
            continue
        latest = max(choices, key=lambda item: (version_key(item['version']), release_key(item['release_tag'])))
        if not current:
            additions.append(latest)
        elif version_key(latest['version']) > version_key(current['version']):
            updates.append(latest)
    return updates, conflicts, additions


def could_match_channel(release, allowed):
    prerelease = release.get('prerelease')
    if type(prerelease) is not bool:
        return True
    return ('preview' if prerelease else 'stable') in allowed


def discover_updates(catalog, manifests, lock, fetch=cloud.download):
    """Lock validation belongs to project_skill_lock; discovery has no write path."""
    policy = lock['update_policy']
    result = {'status': 'FIXED', 'scope': 'approved_catalog_and_policy',
              'updates': [], 'conflicts': [], 'new_skills': [],
              'unverified_releases': [], 'checked_releases': []}
    if policy['mode'] == 'fixed':
        return result
    try:
        releases = published_releases(catalog['repository'], fetch)
        result['unverified_releases'] = sorted(releases.keys() - catalog['releases'].keys())
        checked, packages = available_packages(catalog, manifests, releases, policy, fetch)
        result['checked_releases'] = checked
        support.require(checked, 'RELEASE: no public trusted release in the allowed channels')
        updates, conflicts, additions = compare_packages(lock['skills'], packages)
        result.update(updates=updates, conflicts=conflicts, new_skills=additions)
        if conflicts:
            result['status'] = 'CONFLICT'
        elif updates:
            result['status'] = 'UPDATES_AVAILABLE'
        elif any(could_match_channel(releases[tag], policy['release_channels'])
                 for tag in result['unverified_releases']):
            result.update(status='UNKNOWN', reason='Unverified public release may contain an allowed update')
        else:
            result['status'] = 'CURRENT'
    except (OSError, HTTPException, ValueError, TypeError, KeyError) as exc:
        result.update(status='UNKNOWN', reason=str(exc))
    return result
