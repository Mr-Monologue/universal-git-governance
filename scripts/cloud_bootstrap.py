"""Pinned Cloud Bootstrap v1. No remote code execution; installation requires --apply."""
import argparse
import json
from http.client import HTTPException
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
import zipfile

sys.dont_write_bytecode = True
if __package__:
    from . import skill_dist as dist
    from . import skill_dist_support as support
else:
    import skill_dist as dist
    import skill_dist_support as support

require = support.require
LIMIT = 50_000_000


class RestrictedRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        require(parsed.scheme == 'https' and parsed.hostname in
                ('github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'),
                'SOURCE: untrusted redirect')
        require(not parsed.username and not parsed.password and parsed.port in (None, 443),
                'SOURCE: redirect credentials/port')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url):
    parsed = urlparse(url)
    require(parsed.scheme == 'https' and parsed.hostname in
            ('api.github.com', 'github.com', 'raw.githubusercontent.com'), 'SOURCE: untrusted URL')
    require(not parsed.username and not parsed.password and parsed.port in (None, 443), 'SOURCE: invalid URL')
    request = Request(url, headers={'User-Agent': 'Engineering-System-Bootstrap-v1'})
    with build_opener(RestrictedRedirect()).open(request, timeout=30) as response:
        payload = response.read(LIMIT + 1)
    require(len(payload) <= LIMIT, 'DOWNLOAD: response too large')
    return payload


def decode(payload):
    require(len(payload) <= LIMIT, 'SCHEMA: oversized JSON')
    return json.loads(payload.decode('utf-8'), object_pairs_hook=support.unique)


def digest(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value)


def discover(payload, expected_sha, repository):
    require(digest(expected_sha) and support.sha(payload) == expected_sha, 'HASH: catalog mismatch')
    require(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository), 'SOURCE: repository required')
    data = decode(payload)
    require(isinstance(data, dict), 'SCHEMA: catalog must be an object')
    require(data.get('schema_version') == 1 and type(data['schema_version']) is int
            and data.get('repository') == repository, 'SCHEMA: catalog/repository mismatch')
    require(isinstance(data.get('skills'), dict) and data['skills']
            and data['skills'].keys() <= support.EXPECTED.keys(), 'SCHEMA: unknown/empty Skills')
    require(isinstance(data.get('releases'), dict) and data['releases']
            and isinstance(data.get('recommendations'), dict), 'SCHEMA: releases/recommendations missing')
    for name, skill in data['skills'].items():
        require(isinstance(skill, dict), 'SCHEMA: invalid Skill')
        require(skill['channel'] == support.EXPECTED[name][1], 'CHANNEL: Skill mismatch')
        require(isinstance(skill['description'], str) and isinstance(skill['compatibility'], dict),
                'SCHEMA: description/compatibility missing')
    for tag, pin in data['releases'].items():
        require(isinstance(pin, dict) and digest(pin.get('manifest_sha256')), 'SCHEMA: manifest hash required')
        require(isinstance(pin.get('inventories'), dict)
                and pin['inventories']
                and pin['inventories'].keys() <= data['skills'].keys(), 'SCHEMA: unknown/empty release inventory')
        for inventory in pin['inventories'].values():
            require(isinstance(inventory, dict) and {'SKILL.md', 'LICENSE'} <= inventory.keys(),
                    'SCHEMA: incomplete inventory')
            for key, value in inventory.items():
                support.relative(key)
                require(digest(value), 'SCHEMA: invalid inventory hash')
    for profile, names in data['recommendations'].items():
        require(isinstance(profile, str) and isinstance(names, list)
                and set(names) <= set(data['skills']), 'SCHEMA: unknown recommendation')
    return data


def recommend(catalog, profile):
    require(profile in catalog['recommendations'], 'SELECTION: unknown project type')
    return [{'name': name, 'reason': catalog['skills'][name]['description'], 'authorized': False}
            for name in catalog['recommendations'][profile]]


def validate_manifest(catalog, tag, raw):
    """Validate pinned release bytes for both offline locks and GitHub resolution."""
    pin = catalog['releases'][tag]
    require(support.sha(raw) == pin['manifest_sha256'], 'HASH: manifest mismatch')
    require(bool(re.fullmatch(r'[0-9a-f]{40}', pin['commit'])), 'SCHEMA: invalid release commit')
    require(pin['channel'] in ('preview', 'stable') and
            bool('-rc.' in tag) == (pin['channel'] == 'preview'), 'CHANNEL: tag/channel mismatch')
    manifest = decode(raw)
    require(manifest['release_tag'] == tag and manifest['repository_version'] == tag
            and manifest['release_commit'] == pin['commit'], 'VERSION: manifest release mismatch')
    entries = {}
    for item in manifest['skills']:
        name = item['name']
        require(name in catalog['skills'] and name not in entries, 'SCHEMA: unknown/duplicate package')
        require(re.fullmatch(r'\d+\.\d+\.\d+', item['version']), 'VERSION: invalid Skill version')
        require(item['status'] == catalog['skills'][name]['channel'], 'CHANNEL: package mismatch')
        require(item['filename'] == f'{name}-{item["version"]}-{item["status"]}.zip', 'ASSET: filename mismatch')
        require(digest(item['sha256']) and type(item['size_bytes']) is int
                and 0 < item['size_bytes'] <= LIMIT, 'SCHEMA: invalid package hash/size')
        entries[name] = item
    require(set(entries) == set(pin['inventories']), 'ASSET: incomplete package manifest')
    return manifest


def resolve(catalog, tag, selections, release_channel, fetch=download):
    require(re.fullmatch(r'v\d+\.\d+\.\d+(?:-rc\.\d+)?', tag or ''), 'VERSION: explicit release tag required')
    require(tag in catalog['releases'], 'VERSION: unapproved release tag')
    pin = catalog['releases'][tag]
    require(release_channel in ('stable', 'preview') and pin['channel'] == release_channel,
            'CHANNEL: release channel mismatch')
    require(bool(re.fullmatch(r'[0-9a-f]{40}', pin['commit'])), 'SCHEMA: invalid release commit')
    require(bool('-rc.' in tag) == (release_channel == 'preview'), 'CHANNEL: tag/channel mismatch')
    repo = catalog['repository']
    base = f'https://github.com/{repo}/releases/download/{tag}/'
    release = decode(fetch(f'https://api.github.com/repos/{repo}/releases/tags/{tag}'))
    require(release['tag_name'] == tag and release['draft'] is False
            and release['prerelease'] is (release_channel == 'preview'), 'RELEASE: GitHub state mismatch')
    assets = {}
    for asset in release['assets']:
        name = asset['name']
        support.relative(name)
        require('/' not in name and name not in assets, 'ASSET: duplicate/invalid filename')
        require(asset['browser_download_url'] == base + name, 'SOURCE: asset URL mismatch')
        assets[name] = asset
    require('packages.json' in assets, 'ASSET: packages.json missing')
    raw = fetch(base + 'packages.json')
    require(len(raw) == assets['packages.json']['size'], 'HASH: manifest size mismatch')
    manifest = validate_manifest(catalog, tag, raw)
    entries = {item['name']: item for item in manifest['skills']}
    for item in entries.values():
        asset = assets.get(item['filename'])
        require(asset and asset['size'] == item['size_bytes'], 'ASSET: incomplete release')
        if asset.get('digest') is not None:
            require(asset['digest'] == 'sha256:' + item['sha256'], 'HASH: GitHub asset digest mismatch')
    require(selections and len({s.split('@')[0] for s in selections}) == len(selections),
            'SELECTION: empty/duplicate selection')
    chosen = []
    for selection in selections:
        parts = selection.split('@')
        require(len(parts) == 2, 'SELECTION: use Skill@exact-version')
        require(parts[0] in entries, f'SELECTION: {parts[0]} unavailable in {tag}')
        item = entries[parts[0]]
        require(parts[1] == item['version'], 'VERSION: Skill version mismatch')
        chosen.append(item)
    return pin, base, chosen


def verified_bundle(item, payload, inventory):
    require(len(payload) == item['size_bytes'] and support.sha(payload) == item['sha256'], 'HASH: package mismatch')
    files = support.validate_archive(payload, item['name'])
    require({key: support.sha(value) for key, value in files.items()} == inventory,
            'INCOMPLETE: package inventory mismatch')
    dirs = sorted({str(p) for key in files for p in PurePosixPath(key).parents if str(p) != '.'})
    return {'name': item['name'], 'version': item['version'], 'channel': item['status'],
            'files': files, 'dirs': dirs}


def install(catalog, tag, selections, release_channel, project, apply=False, fetch=download):
    project = support.safe_path(project)
    require(project.is_dir(), 'TARGET: existing isolated/authorized project required')
    target = project / '.agents' / 'skills'
    pin, base, items = resolve(catalog, tag, selections, release_channel, fetch)
    bundles = [verified_bundle(item, fetch(base + item['filename']), pin['inventories'][item['name']])
               for item in items]
    # All downloads, inventories and target conflicts are checked before the first mutation.
    plans = [dist.manage_bundle('install', b['name'], target, b, False) for b in bundles]
    results = []
    for bundle, plan in zip(bundles, plans):
        result = dist.manage_bundle('install', bundle['name'], target, bundle, True) if apply else plan
        if apply:
            dist.verify(bundle['name'], target)
        results.append({'skill': bundle['name'], 'version': bundle['version'], 'result': result,
                        'INSTALLED': 'PASS' if apply else 'NOT RUN',
                        'VALIDATE': 'PASS' if apply else 'NOT RUN',
                        'DISCOVERED': 'NOT RUN', 'INVOKED': 'NOT RUN', 'FUNCTIONALLY_VERIFIED': 'NOT RUN'})
    return {'protocol': 1, 'repository': catalog['repository'], 'release_tag': tag,
            'release_commit': pin['commit'], 'release_channel': release_channel,
            'skills': results, 'transaction_scope': 'per-skill; rerun after reviewing partial completion'}


def fixture_fetch(directory, repository, tag):
    """Explicit offline fixture transport. Never claim this is a live GitHub response."""
    directory = support.safe_path(directory)
    base = f'https://github.com/{repository}/releases/download/{tag}/'
    api = f'https://api.github.com/repos/{repository}/releases/tags/{tag}'
    def fetch(url):
        if url == api:
            return support.safe_path(directory / 'release.json').read_bytes()
        require(url.startswith(base), 'SOURCE: unexpected fixture request')
        key = url[len(base):]
        support.relative(key)
        require('/' not in key, 'SOURCE: invalid fixture filename')
        return support.safe_path(directory / key).read_bytes()
    return fetch


def lifecycle_report(args, catalog, manifests):
    if __package__:
        from . import skill_freeze as freeze, skill_lifecycle as lifecycle
        from . import project_skill_lock as locks
    else:
        import skill_freeze as freeze
        import skill_lifecycle as lifecycle
        import project_skill_lock as locks

    action = args.project_action
    if action == 'operation-status' or (action == 'recover' and not args.apply):
        return lifecycle.recovery_status(args.project, catalog, manifests)
    if action == 'recover':
        return lifecycle.recover(args.project, catalog, manifests, approved_plan=args.approved_plan)
    if action == 'freeze':
        local = locks.inspect_project(args.project, catalog, manifests)
        require(local['lock'], 'FREEZE: project lock required')
        if args.task_contract is None:
            return freeze.inspect_freezes(args.project, local['lock'])
        require(local['status'] == 'OK' and all(
            local['skills'][name]['status'] == 'MATCHED' for name in local['lock']['skills']),
            'FREEZE: verify locked installations and receipts before registration')
        return freeze.register_freeze(args.project, local['lock'], args.task_contract,
                                      args.task_state, apply=args.apply)

    request = (args.project, catalog, manifests, action, args.tag, args.skill)
    exception = support.read_json(args.freeze_exception) if args.freeze_exception else None
    options = {'rule_approval': args.approve_rule_impact, 'exception': exception}
    if args.apply:
        return lifecycle.execute(*request, approved_plan=args.approved_plan,
                                 authorization=args.authorization, **options)
    return lifecycle.preview(*request, **options)


def project_report(args, catalog):
    if __package__:
        from . import project_skill_lock as locks, skill_update_discovery as discovery
    else:
        import project_skill_lock as locks
        import skill_update_discovery as discovery

    manifests = discovery.load_manifests(catalog)
    if args.project_action not in ('inventory', 'lock', 'updates'):
        return {'schema_version': 1, 'action': args.project_action,
                'lifecycle': lifecycle_report(args, catalog, manifests)}
    local = locks.inspect_project(args.project, catalog, manifests, args.user_skills)
    report = {'schema_version': 1, 'local': local, 'cloud': {'status': 'NOT_RUN'},
              'runtime_evidence': {'discovered': 'NOT_RUN', 'invoked': 'NOT_RUN'}}
    if args.project_action == 'updates':
        if local['lock'] is None:
            report['cloud']['reason'] = 'Project has no approved baseline'
        else:
            report['cloud'] = discovery.discover_updates(catalog, manifests, local['lock'])
    elif args.project_action == 'lock':
        require(args.tag in manifests and args.skill, 'SELECTION: specify approved tag and Skill@exact-version')
        selected = []
        versions = {item['name']: item['version'] for item in manifests[args.tag]['skills']}
        for selection in args.skill:
            name, separator, version = selection.partition('@')
            require(separator and versions.get(name) == version and name not in selected,
                    f'SELECTION: invalid, unavailable or duplicate selection {selection} in {args.tag}')
            selected.append(name)
        report['lock_action'] = locks.prepare_lock(
            args.project, catalog, manifests, args.tag, selected, args.update_policy,
            args.allow_release_channel, args.allow_skill_channel, args.rule, apply=args.apply,
            policy_spec=support.read_json(args.policy_file) if args.policy_file else None)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--catalog-ref', help='Exact 40-character commit SHA; never a moving branch')
    source.add_argument('--catalog-file', type=Path, help='Previously obtained pinned catalog')
    parser.add_argument('--catalog-sha256', required=True)
    parser.add_argument('--recommend', choices=('git', 'c-module', 'firmware', 'robotics', 'embedded-fullstack'))
    parser.add_argument('--tag')
    parser.add_argument('--release-channel', choices=('stable', 'preview'))
    parser.add_argument('--skill', action='append')
    parser.add_argument('--project', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--fixture-dir', type=Path, help='SIMULATED offline transport; isolated tests only')
    parser.add_argument('--project-action', choices=('inventory', 'lock', 'updates', 'freeze',
                        'upgrade', 'rollback', 'operation-status', 'recover'))
    parser.add_argument('--policy-file', type=Path, help='Explicit project update policy JSON')
    parser.add_argument('--approved-plan', help='The approved preview SHA-256')
    parser.add_argument('--authorization', help='Owner approval reference for the exact plan')
    parser.add_argument('--task-contract', type=Path)
    parser.add_argument('--task-state', type=Path)
    parser.add_argument('--approve-rule-impact', action='store_true',
                        help='Accept the listed impact while preserving project rule files')
    parser.add_argument('--freeze-exception', type=Path, help='Owner-approved exception JSON for active tasks')
    parser.add_argument('--update-policy', choices=('fixed', 'notify'))
    parser.add_argument('--allow-release-channel', action='append', choices=('stable', 'preview'))
    parser.add_argument('--allow-skill-channel', action='append', choices=('stable', 'preview'))
    parser.add_argument('--rule', action='append', help='Project-relative rule entry to record in the lock')
    parser.add_argument('--user-skills', type=Path, help='Explicit user Skill directory for a bounded comparison')
    args = parser.parse_args(argv)
    try:
        change = args.project_action in ('upgrade', 'rollback')
        require(not args.policy_file or not any((args.update_policy, args.allow_release_channel,
                args.allow_skill_channel)), 'POLICY: provide a policy file or individual policy options')
        lock_options = any((args.update_policy, args.allow_release_channel, args.allow_skill_channel,
                            args.rule, args.policy_file))
        require(not lock_options or args.project_action == 'lock', 'SELECTION: lock options require project-action lock')
        require(not args.user_skills or args.project_action in ('inventory', 'updates', 'lock'),
                'SELECTION: user-skills requires a local inventory check')
        require(not (args.freeze_exception or args.approve_rule_impact) or change,
                'SELECTION: exception and rule approval require upgrade or rollback')
        require(not args.authorization or (change and args.apply), 'AUTHORIZATION: unexpected approval reference')
        require(not args.approved_plan or (args.apply and (change or args.project_action == 'recover')),
                'AUTHORIZATION: unexpected plan approval')
        require(not (args.task_contract or args.task_state) or
                (args.project_action == 'freeze' and args.task_contract and args.task_state),
                'FREEZE: provide both contract and state for registration')
        if args.project_action:
            require(args.project and args.catalog_file and not args.fixture_dir and not args.recommend
                    and not args.release_channel, 'PROJECT: specify project, pinned catalog-file and project options')
            require(change or args.project_action == 'lock' or not (args.tag or args.skill),
                    'SELECTION: this action does not select releases or Skills')
            if change:
                require(args.tag and args.skill, 'SELECTION: exact release tag and Skills required')
            if args.apply:
                require(args.project_action == 'lock' or (args.project_action == 'freeze' and args.task_contract)
                        or ((change or args.project_action == 'recover') and digest(args.approved_plan or '')),
                        'AUTHORIZATION: action requires explicit registration or an approved plan SHA-256')
        require(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', args.repository), 'SOURCE: invalid repository')
        if args.catalog_ref:
            require(re.fullmatch('[0-9a-f]{40}', args.catalog_ref), 'SOURCE: immutable catalog SHA required')
            payload = download(f'https://raw.githubusercontent.com/{args.repository}/{args.catalog_ref}/catalog/bootstrap-v1.json')
        else:
            payload = support.safe_path(args.catalog_file).read_bytes()
        catalog = discover(payload, args.catalog_sha256, args.repository)
        if args.project_action:
            report = project_report(args, catalog)
        elif args.recommend:
            require(not args.apply and not args.skill, 'AUTHORIZATION: recommendation is not installation')
            report = {'recommendations': recommend(catalog, args.recommend), 'installed': False}
        elif not args.skill:
            require(not args.apply, 'AUTHORIZATION: explicit Skill selection required')
            report = {'skills': catalog['skills'], 'releases': list(catalog['releases'])}
        else:
            require(args.tag and args.project and args.release_channel, 'VERSION: tag/channel/project required')
            fetch = fixture_fetch(args.fixture_dir, args.repository, args.tag) if args.fixture_dir else download
            report = install(catalog, args.tag, args.skill, args.release_channel, args.project, args.apply, fetch)
        if not args.project_action:
            report['transport'] = 'SIMULATED' if args.fixture_dir else 'HTTPS_OR_PINNED_CATALOG'
        report['catalog_sha256'] = support.sha(payload)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        outcome = report.get('lifecycle', {}).get('status')
        return 1 if args.apply and outcome in ('FAILED', 'RECOVERY_REQUIRED', 'BLOCKED') else 0
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, RuntimeError, HTTPException) as error:
        print(json.dumps({'status': 'FAIL', 'error': str(error),
                          'recovery': 'Review target receipts/pending transactions; no automatic cleanup of unknown files'},
                         ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
