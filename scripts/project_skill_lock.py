"""Inspect installed project Skills and explicitly record approved release identities."""
import os
from pathlib import Path, PurePosixPath
import tempfile

if __package__:
    from . import skill_dist as dist
    from . import skill_dist_support as support
    from . import skill_freeze as freeze
else:
    import skill_dist as dist
    import skill_dist_support as support
    import skill_freeze as freeze


def _strings(values, label, allowed=None):
    support.require(isinstance(values, list) and all(isinstance(v, str) for v in values)
                    and len(set(values)) == len(values), 'Invalid or duplicate ' + label)
    if allowed is not None:
        support.require(bool(values) and set(values) <= allowed, 'Invalid ' + label)
    return sorted(values)


def _entry(catalog, manifests, tag, name):
    support.require(isinstance(tag, str) and tag in manifests and tag in catalog['releases'],
                    'Unknown lock release')
    release = catalog['releases'][tag]
    support.require(name in release['inventories'], 'Skill unavailable at lock release: ' + name)
    item = next((item for item in manifests[tag]['skills'] if item['name'] == name), None)
    support.require(item is not None, 'Skill missing in release manifest: ' + name)
    return {'release_tag': tag, 'release_commit': release['commit'], 'version': item['version'],
            'channel': item['status'], 'sha256': item['sha256']}


def _validate_policy(policy, schema, catalog, manifests, selected):
    support.require(isinstance(policy, dict), 'Invalid project update policy')
    mode = policy.get('mode')
    extended = mode in ('controlled', 'preauthorized')
    support.require((schema == 2 and extended) or (schema == 1 and mode in ('fixed', 'notify')),
                    'Unsupported project policy for this schema')
    keys = {'mode', 'release_channels', 'skill_channels'}
    support.require(set(policy) == (keys | {'grants'} if mode == 'preauthorized' else keys),
                    'Invalid policy fields')
    for key in ('release_channels', 'skill_channels'):
        _strings(policy[key], key, {'stable', 'preview'})
    if mode != 'preauthorized':
        return
    grants = policy['grants']
    support.require(isinstance(grants, list) and grants, 'Explicit per-Skill compatibility grants required')
    required = {'skill', 'from_version', 'to_version', 'from_sha256', 'to_sha256', 'release_tag',
                'authorization', 'compatibility_evidence', 'condition'}
    for grant in grants:
        support.require(isinstance(grant, dict) and set(grant) == required
                        and all(isinstance(v, str) and v.strip() for v in grant.values())
                        and grant['skill'] in selected and grant['condition'] == 'clean_managed',
                        'Invalid compatibility grant')
        name, tag = grant['skill'], grant['release_tag']
        target = _entry(catalog, manifests, tag, name)
        support.require((target['version'], target['sha256']) == (grant['to_version'], grant['to_sha256'])
                        and catalog['releases'][tag]['channel'] in policy['release_channels']
                        and target['channel'] in policy['skill_channels'], 'Invalid grant target or channel')
        sources = [item for manifest in manifests.values() for item in manifest['skills'] if item['name'] == name]
        support.require(any((item['version'], item['sha256']) == (grant['from_version'], grant['from_sha256'])
                            for item in sources), 'Unknown grant source')


def validate_lock(lock, catalog, manifests):
    """Validate both project lock schemas against verified manifest inputs."""
    support.require(isinstance(lock, dict) and set(lock) == {
        'schema_version', 'repository', 'skills', 'rules', 'update_policy'
    } and type(lock['schema_version']) is int and lock['schema_version'] in (1, 2),
        'Unsupported project lock schema')
    support.require(lock['repository'] == catalog['repository'], 'Lock repository mismatch')
    _validate_policy(lock['update_policy'], lock['schema_version'], catalog, manifests, lock['skills'])
    for rule in _strings(lock['rules'], 'rules'):
        support.relative(rule)
    support.require(isinstance(lock['skills'], dict) and lock['skills'], 'Empty/invalid lock selection')
    for name, item in lock['skills'].items():
        support.require(isinstance(item, dict), 'Invalid locked package')
        expected = _entry(catalog, manifests, item.get('release_tag'), name)
        support.require(item == expected, 'Locked identity differs from verified release: ' + name)


def _skill(name, target, receipts, catalog, manifests, locked):
    skill = support.safe_path(target / name)
    receipt = support.safe_path(receipts / (name + '.json'))
    report = {'status': 'MISSING', 'matching_releases': [],
              'receipt': 'ABSENT' if not receipt.exists() else 'INVALID'}
    if not skill.is_dir():
        return report
    files, dirs = support.tree(skill)
    hashes = {key: support.sha(data) for key, data in files.items()}
    report['file_count'] = len(hashes)
    for tag, release in sorted(catalog['releases'].items()):
        expected = release['inventories'].get(name)
        if expected != hashes:
            continue
        expected_dirs = {str(parent) for key in expected for parent in PurePosixPath(key).parents
                         if str(parent) != '.'}
        if set(dirs) == expected_dirs:
            report['matching_releases'].append(tag)
    anchor = locked.get('release_tag') if locked else None
    if anchor:
        expected = catalog['releases'][anchor]['inventories'][name]
        report['changed_files'] = sorted(k for k in hashes.keys() | expected.keys()
                                         if hashes.get(k) != expected.get(k))
    matches = report['matching_releases']
    identities = [_entry(catalog, manifests, tag, name) for tag in matches]
    report['matching_versions'] = sorted({entry['version'] for entry in identities})
    if receipt.exists():
        try:
            data, _ = dist.verify_at(skill, receipt, name)
            support.require(any((i['version'], i['channel']) == (data['version'], data['channel'])
                                for i in identities), 'Receipt identity has no trusted content match')
            report['receipt'] = 'VERIFIED'
            report['receipt_version'] = data['version']
            report['receipt_channel'] = data['channel']
        except (OSError, ValueError) as error:
            report.update(status='DRIFT', detail=str(error))
            return report
    if not matches or (anchor and anchor not in matches):
        report['status'] = 'DRIFT' if locked or receipt.exists() else 'UNKNOWN'
    else:
        report['status'] = 'MATCHED' if receipt.exists() else 'UNMANAGED'
    return report


def inspect_project(project, catalog, manifests, user_skills=None):
    project = support.safe_path(project)
    support.require(project.is_dir(), 'Existing project directory required')
    lockfile = support.safe_path(project / '.agents/skills.lock.json')
    lock = None
    if lockfile.exists():
        lock = support.read_json(lockfile)
        validate_lock(lock, catalog, manifests)
    locked = lock['skills'] if lock else {}
    target = support.safe_path(project / '.agents/skills')
    receipts = support.safe_path(target / dist.MANAGEMENT)
    names = set(locked)
    if target.exists():
        names.update(p.name for p in target.iterdir() if p.name != dist.MANAGEMENT)
    pending = []
    if receipts.exists():
        for p in receipts.iterdir():
            if p.suffix == '.json' and p.stem in catalog['skills']:
                names.add(p.stem)
            else:
                pending.append(p.name)
    skills = {}
    for name in sorted(names):
        if name not in catalog['skills']:
            skills[name] = {'status': 'UNKNOWN', 'matching_releases': [], 'receipt': 'ABSENT'}
            continue
        try:
            skills[name] = _skill(name, target, receipts, catalog, manifests, locked.get(name))
        except (OSError, ValueError) as error:
            skills[name] = {'status': 'DRIFT', 'matching_releases': [],
                            'receipt': 'UNKNOWN', 'detail': str(error)}
    rules = {key: 'PRESENT' if support.safe_path(project / key).is_file() else 'MISSING'
             for key in (lock['rules'] if lock else [])}
    conflicts = []
    if user_skills is not None:
        root = support.safe_path(user_skills)
        support.require(root.is_dir() and root != Path(root.anchor) and root != Path.home()
                        and root != target, 'Provide a separate, explicit user Skill directory')
        for name in sorted(names & catalog['skills'].keys()):
            if (target / name).is_dir() and (root / name).is_dir():
                conflicts.append({'name': name, 'user_path': str(root / name),
                                  'project_path': str(target / name)})
    status = 'OK' if lock else 'UNLOCKED'
    if (pending or conflicts or 'MISSING' in rules.values()
            or any(item['status'] in ('MISSING', 'DRIFT', 'UNKNOWN') for item in skills.values())):
        status = 'ATTENTION'
    return {'status': status, 'lock': lock, 'skills': skills, 'rules': rules,
            'management_entries_to_review': sorted(pending), 'overlapping_installations': conflicts,
            'runtime_evidence': {'discovered': 'NOT_CHECKED', 'invoked': 'NOT_CHECKED'}}


def _write_lock(path, before, desired):
    """Caller holds the project lifecycle guard; publish the complete CAS result."""
    legacy = support.safe_path(path.with_name(path.name + '.writing'))
    support.require(not legacy.exists(), 'Unresolved write from an earlier lock tool')
    current = path.read_bytes() if support.safe_path(path).exists() else None
    support.require(current == before, 'Lock changed during preview; retry with fresh input')
    if current == desired:
        return 'UNCHANGED'
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.skill-lock-', delete=False) as temp:
            tmp = Path(temp.name)
            temp.write(desired)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(tmp, path)
        return 'WRITTEN'
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def prepare_lock(project, catalog, manifests, tag, selections, policy=None, release_channels=None,
                 skill_channels=None, rules=None, apply=False, policy_spec=None):
    project = support.safe_path(project)
    path = support.safe_path(project / '.agents/skills.lock.json')
    before = path.read_bytes() if path.exists() else None
    names = _strings(selections, 'selected Skills', set(catalog['skills']))
    report = inspect_project(project, catalog, manifests)
    support.require(not report['management_entries_to_review'], 'Inspect pending management entries first')
    previous = report['lock'] or {}
    approved = dict(previous.get('skills', {}))
    for name in names:
        entry = _entry(catalog, manifests, tag, name)
        actual = report['skills'].get(name, {})
        support.require(tag in actual.get('matching_releases', [])
                        and actual['receipt'] in ('ABSENT', 'VERIFIED'),
                        'Installed files/receipt do not match approved release: ' + name)
        approved[name] = entry
    old_policy = previous.get('update_policy', {})
    simple_override = any(v is not None for v in (policy, release_channels, skill_channels))
    if release_channels is None:
        release_channels = old_policy.get('release_channels', [catalog['releases'][tag]['channel']])
    if skill_channels is None:
        skill_channels = old_policy.get('skill_channels', sorted({v['channel'] for v in approved.values()}))
    lock = {'schema_version': 1, 'repository': catalog['repository'], 'skills': approved,
            'rules': _strings(previous.get('rules', []) if rules is None else rules, 'rules'),
            'update_policy': {'mode': old_policy.get('mode', 'fixed') if policy is None else policy,
                              'release_channels': _strings(release_channels, 'release channels'),
                              'skill_channels': _strings(skill_channels, 'skill channels')}}
    if policy_spec is not None:
        support.require(not simple_override and isinstance(policy_spec, dict)
                        and policy_spec.get('mode') in ('controlled', 'preauthorized'),
                        'Supply an explicit controlled/preauthorized policy separately')
        lock['update_policy'] = dict(policy_spec)
    elif not simple_override and old_policy:
        lock['update_policy'] = dict(old_policy)
    if lock['update_policy']['mode'] in ('controlled', 'preauthorized'):
        lock['schema_version'] = 2
    validate_lock(lock, catalog, manifests)
    for key in ('release_channels', 'skill_channels'):
        lock['update_policy'][key] = sorted(lock['update_policy'][key])
    if 'grants' in lock['update_policy']:
        lock['update_policy']['grants'] = sorted(lock['update_policy']['grants'], key=support.encoded)
    for key in lock['rules']:
        support.require(support.safe_path(project / key).is_file(), 'Missing project rule: ' + key)
    status = 'PREVIEW'
    if apply:
        with freeze.guard(project):
            freeze.require_idle(project)
            latest = inspect_project(project, catalog, manifests)
            support.require(not latest['management_entries_to_review']
                            and all(latest['skills'].get(n) == report['skills'][n] for n in names),
                            'Installed content changed before locking')
            if previous != lock:
                freeze.require_exception(freeze.inspect_freezes(project, previous))
            status = _write_lock(path, before, support.encoded(lock))
    return {'status': status, 'lock': lock}
