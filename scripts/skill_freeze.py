"""Bind a project Skill baseline to the project's existing Workflow contract and state."""
from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
from zipimport import zipimporter

if __package__:
    from . import skill_dist_support as support
else:
    import skill_dist_support as support


@contextmanager
def guard(project):
    """OS-owned advisory mutex. Retain its empty file so all writers lock the same inode."""
    path = support.safe_path(Path(project) / '.agents/.skill-lifecycle.guard')
    with path.open('a+b') as handle:
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _workflow_validator():
    # Both paths load the repository's published validator, never code from the target project.
    if isinstance(__loader__, zipimporter):
        from . import workflow_state
        return workflow_state.validate
    source = support.ROOT / 'skills/engineering-workflow/scripts/validate_state.py'
    spec = importlib.util.spec_from_file_location('_workflow_state', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate


def _task(project, contract_path, state_path):
    paths = [support.safe_path(project / path) for path in (contract_path, state_path)]
    support.require(paths[0] != paths[1] and all(p.is_relative_to(project) for p in paths),
                    'Freeze requires distinct contract and state records within this project')
    contract, state = [support.read_json(p) for p in paths]
    _workflow_validator()(contract, state)
    return contract, state, [p.relative_to(project).as_posix() for p in paths]


def require_idle(project):
    if support.safe_path(Path(project) / '.agents/skill-operations').exists():
        if __package__:
            from . import skill_lifecycle
        else:
            import skill_lifecycle
        skill_lifecycle.assert_idle(project)


def inspect_freezes(project, lock):
    project = support.safe_path(project)
    directory = support.safe_path(project / '.agents/task-freezes')
    tasks = []
    for path in sorted(directory.iterdir()) if directory.exists() else []:
        record = support.read_json(path)
        support.require(isinstance(record, dict) and record.get('schema_version') == 1,
                        'Unrecognized task freeze record')
        contract, state, _ = _task(project, record['contract_path'], record['state_path'])
        task_id = contract['task_id']
        support.require(record['task_id'] == task_id and path.name == support.sha(task_id.encode()) + '.json'
                        and record['contract_sha256'] == support.sha(support.encoded(contract)),
                        'Registered task identity or contract changed; reconcile freeze with Owner')
        support.require(state['checkpoint']['sequence'] >= record['start_sequence'],
                        'Registered task checkpoint has regressed')
        baseline = record['baseline']
        current = {'repository': lock['repository'], 'skills': lock['skills']} if lock else None
        tasks.append({'task_id': task_id, 'state': state['state'], 'baseline': baseline,
                      'baseline_matches': baseline == current, 'contract_sha256': record['contract_sha256'],
                      'checkpoint': state['checkpoint']['sequence']})
    return {'status': 'FROZEN' if any(t['state'] != 'ACCEPTED' for t in tasks) else 'CLEAR', 'tasks': tasks}


def register_freeze(project, lock, contract_path, state_path, apply=False):
    project = support.safe_path(project)
    support.require(lock is not None, 'A project lock is required to register a task freeze')
    contract, state, paths = _task(project, contract_path, state_path)
    task_id = contract['task_id']
    directory = support.safe_path(project / '.agents/task-freezes')
    dest = support.safe_path(directory / (support.sha(task_id.encode()) + '.json'))
    record = {'schema_version': 1, 'task_id': task_id, 'contract_path': paths[0], 'state_path': paths[1],
              'contract_sha256': support.sha(support.encoded(contract)), 'start_sequence': state['checkpoint']['sequence'],
              'baseline': {'repository': lock['repository'], 'skills': lock['skills']}}
    def existing():
        raw = support.read_json(dest)
        support.require(raw['contract_path'] == paths[0] and raw['state_path'] == paths[1]
                        and raw['contract_sha256'] == record['contract_sha256'],
                        'Existing task registration differs; retain original freeze')
        return {'status': 'REGISTERED', 'record': raw}

    if not apply:
        if dest.exists():
            return existing()
        support.require(state['state'] != 'ACCEPTED', 'Task already accepted')
        return {'status': 'PREVIEW', 'record': record}
    with guard(project):
        if dest.exists():
            return existing()
        require_idle(project)
        latest_contract, latest_state, _ = _task(project, contract_path, state_path)
        support.require(contract == latest_contract and state == latest_state, 'Task changed during registration')
        support.require(state['state'] != 'ACCEPTED', 'Task already accepted')
        support.require(support.read_json(project / '.agents/skills.lock.json') == lock,
                        'Project baseline changed before freeze registration')
        directory.mkdir(exist_ok=True)
        # An interrupted write leaves an invalid anchor: future lifecycle actions stop for inspection.
        with dest.open('xb') as stream:
            stream.write(support.encoded(record))
            stream.flush()
            os.fsync(stream.fileno())
    return {'status': 'REGISTERED', 'record': record}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def require_exception(report, exception=None):
    if report['status'] == 'CLEAR':
        return
    active = sorted(t['task_id'] for t in report['tasks'] if t['state'] != 'ACCEPTED')
    support.require(isinstance(exception, dict) and isinstance(exception.get('tasks'), list)
                    and sorted(exception['tasks']) == active
                    and all(_text(exception.get(key)) for key in ('authorization', 'evidence_impact', 'session_impact')),
                    'Task freeze: Owner exception must cover active tasks, evidence and client sessions')


def authorize(policy, action, name, old, target, owner_approval=None, *, release_channel):
    support.require(action in ('upgrade', 'rollback') and policy['mode'] in ('controlled', 'preauthorized'),
                    'Project policy does not authorize this operation')
    support.require(release_channel in policy['release_channels'] and target['channel'] in policy['skill_channels'],
                    'Target release/Skill channel is outside project policy')
    if policy['mode'] == 'controlled' or action == 'rollback':
        support.require(_text(owner_approval), 'Explicit Owner approval reference required')
        return
    fields = {'skill': name, 'from_version': old['version'], 'from_sha256': old['sha256'],
              'to_version': target['version'], 'to_sha256': target['sha256'], 'release_tag': target['release_tag']}
    support.require(any(all(grant[k] == v for k, v in fields.items()) for grant in policy['grants']),
                    'No explicit compatibility grant for this exact transition')
