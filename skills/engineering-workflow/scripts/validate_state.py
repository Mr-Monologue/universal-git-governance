"""Check W01 records without changing them. Python 3.11+, standard library."""
import argparse
import hashlib
from collections import Counter
import json
from pathlib import Path
import re
import sys


class Unconfirmed(ValueError):
    """Required input for a determination is missing."""


NEXT = {
    "PLANNED": {"IMPLEMENTING"},
    "IMPLEMENTING": {"FUNCTION_VALIDATION"},
    "FUNCTION_VALIDATION": {"QUALITY_CHECK", "REPAIRING", "REASSESSMENT_REQUIRED"},
    "QUALITY_CHECK": {"REVIEWING", "ACCEPTED", "REPAIRING", "REASSESSMENT_REQUIRED"},
    "REVIEWING": {"REPAIRING", "ACCEPTED", "REASSESSMENT_REQUIRED"},
    "REPAIRING": {"FUNCTION_VALIDATION", "REASSESSMENT_REQUIRED"},
    "REASSESSMENT_REQUIRED": {"DECISION_REQUIRED", "BLOCKED"},
    "DECISION_REQUIRED": set(),
    "BLOCKED": {"REASSESSMENT_REQUIRED"},
    "ACCEPTED": {"REVIEWING"},
}
RESULTS = {"PASS", "FAIL", "NOT RUN"}
NODE_STATUS = {"PENDING", "IN_PROGRESS", "BLOCKED", "COMPLETED", "SKIPPED"}
NODE_DONE = {"COMPLETED", "SKIPPED"}
REVIEW_LEVELS = {"R0", "R1", "R2", "R3"}
REVIEW_RESULTS = {"NOT_REQUIRED", "NOT_RUN", "PASS", "FAIL"}


def require(test, message):
    if not test:
        raise ValueError(message)


def fields(obj, names):
    require(isinstance(obj, dict), "expected object")
    for key in names.split():
        require(key in obj, f"missing field: {key}")


def label(value):
    return isinstance(value, str) and bool(value.strip())


def labels(items):
    return isinstance(items, list) and bool(items) and all(map(label, items))


def number(value):
    return type(value) is int and value >= 0


def index(items, key):
    require(isinstance(items, list), f"expected list indexed by {key}")
    result = {}
    for item in items:
        fields(item, key)
        ident = item[key]
        require(label(ident) and ident not in result, f"invalid or duplicate {key}: {ident}")
        result[ident] = item
    return result


def feature_branch(name):
    """A literal Git branch under feature/, never a refspec or revision expression."""
    if not name.startswith("feature/") or name.endswith(".") or ".." in name or "@{" in name:
        return False
    if re.search(r"[\x00-\x20\x7f~^:?*\[\\]", name):
        return False
    return all(part and not part.startswith(".") and not part.endswith(".lock") for part in name.split("/"))


def delivery_contract(c):
    plan = c.get("git_delivery")
    if plan is None:
        return
    fields(plan, "mode branch remote paths executor verifier")
    require(plan["mode"] in ("local", "remote") and label(plan["branch"]), "invalid delivery target")
    if plan["mode"] == "remote":
        require(label(plan["remote"]) and feature_branch(plan["branch"]),
                "expected a named remote and a feature branch")
    else:
        require(plan["remote"] is None, "local delivery has no remote target")
    require(labels(plan["paths"]) and len(set(plan["paths"])) == len(plan["paths"]), "missing or duplicate delivery paths")
    for path in plan["paths"]:
        require(not re.match(r"[/\\]|[A-Za-z]:", path) and "\\" not in path
                and all(part not in ("", ".", "..") for part in path.split("/")), "expected repository-relative file")
    require(all(plan[k] in c["roles"] for k in ("executor", "verifier")), "unknown delivery role")
    auth = c["authorization"]
    ops = (set(auth["allowed"]) - set(auth["prohibited"])) & {"stage", "commit", "push"}
    require("push" not in ops or plan["mode"] == "remote", "push requires an explicit remote target")
    require(not ops or label(c["authorization"]["reference"]), "missing delivery authorization reference")


def git_revision(value):
    return label(value) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value) and int(value, 16) != 0


def review_policy(data):
    """Legacy contracts keep the RC.4 independent-review gate. Explicit R0 may waive it."""
    review = data.get("review")
    if review is None:
        return {"legacy": True, "required": True, "level": None, "reason": None}
    require(isinstance(review, dict), "invalid review policy")
    level = review.get("level", review.get("default_level"))
    require(level in REVIEW_LEVELS, "declare a review level R0-R3")
    required = review.get("required", level != "R0")
    require(type(required) is bool and required == (level != "R0"), "review level/requirement conflict")
    require(label(review.get("reason")), "review policy needs a reason")
    timing = review.get("timing", "after_validation")
    require(timing in ("after_validation", "before_test"), "invalid review timing")
    scope = review.get("scope")
    if required:
        require(labels(scope), "required review needs explicit scope")
    # These are decisions recorded by the project, not risks inferred from the source.
    triggers = review.get("triggers", [])
    require(isinstance(triggers, list) and all(map(label, triggers)), "invalid review triggers")
    for trigger in triggers:
        floor = {"mandatory": "R1", "unknown_cause": "R1", "key_interface": "R2",
                 "hazardous_test": "R1", "major_architecture": "R3",
                 "critical_protection": "R3", "major_concurrency": "R3",
                 "major_resources": "R3"}.get(trigger)
        require(floor and level >= floor, f"invalid or insufficient review for {trigger}")
    if "hazardous_test" in triggers:
        require(timing == "before_test", "hazardous test requires prior review")
    require(required or timing != "before_test", "R0 cannot waive a pre-test review")
    return {"legacy": False, "required": required, "level": level, "timing": timing, "scope": scope}


def nodes_contract(data):
    nodes = data.get("nodes")
    if nodes is None:
        return {}
    indexed = index(nodes, "id")
    require(bool(indexed), "empty nodes")
    for item in indexed.values():
        require(label(item.get("goal")), f"{item['id']}: missing node goal")
        deps = item.get("depends_on", [])
        require(isinstance(deps, list) and all(map(label, deps)) and len(set(deps)) == len(deps),
                f"{item['id']}: invalid depends_on")
        for dep in deps:
            require(dep in indexed and dep != item["id"], f"{item['id']}: unknown dependency {dep}")
        if "paths" in item:
            require(isinstance(item["paths"], list) and all(map(label, item["paths"])),
                    f"{item['id']}: invalid paths")
        if "advance_when" in item:
            require(label(item["advance_when"]), f"{item['id']}: empty advance_when")
        if "verification" in item:
            require(isinstance(item["verification"], list) and all(map(label, item["verification"])),
                    f"{item['id']}: invalid verification ids")
    visiting, seen = set(), set()

    def walk(name):
        require(name not in visiting, "cyclic node dependency")
        if name in seen:
            return
        visiting.add(name)
        for dep in indexed[name].get("depends_on", []):
            walk(dep)
        visiting.remove(name)
        seen.add(name)

    for name in indexed:
        walk(name)
    return indexed


def check_nodes(c, s, planned):
    declared = nodes_contract(c)
    progress = s.get("nodes")
    current = s.get("current_node")
    if not declared:
        require(progress in (None, []) and current in (None, ""), "node progress without a node plan")
        return declared
    if planned and progress in (None, []) and current in (None, ""):
        return declared
    require(isinstance(progress, list), "missing node progress")
    recorded = index(progress, "id")
    require(set(recorded) == set(declared), "node coverage mismatch")
    if current not in (None, ""):
        require(current in declared, "unknown current node")
    for ident, item in recorded.items():
        require(item.get("status") in NODE_STATUS, f"{ident}: invalid node status")
        for key in ("candidate", "evidence"):
            if item.get(key) not in (None, ""):
                require(label(item[key]), f"{ident}: invalid {key}")
        if item.get("status") in NODE_DONE | {"IN_PROGRESS"}:
            for dep in declared[ident].get("depends_on", []):
                require(recorded[dep].get("status") in NODE_DONE, f"{ident}: blocked by {dep}")
        if item.get("status") == "COMPLETED":
            require(label(item.get("evidence")), f"{ident}: completed node needs evidence")
        if item.get("status") == "SKIPPED":
            require(label(item.get("reason")), f"{ident}: skipped node needs a reason")
    return declared


def check_commits(c, s):
    commits = s.get("commits")
    if commits is None:
        return
    require(isinstance(commits, list), "invalid commits")
    declared = nodes_contract(c)
    seen = set()
    for item in commits:
        require(isinstance(item, dict) and git_revision(item.get("sha")), "commit needs a full SHA")
        require(item["sha"] not in seen, "duplicate commit SHA")
        seen.add(item["sha"])
        if item.get("node_id") not in (None, ""):
            require(not declared or item["node_id"] in declared, "commit node_id is not in the plan")
        if "verification" in item:
            require(item["verification"] in RESULTS, "invalid commit verification snapshot")


def check_todos(s):
    todos = s.get("todos")
    if todos is None:
        return
    require(isinstance(todos, list) and all(map(label, todos)), "invalid todos")


def reuse_ok(item, candidate, previous_revision=None):
    reuse = item.get("reuse")
    if reuse in (None, {}):
        return False
    require(isinstance(reuse, dict), "invalid evidence reuse")
    source = reuse.get("from_revision")
    target = reuse.get("candidate")
    require(label(reuse.get("basis")) and git_revision(source) and git_revision(target),
            "incomplete evidence reuse")
    require(target == candidate, "reuse candidate mismatch")
    recorded = item.get("revision")
    if git_revision(recorded or ""):
        require(source == recorded, "reuse does not cite the recorded verification revision")
    if previous_revision:
        require(source == previous_revision, "reuse does not cite the prior revision")
    return True


def check_evidence_binding(c, s, verification):
    candidate = s.get("candidate")
    commits = {item["sha"] for item in s.get("commits") or [] if isinstance(item, dict)}
    needs_revision = bool(commits or s.get("nodes") or c.get("review"))
    if needs_revision:
        require(git_revision(candidate), "explicit review or node delivery requires a full candidate SHA")
    if commits:
        require(candidate in commits, "accepted candidate is not a recorded Feature commit")
    for ident, item in verification.items():
        revision = item.get("revision")
        if revision not in (None, ""):
            require(label(revision), f"{ident}: invalid verification revision")
        if item.get("reuse") not in (None, {}):
            require(git_revision(candidate), f"{ident}: reuse requires a candidate SHA")
            reuse_ok(item, candidate)
        if not git_revision(candidate):
            continue
        if revision == candidate or reuse_ok(item, candidate):
            continue
        require(not needs_revision and revision in (None, ""),
                f"{ident}: verification revision differs from current candidate")


def check_review(c, s, *, before_test=False):
    policy = review_policy(c)
    record = s.get("review_disposition") or {}
    if before_test:
        require(s["state"] == "FUNCTION_VALIDATION" and policy.get("timing") == "before_test",
                "need active validation and mandatory pre-test review")
        require(not any(i["classification"] in ("BLOCKING", "DECISION_REQUIRED") and i["status"] != "CLOSED"
                        for i in s["issues"]), "unresolved test blocker or decision")
    if not policy["required"]:
        require(record.get("status") == "NOT_REQUIRED" and label(record.get("reason")),
                "record NOT_REQUIRED review disposition")
        return
    if not before_test:
        require(any(event["to"] == "REVIEWING" for event in s["events"]), "required review path missing")
    if policy["legacy"]:
        require(s["full_reviews_used"] or not c["budget"]["full_reviews"], "missing candidate or required review")
        require("review_disposition" not in s or record.get("status") == "PASS", "required review not PASS")
        return
    require(record.get("status") == "PASS" and label(record.get("evidence")), "required review not PASS")
    require(record.get("level") == policy["level"] and record.get("timing") == policy["timing"],
            "review level or timing mismatch")
    require(labels(record.get("scope")) and set(policy["scope"]) <= set(record["scope"]),
            "required scope not covered")
    require(record.get("independent") is True and record.get("reviewer") == c["roles"]["reviewer"],
            "independent review by assigned reviewer required")
    candidate = s["candidate"]
    require(git_revision(candidate) and record.get("revision") == candidate, "review candidate mismatch")
    if policy["level"] == "R3":
        require(s["full_reviews_used"] > 0, "R3 requires a recorded full review")


def check_artifacts(c, s, root=None):
    """Inspect current handoff records. Only open files under an explicitly provided build directory."""
    required = c.get("required_artifacts", [])
    records = index(s.get("artifacts", []), "path")
    require(set(required) <= records.keys(), "missing required artifact")
    if root is not None:
        root = root.resolve(strict=True)
        require(root.is_dir() and records, "need build directory and artifact records")
    for name, item in records.items():
        require(git_revision(s["candidate"]) and item.get("revision") == s["candidate"]
                and item.get("source_matches_commit") is True, f"{name}: rebuild from the candidate")
        require(item.get("build") == "PASS" and all(label(item.get(k)) for k in
                ("branch", "command", "toolchain", "configuration", "evidence")), f"{name}: missing build evidence")
        delivery = c.get("git_delivery") or {}
        if delivery.get("branch"):
            require(item["branch"] == delivery["branch"], f"{name}: build branch mismatch")
        digest = item.get("sha256")
        require(label(digest) and re.fullmatch("[0-9a-f]{64}", digest), f"{name}: invalid SHA-256")
        if "flash" in item:
            flash = item["flash"]
            fields(flash, "sha256 result verify test evidence")
            require(flash["sha256"] == digest and label(flash["evidence"])
                    and all(flash[k] in RESULTS for k in ("result", "verify", "test")),
                    f"{name}: inconsistent flash record")
        if root is not None:
            path = Path(name)
            require(not path.anchor and ".." not in path.parts, "expected relative artifact path")
            file = (root / path).resolve(strict=True)
            require(file.is_relative_to(root) and file.is_file(), "artifact outside build directory")
            with file.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == digest, f"{name}: digest mismatch")


def check_acceptance(c, s, verification, blocking, decisions):
    require(all(r.get("outcome") != "PENDING" for r in s["rounds"]), "unfinished repair verification")
    require(not blocking and not decisions, "open blocking issue or required decision")
    require(label(s["candidate"]), "missing candidate")
    require(all(v["result"] == "PASS" for v in verification.values()), "required verification not PASS")
    declared = nodes_contract(c)
    if declared:
        recorded = index(s.get("nodes") or [], "id")
        require(recorded and all(recorded[ident].get("status") in NODE_DONE for ident in declared),
                "task ACCEPTED requires every node COMPLETED or SKIPPED")
    check_review(c, s)
    check_artifacts(c, s)
    check_evidence_binding(c, s, verification)


def check_delivery(c, s):
    plan = c.get("git_delivery")
    record = s.get("git_delivery")
    if plan is None:
        require(record is None, "delivery record without a contract")
        return
    accepted = s["state"] == "ACCEPTED"
    if record is None:
        require(not accepted, "pending Git delivery: missing checkpoint evidence")
        return
    fields(record, "branch actions")
    require(record["branch"] == plan["branch"], "delivery branch mismatch")
    actions = index(record["actions"], "operation")
    for op, action in actions.items():
        auth = c["authorization"]
        require(op in ("stage", "commit", "push") and op in auth["allowed"] and op not in auth["prohibited"],
                f"unauthorized delivery operation: {op}")
        role = plan["executor"]
        require(action.get("role") == role and action.get("actor") == c["roles"][role]
                and label(action.get("evidence")), f"{op}: wrong executor or missing evidence")
        if op == "push":
            require(action.get("remote") == plan["remote"] and action.get("branch") == plan["branch"],
                    "push target outside authorization")
    if not accepted:
        return
    fields(record, "commit committed_paths pending_paths scope_evidence verified_by")
    sha = record["commit"]
    require(git_revision(sha) and sha == s["candidate"], "delivery commit/candidate mismatch")
    require(git_revision(s["git_baseline"]) and s["git_baseline"] != sha,
            "delivery must change task paths from a distinct baseline commit")
    require(record["pending_paths"] == [] and labels(record["committed_paths"])
            and sorted(record["committed_paths"]) == sorted(plan["paths"]) and label(record["scope_evidence"]),
            "pending or out-of-scope task paths in delivery")
    require({"stage", "commit"} <= actions.keys(), "missing authorized stage/commit evidence")
    require(actions["commit"].get("revision") == sha, "commit action revision mismatch")
    require(all(v.get("revision") == sha for v in s["verification"]), "verification revision differs from delivery")
    verifier = record["verified_by"]
    role = plan["verifier"]
    fields(verifier, "role actor evidence")
    require(verifier["role"] == role and verifier["actor"] == c["roles"][role] and label(verifier["evidence"]),
            "wrong delivery verifier or missing evidence")
    if plan["mode"] == "remote":
        remote = record.get("remote")
        fields(remote, "name branch tip contains evidence")
        require(remote["name"] == plan["remote"] and remote["branch"] == plan["branch"]
                and git_revision(remote["tip"]) and remote["tip"] != s["git_baseline"]
                and remote["contains"] == sha and label(remote["evidence"]),
                "missing target remote branch containment evidence")


def contract(data):
    fields(data, "task_id contract_version stage module goal in_scope out_of_scope constraints acceptance "
                 "roles budget completion stop authorization amendments")
    for key in ("task_id", "module", "goal", "completion", "stop"):
        require(label(data[key]), f"empty {key}")
    require(number(data["contract_version"]) and data["contract_version"] > 0, "invalid contract version")
    require(data["stage"] in ("S0", "S1", "S2", "S3", "S4"), "invalid stage")
    for key in ("in_scope", "out_of_scope", "constraints"):
        require(isinstance(data[key], list) and all(map(label, data[key])), f"invalid {key}")
    require(bool(data["in_scope"]), "missing scope")
    fields(data["roles"], "orchestrator implementer reviewer owner")
    for role in ("orchestrator", "implementer", "reviewer", "owner"):
        require(label(data["roles"][role]), f"missing role: {role}")
    fields(data["authorization"], "reference allowed prohibited")
    for key in ("allowed", "prohibited"):
        require(isinstance(data["authorization"][key], list) and all(map(label, data["authorization"][key])),
                f"invalid authorization.{key}")
    budget = data["budget"]
    fields(budget, "full_reviews task_repair_rounds per_cluster_rounds")
    require(all(number(budget[k]) for k in ("full_reviews", "task_repair_rounds", "per_cluster_rounds")), "invalid budget")
    criteria = index(data["acceptance"], "id")
    require(bool(criteria), "missing acceptance criteria")
    for item in criteria.values():
        require(all(label(item.get(k)) for k in ("condition", "verification", "evidence_location")), "incomplete criterion")
    require(isinstance(data["amendments"], list), "invalid amendments")
    versions = []
    for item in data["amendments"]:
        fields(item, "version reason impact approval")
        require(all(label(item[k]) for k in ("reason", "impact", "approval")), "unapproved amendment")
        versions.append(item["version"])
    require(versions == list(range(2, data["contract_version"] + 1)), "missing amendment history")
    review_policy(data)
    if "required_artifacts" in data:
        require(labels(data["required_artifacts"]), "declare required artifact paths")
    nodes_contract(data)
    return criteria


def legal(source, target, resume):
    if source not in NEXT or target not in NEXT:
        return False
    if target in NEXT[source]:
        return True
    if source in {"BLOCKED", "DECISION_REQUIRED"} and target in {"PLANNED", resume}:
        return True
    return source != "ACCEPTED" and target in {"BLOCKED", "DECISION_REQUIRED"} and target != source


def events(state):
    history = state["events"]
    require(isinstance(history, list), "invalid events")
    last = None
    for event in history:
        fields(event, "sequence from to actor contract_version reason evidence")
        require(number(event["sequence"]) and event["sequence"] > 0, "invalid event sequence")
        require(all(label(event[k]) for k in ("actor", "reason", "evidence")), "missing transition evidence")
        require(number(event["contract_version"]) and 0 < event["contract_version"] <= state["contract_version"],
                "invalid event contract version")
        resume = event.get("resume_state")
        if last and last["to"] in {"BLOCKED", "DECISION_REQUIRED"}:
            resume = last["from"]
        require(legal(event["from"], event["to"], resume), f"illegal transition: {event['from']} -> {event['to']}")
        if last:
            require(event["from"] == last["to"] and event["sequence"] == last["sequence"] + 1,
                    "discontinuous event log")
        last = event
    seq = state["checkpoint"]["sequence"]
    require(number(seq), "invalid checkpoint sequence")
    if last:
        require((last["to"], last["sequence"], last["contract_version"]) ==
                (state["state"], seq, state["contract_version"]), "checkpoint/event mismatch")
    elif seq or state["state"] != "PLANNED":
        raise Unconfirmed("supply the last checkpoint event")


def validate(c, s):
    criteria = contract(c)
    delivery_contract(c)
    fields(s, "task_id contract_version stage state git_baseline candidate review_scope issues rounds "
              "full_reviews_used remaining cluster_rounds_used verification checkpoint events")
    require(all(c[k] == s[k] for k in ("task_id", "contract_version", "stage")), "contract/state mismatch")
    status = s["state"]
    require(status in NEXT, "invalid state")
    if status != "PLANNED":
        require(label(c["authorization"]["reference"]) and labels(c["authorization"]["allowed"]), "missing authorization")
        require(label(s["git_baseline"]) and labels(s["review_scope"]), "missing baseline or review scope")
    fields(s["checkpoint"], "sequence last_action next_action resume_state")
    require(all(label(s["checkpoint"][k]) for k in ("last_action", "next_action")), "empty checkpoint action")
    if status in {"BLOCKED", "DECISION_REQUIRED"}:
        require(s["checkpoint"]["resume_state"] in NEXT, "missing recovery checkpoint")
    events(s)
    if status in {"BLOCKED", "DECISION_REQUIRED"}:
        require(s["checkpoint"]["resume_state"] == s["events"][-1]["from"], "recovery checkpoint mismatch")
    issues = index(s["issues"], "id")
    rounds = index(s["rounds"], "id")
    counts = Counter()
    for rid, entry in rounds.items():
        fields(entry, "clusters change verification incremental_review")
        if not labels(entry["clusters"]):
            raise Unconfirmed(f"{rid}: confirm root cluster")
        require(len(set(entry["clusters"])) == len(entry["clusters"]), f"{rid}: duplicate cluster")
        require(label(entry["change"]), f"{rid}: missing actual change")
        require(all(label(entry[k]) for k in ("verification", "incremental_review")),
                f"{rid}: record results or explicitly mark pending")
        counts.update(entry["clusters"])
    blocking = []
    decisions = []
    associated = set()
    for issue in issues.values():
        fields(issue, "classification status requirement evidence reason hypothesis round_ids reopen_if")
        require(all(label(issue[k]) for k in ("requirement", "evidence", "reason", "hypothesis", "reopen_if")),
                f"{issue['id']}: incomplete issue")
        kind = issue["classification"]
        require(kind in {"BLOCKING", "DEFERRED", "SUGGESTION", "DECISION_REQUIRED"}, "invalid classification")
        require(issue["status"] in {"OPEN", "IN_REPAIR", "CLOSED", "QUEUED"}, "invalid issue status")
        if kind == "BLOCKING" and not label(issue.get("cluster")):
            raise Unconfirmed(f"{issue['id']}: confirm root cluster")
        ids = issue["round_ids"]
        require(isinstance(ids, list) and len(ids) == len(set(ids)), "invalid issue round IDs")
        for rid in ids:
            require(rid in rounds and issue.get("cluster") in rounds[rid]["clusters"], "issue/round mismatch")
            associated.add((rid, issue["cluster"]))
        if issue["status"] != "CLOSED":
            if kind == "BLOCKING":
                blocking.append(issue)
            if kind == "DECISION_REQUIRED":
                decisions.append(issue)
    require(associated == {(rid, cl) for rid, r in rounds.items() for cl in r["clusters"]}, "unlinked repair round")
    if status == "REPAIRING":
        require(blocking, "no confirmed blocking issue for repair")
    b = c["budget"]
    require(isinstance(s["cluster_rounds_used"], dict) and all(map(number, s["cluster_rounds_used"].values()))
            and dict(counts) == s["cluster_rounds_used"], "cluster ledger mismatch")
    require(all(v <= b["per_cluster_rounds"] for v in counts.values()), "root cluster budget exceeded")
    used = s["full_reviews_used"]
    require(number(used), "invalid full review count")
    expected = {"task_repair_rounds": b["task_repair_rounds"] - len(rounds), "full_reviews": b["full_reviews"] - used}
    require(s["remaining"] == expected and all(map(number, s["remaining"].values())), "task/review budget mismatch")
    verification = index(s["verification"], "acceptance_id")
    require(set(verification) == set(criteria), "acceptance coverage mismatch")
    for v in verification.values():
        require(v.get("result") in RESULTS, "invalid verification result")
        require(v["result"] == "NOT RUN" or label(v.get("evidence")), "missing verification evidence")
        if v.get("reuse") not in (None, {}):
            require(git_revision(s.get("candidate") or ""), "reuse requires a candidate SHA")
            reuse_ok(v, s.get("candidate"))
    check_nodes(c, s, status == "PLANNED")
    check_commits(c, s)
    check_todos(s)
    if s.get("review_disposition") is not None:
        disposition = s["review_disposition"]
        require(isinstance(disposition, dict) and disposition.get("status") in REVIEW_RESULTS,
                "invalid review disposition")
        require(label(disposition.get("reason") or disposition.get("evidence")),
                "review disposition needs a reason or evidence")
    exhausted = [i for i in blocking if not expected["task_repair_rounds"]
                 or counts[i["cluster"]] >= b["per_cluster_rounds"]]
    if exhausted and status in {"BLOCKED", "DECISION_REQUIRED"}:
        failed = Counter(cluster for r in rounds.values() if r.get("outcome") == "FAIL" for cluster in r["clusters"])
        if any(failed[i["cluster"]] >= b["per_cluster_rounds"] > 0 for i in exhausted):
            require(any(e["from"] == "REASSESSMENT_REQUIRED" for e in s["events"]),
                    "REASSESSMENT_REQUIRED: record the reassessment before waiting for a decision")
    if exhausted and status not in {"BLOCKED", "REASSESSMENT_REQUIRED", "DECISION_REQUIRED"}:
        # A charged last round can still be tested and reviewed, never charged again.
        last = next(reversed(rounds), None)
        in_flight = (last and rounds[last].get("outcome") == "PENDING"
                     and all(i["status"] == "IN_REPAIR" and last in i["round_ids"] for i in exhausted))
        require(in_flight and status in {"REPAIRING", "FUNCTION_VALIDATION", "QUALITY_CHECK", "REVIEWING"},
                "REASSESSMENT_REQUIRED: exhausted repair budget with unresolved blocker")
    if status == "ACCEPTED":
        check_acceptance(c, s, verification, blocking, decisions)
    check_delivery(c, s)


def compare(c, s, old_c, old):
    validate(old_c, old)
    require(old["task_id"] == s["task_id"], "different task")
    if c != old_c:
        require(c["contract_version"] == old_c["contract_version"] + 1 and
                c["amendments"][:-1] == old_c["amendments"], "unrecorded contract change")
        require(c["budget"] == old_c["budget"], "cannot renew task budget")
    require(s["full_reviews_used"] >= old["full_reviews_used"], "full review count reset")
    for before, after in zip(old["rounds"], s["rounds"]):
        require(all(before[k] == after[k] for k in ("id", "clusters", "change")), "repair history rewritten")
        if before.get("outcome") in ("PASS", "FAIL"):
            require(before["outcome"] == after.get("outcome"), "completed round reopened")
    require(len(s["rounds"]) >= len(old["rounds"]), "repair history truncated")
    require(s["remaining"]["task_repair_rounds"] <= old["remaining"]["task_repair_rounds"]
            and s["remaining"]["full_reviews"] <= old["remaining"]["full_reviews"], "task budget reset")
    old_commits = [item.get("sha") for item in old.get("commits") or []]
    new_commits = [item.get("sha") for item in s.get("commits") or []]
    require(new_commits[:len(old_commits)] == old_commits, "commit history rewritten")
    if git_revision(old.get("candidate") or "") and git_revision(s.get("candidate") or "") \
            and old["candidate"] != s["candidate"]:
        previous = index(old["verification"], "acceptance_id")
        current_verification = index(s["verification"], "acceptance_id")
        for ident, item in current_verification.items():
            prior = previous.get(ident)
            if item.get("result") != "PASS" or not prior or prior.get("result") != "PASS":
                continue
            bound = item.get("revision")
            reused = reuse_ok(item, s["candidate"], prior.get("revision") or old["candidate"])
            require(bound == s["candidate"] or reused, f"{ident}: stale verification after candidate change")
    current = index(s["issues"], "id")
    for i in old["issues"]:
        updated = current.get(i["id"])
        require(updated and updated.get("cluster") == i.get("cluster")
                and updated["round_ids"][:len(i["round_ids"])] == i["round_ids"], "issue history lost")
        if i["classification"] == "BLOCKING" and updated["classification"] != "BLOCKING":
            require(c != old_c or label(updated.get("decision_evidence")), "missing reclassification decision")
    seq = old["checkpoint"]["sequence"]
    known = {e["sequence"]: e for e in old["events"]}
    require(all(known[e["sequence"]] == e for e in s["events"] if e["sequence"] in known),
            "checkpoint evidence rewritten")
    delta = [e for e in s["events"] if e["sequence"] > seq]
    if delta:
        require(delta[0]["sequence"] == seq + 1 and delta[0]["from"] == old["state"], "checkpoint gap")
        if delta[0]["from"] in {"BLOCKED", "DECISION_REQUIRED"}:
            require(legal(old["state"], delta[0]["to"], old["checkpoint"]["resume_state"]), "invalid recovery")
        for event in delta:
            if event["to"] == "PLANNED":
                require(c != old_c, "replanning requires an approved contract revision")
    else:
        require(s["state"] == old["state"] and s["checkpoint"]["sequence"] == seq, "missing transition")
    if len(s["rounds"]) > len(old["rounds"]):
        require(old["state"] == "REPAIRING" or s["state"] == "REPAIRING"
                or any(e["to"] == "REPAIRING" for e in delta), "repair outside authorized state")
    if old["full_reviews_used"] and s["full_reviews_used"] > old["full_reviews_used"]:
        require(c != old_c, "full review restarted without revised scope")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--previous-contract", type=Path)
    parser.add_argument("--before-hazardous-test", action="store_true", help="check review prerequisites only")
    parser.add_argument("--artifact-root", type=Path, help="also hash actual files below this build directory")
    args = parser.parse_args()
    s = {}
    try:
        c, s = read(args.contract), read(args.state)
        if isinstance(s, dict):
            print("task", s.get("task_id"), "stage", s.get("stage"), "state", s.get("state"), "remaining", s.get("remaining"))
        validate(c, s)
        if args.before_hazardous_test:
            check_review(c, s, before_test=True)
            check_artifacts(c, s)
        if args.artifact_root is not None:
            check_artifacts(c, s, args.artifact_root)
            print("Artifact digests match; build provenance requires independent evidence")
        if args.previous_contract and not args.previous:
            raise ValueError("--previous-contract requires --previous")
        if args.previous:
            compare(c, s, read(args.previous_contract) if args.previous_contract else c, read(args.previous))
        else:
            print("History NOT RUN: static snapshot only")
    except (Unconfirmed, FileNotFoundError) as error:
        print("NOT RUN: cannot authorize continuation;", error)
        return 2
    except (KeyError, TypeError, OSError, ValueError) as error:
        print("FAIL: stop and reconcile records;", error)
        return 1
    if args.before_hazardous_test:
        print("Pre-test records consistent; hardware authorization and safety checks still required")
    action = {"PLANNED": "confirm contract, authorization and preflight", "IMPLEMENTING": "implement scoped work",
              "FUNCTION_VALIDATION": "validate current candidate", "QUALITY_CHECK": "check required constraints",
              "REVIEWING": "review current evidence within scope", "REPAIRING": "continue the authorized round",
              "ACCEPTED": "stop", "BLOCKED": "wait for blocker evidence", "DECISION_REQUIRED": "obtain owner decision",
              "REASSESSMENT_REQUIRED": "prepare reassessment report"}
    if c.get("git_delivery") and s["state"] == "REVIEWING":
        action["REVIEWING"] = "verify scoped Git delivery and tested revision; delegate authorized pending operations"
    policy = review_policy(c) if isinstance(c, dict) and "budget" in c else {"required": True, "legacy": True}
    if s.get("state") == "QUALITY_CHECK" and not policy["required"]:
        action["QUALITY_CHECK"] = "accept if required evidence is complete; otherwise repair or block"
    if s.get("state") == "FUNCTION_VALIDATION":
        action["FUNCTION_VALIDATION"] = "validate current candidate; repair directly when the cause is known"
        if policy.get("timing") == "before_test" and not args.before_hazardous_test:
            action["FUNCTION_VALIDATION"] = "check --before-hazardous-test before hazardous validation"
    if s.get("current_node"):
        print("node", s.get("current_node"), "candidate", s.get("candidate"))
    print("PASS: consistent record; permitted next:", action[s["state"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
