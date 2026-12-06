"""Approved, per-package changes between pinned releases. No background actions."""
from copy import deepcopy
from http.client import HTTPException
import os
from pathlib import Path
import uuid

if __package__:
    from . import cloud_bootstrap as cloud, project_skill_lock as locks, skill_dist as dist
    from . import skill_dist_support as fs, skill_freeze as freeze
else:
    import cloud_bootstrap as cloud
    import project_skill_lock as locks
    import skill_dist as dist
    import skill_dist_support as fs
    import skill_freeze as freeze

require = fs.require
ERRORS = (ValueError, OSError, HTTPException, KeyError, TypeError)


def _lockfile(project):
    return fs.safe_path(project / '.agents/skills.lock.json')


def _root(project):
    return fs.safe_path(project / '.agents/skill-operations')


def _operations(project):
    root = _root(project)
    if root.is_dir():
        for folder in sorted(root.iterdir()):
            fs.safe_path(folder)
            require(folder.is_dir() and len(folder.name) == 32
                    and all(c in '0123456789abcdef' for c in folder.name), 'Unknown operation directory')
            yield folder, fs.read_json(folder / 'operation.json')


def assert_idle(project):
    for _, job in _operations(Path(project)):
        require(job['status'] in ('FAILED', 'RECOVERED', 'SUCCESS'),
                'Outstanding operation requires inspection: ' + job['plan_sha256'])


def _rules(project, lock):
    paths = set(lock['rules']) | {'AGENTS.md', '.vscode/settings.json', '.cursor/settings.json'}
    root = fs.safe_path(project / '.cursor/rules')
    if root.is_dir():
        files, _ = fs.tree(root)
        paths.update('.cursor/rules/' + key for key in files)
    return {name: fs.sha(fs.safe_path(project / name).read_bytes()) for name in sorted(paths)
            if fs.safe_path(project / name).is_file()}


def _adapter_changes(before, after):
    keys = set(before) | set(after)
    return sorted(k for k in keys if before.get(k) != after.get(k)
                  and (k.endswith(('.mdc', '.settings.json')) or
                       ('assets/' in k and 'agents' in k.lower())))


def preview(project, catalog, manifests, action, tag, selections, *, rule_approval=False, exception=None):
    project = fs.safe_path(project)
    assert_idle(project)
    require(action in ('upgrade', 'rollback') and tag in manifests and selections,
            'Select upgrade/rollback and a trusted exact release')
    local = locks.inspect_project(project, catalog, manifests)
    lock = local['lock']
    require(lock and local['status'] == 'OK', 'Inspect project lock, installed files, rules and receipts first')
    rules = _rules(project, lock)
    items, seen = [], set()
    for spec in sorted(selections):
        name, sep, version = spec.partition('@')
        require(sep and name in lock['skills'] and name not in seen, 'Select an already locked Skill once')
        seen.add(name)
        old = lock['skills'][name]
        new = locks._entry(catalog, manifests, tag, name)
        require(new['version'] == version, 'Target release does not provide exact requested version')
        obs = local['skills'][name]
        require(obs['receipt'] == 'VERIFIED' and obs['status'] == 'MATCHED'
                and obs['receipt_version'] == old['version'], 'Modified or unmanaged Skill: ' + name)
        require(old['version'] != version or old['sha256'] == new['sha256'],
                'Same version with different digest: ' + name)
        from_version = tuple(map(int, old['version'].split('.')))
        to_version = tuple(map(int, version.split('.')))
        require(to_version >= from_version if action == 'upgrade' else to_version <= from_version,
                'Version direction does not match requested action')
        old_files = catalog['releases'][old['release_tag']]['inventories'][name]
        new_files = catalog['releases'][tag]['inventories'][name]
        items.append({'name': name, 'current': old, 'target': new, 'installed': obs['status'],
                      'receipt': obs['receipt'], 'changed_adapters': _adapter_changes(old_files, new_files),
                      'status': 'UNCHANGED' if old['sha256'] == new['sha256'] else 'PLANNED'})
    plan = {'schema_version': 1, 'project': str(project), 'repository': catalog['repository'],
            'action': action, 'packages': items, 'policy': lock['update_policy'],
            'lock_sha256': fs.sha(_lockfile(project).read_bytes()),
            'freeze': freeze.inspect_freezes(project, lock), 'exception': exception,
            'rule_files': rules, 'rule_impact_approved': rule_approval,
            'authorization_required': ['explicit apply', 'approved plan digest',
                                       'owner approval or applicable exact grant']}
    return {'plan': plan, 'plan_sha256': fs.sha(fs.encoded(plan))}


def _verified(catalog, manifests, name, pin, raw):
    require(locks._entry(catalog, manifests, pin['release_tag'], name) == pin, 'Invalid operation pin')
    entry = next(i for i in manifests[pin['release_tag']]['skills'] if i['name'] == name)
    inventory = catalog['releases'][pin['release_tag']]['inventories'][name]
    return cloud.verified_bundle(entry, raw, inventory)


def _download(catalog, manifests, name, pin, fetch):
    tag = pin['release_tag']
    _, base, entries = cloud.resolve(catalog, tag, [name + '@' + pin['version']],
                                    catalog['releases'][tag]['channel'], fetch)
    raw = fetch(base + entries[0]['filename'])
    return raw, _verified(catalog, manifests, name, pin, raw)


def _save(folder, job):
    path = fs.safe_path(folder / 'operation.json')
    tmp = fs.safe_path(folder / (uuid.uuid4().hex + '.tmp'))
    dist.write_new(tmp, fs.encoded(job), [])
    os.replace(tmp, path)


def _commit_pin(project, before, name, entry):
    path = _lockfile(project)
    current = path.read_bytes()
    require(cloud.decode(current) == before, 'Project lock changed during operation')
    after = deepcopy(before)
    after['skills'][name] = entry
    locks._write_lock(path, current, fs.encoded(after))
    require(fs.read_json(path) == after, 'Lock write could not be verified')
    return after


def _actual(project, name):
    target = project / '.agents/skills'
    _, skill, receipt = dist.target_paths(target, name)
    return dist.verify_at(skill, receipt, name)[0]


def _finish_interrupted_distribution(project, name, txid, old, new):
    """Reconcile only this operation's abandoned transaction, under the lifecycle guard."""
    require(isinstance(txid, str) and len(txid) == 32
            and all(c in '0123456789abcdef' for c in txid), 'Invalid recorded transaction')
    target = project / '.agents/skills'
    state = fs.safe_path(target / dist.MANAGEMENT)
    guard = fs.safe_path(state / 'lock')
    txn = fs.safe_path(state / ('txn-' + txid))
    if not guard.exists() and not txn.exists():
        return
    token = ('Local distribution transaction ' + txid + '\n').encode('ascii')
    require(guard.is_file() and guard.read_bytes() == token, 'Unowned distribution lock or remnants')
    skill = fs.safe_path(target / name)
    receipt = fs.safe_path(state / (name + '.json'))
    old_tree, new_tree = [(b['files'], b['dirs']) for b in (old, new)]
    old_rec, new_rec = [fs.encoded(dist.record(b)) for b in (old, new)]
    live = fs.tree(skill) if skill.exists() else None
    current = receipt.read_bytes() if receipt.exists() else None
    require(live in (None, old_tree, new_tree) and current in (None, old_rec, new_rec),
            'Changed live files or receipt; preserve transaction')
    backup, old_receipt, staged, pending = [fs.safe_path(txn / key)
                                           for key in ('old', 'old.json', 'new', 'record.json')]
    if txn.exists():
        require({p.name for p in txn.iterdir()} <= {'old', 'old.json', 'new', 'record.json'},
                'Unknown files inside recorded transaction')
    backup_tree = fs.tree(backup) if backup.exists() else None
    committed_pair = live == new_tree and current == new_rec
    if backup_tree is not None and backup_tree != old_tree:
        require(committed_pair and set(backup_tree[1]) <= set(old_tree[1])
                and all(old_tree[0].get(k) == v for k, v in backup_tree[0].items()),
                'Changed distribution backup')
    if old_receipt.exists():
        require(old_receipt.read_bytes() == old_rec, 'Changed backup receipt')
    if pending.exists():
        require(pending.read_bytes() == new_rec, 'Changed staged receipt')
    staged_tree = None
    if staged.exists():
        staged_tree = fs.tree(staged)
        require(set(staged_tree[1]) <= set(new_tree[1])
                and all(new_tree[0].get(k) == v for k, v in staged_tree[0].items()),
                'Unknown or partial staged bytes; preserve transaction')
    # Restore the old pair when available. If cleanup already discarded part of the
    # backup, a complete verified new pair allows the caller to apply the cached old ZIP.
    if not committed_pair:
        require((live == old_tree or backup_tree == old_tree)
                and (current == old_rec or old_receipt.exists()),
                'Incomplete live and backup pairs; retain transaction')
        if live != old_tree:
            if live is not None:
                require(not staged.exists(), 'Occupied staging path; retain transaction')
                skill.rename(staged)
                staged_tree = live
            backup.rename(skill)
        if current != old_rec:
            if current is not None:
                require(not pending.exists(), 'Occupied pending receipt; retain transaction')
                receipt.rename(pending)
            old_receipt.rename(receipt)
    if staged_tree is not None:
        dist.delete_exact(staged, staged_tree)
    if backup.exists():
        dist.delete_exact(backup, backup_tree)
    for path in (pending, old_receipt):
        if path.exists():
            path.unlink()
    if txn.exists():
        txn.rmdir()
    guard.unlink()


def _restore(project, catalog, manifests, folder, item, before):
    name = item['name']
    bundles = []
    for pin in (item['current'], item['target']):
        require(locks._entry(catalog, manifests, pin['release_tag'], name) == pin, 'Invalid recovery pin')
        raw = fs.safe_path(folder / (pin['sha256'] + '.zip')).read_bytes()
        bundles.append(_verified(catalog, manifests, name, pin, raw))
    old, new = map(dist.record, bundles)
    after = deepcopy(before)
    after['skills'][name] = item['target']
    current = fs.read_json(_lockfile(project))
    require(current in (before, after), 'Lock changed outside operation; preserve for inspection')
    reverse_id = item['recovery_transaction_id']
    state = fs.safe_path(project / '.agents/skills' / dist.MANAGEMENT)
    marker = fs.safe_path(state / 'lock')
    reverse_token = ('Local distribution transaction ' + reverse_id + '\n').encode('ascii')
    if marker.exists() and marker.read_bytes() == reverse_token:
        _finish_interrupted_distribution(project, name, reverse_id, bundles[1], bundles[0])
    else:
        _finish_interrupted_distribution(project, name, item['transaction_id'], *bundles)
    actual = _actual(project, name)
    require(actual in (old, new), 'Installation differs from both known versions; preserve for inspection')
    if actual == new:
        dist.manage_bundle('upgrade', name, project / '.agents/skills', bundles[0], True,
                           expected_record=new, transaction_id=reverse_id)
    if current == after:
        _commit_pin(project, after, name, item['current'])
    require(_actual(project, name) == old and fs.read_json(_lockfile(project)) == before,
            'Recovery did not restore all three records')

def _authorize(plan, catalog, authorization, exception):
    freeze.require_exception(plan['freeze'], exception)
    for row in plan['packages']:
        if row['status'] == 'UNCHANGED':
            continue
        target = row['target']
        freeze.authorize(plan['policy'], plan['action'], row['name'], row['current'], target,
                         authorization, release_channel=catalog['releases'][target['release_tag']]['channel'])
        require(not row['changed_adapters'] or not plan['rule_files'] or plan['rule_impact_approved'],
                'Project rule impact needs explicit approval; project rules will be preserved')


def execute(project, catalog, manifests, action, tag, selections, *, approved_plan, authorization=None,
            rule_approval=False, exception=None, fetch=cloud.download):
    project = fs.safe_path(project)
    def check():
        snapshot = preview(project, catalog, manifests, action, tag, selections,
                           rule_approval=rule_approval, exception=exception)
        require(snapshot['plan_sha256'] == approved_plan, 'Approved plan is stale or missing')
        return snapshot['plan']
    plan = check()
    rows = [dict(row, status='UNCHANGED' if row['status'] == 'UNCHANGED' else 'NOT_RUN')
            for row in plan['packages']]
    job = {'status': 'SUCCESS', 'plan': plan, 'plan_sha256': approved_plan,
           'authorization': authorization, 'packages': rows}
    changes = [r for r in rows if r['status'] == 'NOT_RUN']
    if not changes:
        return job
    _authorize(plan, catalog, authorization, exception)
    # Obtain and authenticate both ends before changing any package.
    bundles = {}
    for row in changes:
        try:
            for pin in (row['current'], row['target']):
                bundles[pin['sha256']] = _download(catalog, manifests, row['name'], pin, fetch)
        except ERRORS as error:
            row.update(status='FAILED', error=str(error))
            job['status'] = 'FAILED'
            return job
    with freeze.guard(project):
        plan = check()
        _authorize(plan, catalog, authorization, exception)
        before = fs.read_json(_lockfile(project))
        root = _root(project)
        root.mkdir(exist_ok=True)
        folder = fs.safe_path(root / uuid.uuid4().hex)
        staging = fs.safe_path(root.parent / ('.preparing-' + folder.name))
        staging.mkdir()
        job.update(status='RUNNING', operation_id=folder.name)
        _save(staging, job)
        staging.rename(folder)
        for digest, (raw, _) in bundles.items():
            dist.write_new(folder / (digest + '.zip'), raw, [])
        for row in changes:
            name = row['name']
            old = bundles[row['current']['sha256']][1]
            new = bundles[row['target']['sha256']][1]
            job['before_lock'] = before
            row['status'] = 'APPLYING'
            row['transaction_id'] = uuid.uuid4().hex
            row['recovery_transaction_id'] = uuid.uuid4().hex
            _save(folder, job)
            try:
                require(_rules(project, before) == plan['rule_files'], 'Project rules changed during execution')
                dist.manage_bundle('upgrade', name, project / '.agents/skills', new, True,
                                   expected_record=dist.record(old), transaction_id=row['transaction_id'])
                require(_actual(project, name) == dist.record(new), 'Installed content or receipt mismatch')
                next_lock = _commit_pin(project, before, name, row['target'])
                require(_actual(project, name) == dist.record(new), 'Installation changed before completion')
            except ERRORS as error:
                row['error'] = str(error)
                try:
                    _restore(project, catalog, manifests, folder, row, before)
                except ERRORS as recovery:
                    row.update(status='RECOVERY_REQUIRED', recovery_error=str(recovery))
                    job['status'] = 'RECOVERY_REQUIRED'
                else:
                    row['status'] = 'FAILED'
                    job['status'] = 'FAILED'
                _save(folder, job)
                return job
            row['status'] = 'SUCCESS'
            before = next_lock
            _save(folder, job)
        job['status'] = 'SUCCESS'
        _save(folder, job)
        return job


def recovery_status(project, catalog, manifests):
    project = fs.safe_path(project)
    report = locks.inspect_project(project, catalog, manifests)
    operations = [job for _, job in _operations(project)]
    pending = [j['operation_id'] for j in operations if j['status'] in ('RUNNING','RECOVERY_REQUIRED')]
    return {'status': 'RECOVERY_REQUIRED' if pending else 'IDLE',
            'pending': pending, 'operations': operations, 'local': report}


def recover(project, catalog, manifests, *, approved_plan, fetch=cloud.download):
    project = fs.safe_path(project)
    with freeze.guard(project):
        pending = [(d,j) for d,j in _operations(project) if j['status'] in ('RUNNING','RECOVERY_REQUIRED')]
        require(len(pending) == 1, 'Expected one interrupted operation')
        folder, job = pending[0]
        plan = job['plan']
        require(fs.sha(fs.encoded(plan)) == job['plan_sha256'] == approved_plan
                and plan['project'] == str(project) and plan['repository'] == catalog['repository'],
                'Incorrect recovery plan')
        active = [r for r in job['packages'] if r['status'] in ('APPLYING','RECOVERY_REQUIRED')]
        require(len(active) <= 1, 'Ambiguous operation; retain journal')
        if active:
            row = active[0]
            name = row['name']
            original = next(i for i in plan['packages'] if i['name'] == name)
            require(row['current'] == original['current'] and row['target'] == original['target'],
                    'Recovery journal differs from approved package')
            before = job['before_lock']
            locks.validate_lock(before, catalog, manifests)
            require(before['skills'][name] == row['current'], 'Recovery baseline differs')
            try:
                _restore(project, catalog, manifests, folder, row, before)
            except ERRORS as error:
                row.update(status='RECOVERY_REQUIRED', recovery_error=str(error))
                job['status'] = 'RECOVERY_REQUIRED'
                _save(folder, job)
                return job
            row['status'] = 'RESTORED'
        require(locks.inspect_project(project,catalog,manifests)['status'] == 'OK',
                'Post-recovery inventory requires manual review')
        job['status'] = 'RECOVERED'
        _save(folder, job)
        return job
