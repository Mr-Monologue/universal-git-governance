"""Run the distributed W02 entry points from an isolated installation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from scripts import skill_dist_support as dist


NAME = "engineering-workflow"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def move(state, target):
    event = {"sequence": state["checkpoint"]["sequence"] + 1, "from": state["state"], "to": target,
             "actor": "fixture reviewer", "reason": "scenario action", "evidence": "fixture log",
             "contract_version": state["contract_version"]}
    state["events"].append(event)
    state["state"] = target
    state["checkpoint"]["sequence"] = event["sequence"]


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*")}


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = dist.archive(dist.package(NAME))
        dist.validate_archive(cls.payload, NAME)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="w02-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / "candidate.zip"
        self.archive.write_bytes(self.payload)
        self.project = self.root / "p"
        root = self.project / ".agents/skills"
        with zipfile.ZipFile(self.archive) as bundle:
            bundle.extractall(root)
        self.package = root / NAME
        self.contract = read(self.package / "assets/task-contract.json")
        self.contract["authorization"].update(reference="fixture owner OK", allowed=["implementation and test"])
        self.state = read(dist.ROOT / "examples/workflow/handover.json")

    def write(self, name, data):
        target = self.project / name
        target.write_text(json.dumps(data), encoding="utf-8")
        return target

    def cli(self, script, *args, code=0):
        before = snapshot(self.project)
        run = subprocess.run([sys.executable, "-I", "-S", "-B", self.package / "scripts" / script, *args],
                             cwd=self.project, capture_output=True)
        self.assertEqual(snapshot(self.project), before)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        return run.stdout.decode("ascii", errors="replace")

    def validate(self, old=None, code=0, old_contract=None):
        extra = []
        if old is not None:
            extra.extend(["--previous", self.write("old.json", old)])
        if old_contract is not None:
            extra.extend(["--previous-contract", self.write("old-contract.json", old_contract)])
        return self.cli("validate_state.py", self.write("contract.json", self.contract),
                        self.write("state.json", self.state), *extra, code=code)

    def reviewed_candidate(self, level, trigger, timing="after_validation"):
        self.contract["review"] = dict(level=level, scope=["port.write"], reason="port contract",
                                       timing=timing, triggers=[trigger])
        self.state = read(self.package / "assets/task-state.json")
        self.state.update(git_baseline="b" * 40, candidate="a" * 40, review_scope=["port.write"])
        move(self.state, "IMPLEMENTING")
        move(self.state, "FUNCTION_VALIDATION")
        self.state["review_disposition"] = dict(
            status="PASS", revision=self.state["candidate"], evidence="signed review log",
            level=level, scope=["port.write"], timing=timing, independent=True,
            reviewer=self.contract["roles"]["reviewer"])
        if level == "R3":
            self.state["full_reviews_used"] = 1
            self.state["remaining"]["full_reviews"] = 0
        if timing == "after_validation":
            self.finish_validation()

    def finish_validation(self):
        self.state["verification"][0].update(result="PASS", revision=self.state["candidate"], evidence="host log")
        move(self.state, "QUALITY_CHECK")
        if self.contract["review"]["level"] != "R0":
            move(self.state, "REVIEWING")
        move(self.state, "ACCEPTED")

    def check_gate(self, *options, code=0):
        return self.cli("validate_state.py", self.write("contract.json", self.contract),
                        self.write("state.json", self.state), *options, code=code)

    def test_scoped_review_binds_candidate_level_scope_and_independence(self):
        for level, trigger in (("R1", "unknown_cause"), ("R2", "key_interface"), ("R3", "major_architecture")):
            with self.subTest(level=level):
                self.reviewed_candidate(level, trigger)
                self.validate()
                record = self.state.pop("review_disposition")
                self.validate(code=1)
                for invalid in (dict(status="NOT_RUN"), dict(status="FAIL"), dict(revision="c" * 40),
                                dict(scope=["unrelated"]), dict(independent=False), dict(evidence="")):
                    self.state["review_disposition"] = {**record, **invalid}
                    self.validate(code=1)
                self.state["review_disposition"] = record
                if level == "R3":
                    self.state["full_reviews_used"] = 0
                    self.state["remaining"]["full_reviews"] = 1
                    self.validate(code=1)

    def test_hazardous_test_requires_prior_review_even_before_acceptance(self):
        self.reviewed_candidate("R3", "critical_protection", "before_test")
        self.contract["review"]["triggers"].append("hazardous_test")
        gate = "--before-hazardous-test"
        self.check_gate(gate)
        record = self.state.pop("review_disposition")
        self.check_gate(gate, code=1)
        self.state["review_disposition"] = {**record, "timing": "after_validation"}
        self.check_gate(gate, code=1)
        self.state["review_disposition"] = record
        self.finish_validation()
        self.validate()
        self.contract["review"]["level"] = "R0"
        self.contract["review"]["timing"] = "after_validation"
        self.state["review_disposition"] = dict(status="NOT_REQUIRED", reason="host tests passed")
        self.validate(code=1)

    def test_r0_rejects_symbolic_candidate_with_old_pass(self):
        self.reviewed_candidate("R0", "mandatory")
        self.contract["review"]["triggers"] = []
        self.state["review_disposition"] = dict(status="NOT_REQUIRED", reason="host coverage")
        self.validate()
        self.state["candidate"] = "HEAD"
        self.assertIn("full candidate SHA", self.validate(code=1))
        self.state["candidate"] = "c" * 40
        self.assertIn("verification revision differs", self.validate(code=1))

    def test_r0_artifact_bytes_and_build_source_are_separate_gates(self):
        self.reviewed_candidate("R0", "mandatory")
        self.state["review_disposition"] = dict(status="NOT_REQUIRED", reason="host coverage")
        self.validate(code=1)
        self.contract["review"]["triggers"] = []
        self.contract["required_artifacts"] = ["demo.hex"]
        self.validate(code=1)
        artifact = self.project / "demo.hex"
        artifact.write_bytes(b":00000001FF\\n")
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        record = dict(path=artifact.name, revision=self.state["candidate"], branch="feature/host",
                      build="PASS", toolchain="fixture", configuration="host", command="fixture build",
                      evidence="build log", sha256=digest, source_matches_commit=True)
        self.state["artifacts"] = [record]
        args = ("--artifact-root", self.project)
        self.assertIn("digests match", self.check_gate(*args))
        for invalid in (dict(source_matches_commit=False), dict(revision="e" * 40),
                        dict(evidence=""), dict(build="FAIL"), dict(flash=dict(
                            sha256="f" * 64, result="PASS", verify="PASS", test="NOT RUN", evidence="log"))):
            self.state["artifacts"] = [{**record, **invalid}]
            self.check_gate(*args, code=1)
        self.state["artifacts"] = [record]
        artifact.write_bytes(b"other build")
        self.assertIn("digest mismatch", self.check_gate(*args, code=1))

    def test_normal_acceptance_suggestion_no_charge(self):
        self.state.update(issues=[], rounds=[], cluster_rounds_used={})
        self.state["remaining"]["task_repair_rounds"] = 2
        idea = deepcopy(read(dist.ROOT / "examples/workflow/handover.json")["issues"][0])
        idea.update(classification="SUGGESTION", status="QUEUED", round_ids=[])
        self.state["issues"].append(idea)
        previous = deepcopy(self.state)
        move(self.state, "ACCEPTED")
        self.assertIn("permitted next: stop", self.validate(previous))

    def test_repair_and_incremental_review(self):
        previous = deepcopy(self.state)
        previous.update(rounds=[], issues=[], cluster_rounds_used={})
        previous["remaining"]["task_repair_rounds"] = 2
        previous["issues"] = [dict(self.state["issues"][0], round_ids=[], status="OPEN")]
        move(previous, "REPAIRING")
        self.state["events"] = deepcopy(previous["events"])
        self.state["checkpoint"] = deepcopy(previous["checkpoint"])
        self.state["state"] = "REPAIRING"
        for target in ("FUNCTION_VALIDATION", "QUALITY_CHECK", "REVIEWING"):
            move(self.state, target)
        self.assertIn("PASS", self.validate(previous))
        previous = deepcopy(self.state)
        self.state["issues"][0]["status"] = "CLOSED"
        self.state["rounds"][0]["incremental_review"] = "review result E2"
        move(self.state, "ACCEPTED")
        self.assertIn("stop", self.validate(previous))

    def delivery(self, remote=True):
        sha = "a" * 40
        branch = "feature/count"
        executor = self.contract["roles"]["implementer"]
        verifier = self.contract["roles"]["reviewer"]
        plan = dict(mode="remote" if remote else "local", branch=branch, remote="origin" if remote else None,
                    paths=["count.py"], executor="implementer", verifier="reviewer")
        self.contract["git_delivery"] = plan
        self.contract["authorization"]["allowed"].extend(["stage", "commit"])
        self.state["git_baseline"] = "1" * 40
        self.state["issues"][0]["status"] = "CLOSED"
        self.state["candidate"] = self.state["verification"][0]["revision"] = sha
        actions = [dict(operation=op, role="implementer", actor=executor, evidence="scoped index and commit")
                   for op in ("stage", "commit")]
        actions[1]["revision"] = sha
        record = dict(branch=branch, commit=sha, committed_paths=["count.py"], pending_paths=[],
                      scope_evidence="scoped status and diff; unrelated notes and logs excluded", actions=actions,
                      verified_by=dict(role="reviewer", actor=verifier, evidence="candidate comparison"))
        if remote:
            self.contract["authorization"]["allowed"].append("push")
            actions.append(dict(operation="push", role="implementer", actor=executor, remote="origin",
                                branch=branch, evidence="feature delivery receipt"))
            record["remote"] = dict(name="origin", branch=branch, tip=sha, contains=sha, evidence="target ref query")
        self.state["git_delivery"] = record
        move(self.state, "ACCEPTED")
        return plan, record

    def test_dirty_task_even_when_heads_match(self):
        _, record = self.delivery()
        record["pending_paths"] = ["count.py"]
        self.assertIn("pending or out-of-scope", self.validate(code=1))
        record["pending_paths"] = []
        self.state["git_baseline"] = record["commit"]
        self.assertIn("distinct baseline", self.validate(code=1))
        self.state["events"].pop()
        self.state["checkpoint"]["sequence"] -= 1
        self.state["state"] = "REVIEWING"
        self.assertIn("delegate authorized pending operations", self.validate())

    def test_required_remote_missing_or_stale(self):
        _, record = self.delivery()
        record["remote"]["contains"] = "b" * 40
        self.assertIn("containment", self.validate(code=1))
        record["remote"].update(contains=record["commit"], tip=self.state["git_baseline"])
        self.assertIn("containment", self.validate(code=1))

    def test_executor_and_push_authorization(self):
        plan, record = self.delivery()
        push = record["actions"][-1]
        push.update(role="orchestrator", actor=self.contract["roles"]["orchestrator"])
        self.assertIn("wrong executor", self.validate(code=1))
        push.update(role="implementer", actor=self.contract["roles"]["implementer"])
        self.contract["authorization"]["prohibited"].append("push")
        self.assertIn("unauthorized delivery operation: push", self.validate(code=1))
        self.contract["authorization"]["prohibited"].remove("push")
        self.contract["authorization"]["allowed"].remove("push")
        self.assertIn("unauthorized delivery operation: push", self.validate(code=1))
        for invalid in ("hotfix/count", "feature/count:refs/heads/main"):
            plan["branch"] = record["branch"] = record["remote"]["branch"] = push["branch"] = invalid
            self.assertIn("feature branch", self.validate(code=1))

    def test_scoped_remote_delivery_and_tested_version(self):
        _, record = self.delivery()
        record["remote"]["tip"] = "b" * 40  # A containing descendant is also a valid target.
        self.assertIn("permitted next: stop", self.validate())
        self.state["verification"][0]["revision"] = "c" * 40
        self.assertIn("verification revision", self.validate(code=1))

    def test_local_delivery_and_unrelated_files(self):
        _, record = self.delivery(remote=False)
        self.assertIn("permitted next: stop", self.validate())
        record["committed_paths"].append("logs/run.log")
        self.assertIn("out-of-scope", self.validate(code=1))

    def test_two_rounds_and_renumbered_root(self):
        previous = deepcopy(self.state)
        move(self.state, "REPAIRING")
        self.state["issues"].append(dict(self.state["issues"][0], id="I-8", round_ids=["R2"]))
        self.state["rounds"].append(dict(self.state["rounds"][0], id="R2", outcome="PENDING"))
        self.state["remaining"]["task_repair_rounds"] = 0
        self.state["cluster_rounds_used"]["end-flush"] = 2
        self.state["issues"][0]["round_ids"].append("R2")
        self.validate(previous)
        self.state["rounds"][1]["outcome"] = "FAIL"
        self.assertIn("REASSESSMENT_REQUIRED", self.validate(previous, 1))
        failed = deepcopy(self.state)
        self.state["rounds"][0]["outcome"] = "FAIL"
        move(self.state, "DECISION_REQUIRED")
        self.state["checkpoint"]["resume_state"] = "REPAIRING"
        self.assertIn("REASSESSMENT_REQUIRED", self.validate(previous, 1))
        self.state = failed
        move(self.state, "REASSESSMENT_REQUIRED")
        self.validate(previous)
        self.state["issues"].append(dict(self.state["issues"][0], id="I-9", cluster="other", round_ids=[]))
        self.validate()
        move(self.state, "REPAIRING")
        self.validate(code=1)

    def test_shared_budget_exhausted_with_fresh_cluster(self):
        self.contract["budget"]["task_repair_rounds"] = 1
        self.state["remaining"]["task_repair_rounds"] = 0
        self.state["issues"][0]["status"] = "CLOSED"
        self.state["issues"].append(dict(self.state["issues"][0], id="I-9", cluster="fresh", status="OPEN", round_ids=[]))
        self.assertIn("exhausted repair budget", self.validate(code=1))
        move(self.state, "REASSESSMENT_REQUIRED")
        self.validate()

    def test_session_resume_inherits_budget(self):
        previous = deepcopy(self.state)
        self.validate(previous)
        self.state.update(rounds=[], issues=[], cluster_rounds_used={})
        self.state["remaining"]["task_repair_rounds"] = 2
        self.assertIn("history truncated", self.validate(previous, 1))

    def test_new_evidence_reopens_with_same_budget(self):
        self.state["issues"][0]["status"] = "CLOSED"
        move(self.state, "ACCEPTED")
        old = deepcopy(self.state)
        self.state["issues"][0].update(status="OPEN", evidence="new input E4")
        move(self.state, "REVIEWING")
        self.validate(old)
        self.state["full_reviews_used"] += 1
        self.validate(old, 1)

    def test_required_hardware_and_bringup(self):
        self.state["stage"] = self.contract["stage"] = "S1"
        self.state["issues"][0].update(reason="length guard missing")
        move(self.state, "ACCEPTED")
        self.validate(code=1)
        self.state["issues"][0]["status"] = "CLOSED"
        self.contract["acceptance"][0]["condition"] = "required board probe"
        self.state["verification"][0].update(result="NOT RUN", evidence=None)
        self.assertIn("not PASS", self.validate(code=1))
        self.state["verification"][0].update(result="PASS", evidence="board log")
        self.state["issues"][0].update(classification="DECISION_REQUIRED", status="OPEN")
        self.validate(code=1)

    def test_no_guess_for_missing_root(self):
        self.state["issues"][0].pop("cluster")
        self.assertIn("confirm root cluster", self.validate(code=2))

    def test_approved_amendment_and_illegal_transition(self):
        old_contract, old = deepcopy(self.contract), deepcopy(self.state)
        self.contract["stop"] = "stop for missing equipment"
        self.validate(old, 1, old_contract)
        self.contract["amendments"] = [dict(version=2, reason="board unavailable", impact="pause", approval="owner #1")]
        self.contract["contract_version"] = self.state["contract_version"] = 2
        move(self.state, "BLOCKED")
        self.state["checkpoint"]["resume_state"] = old["state"]
        self.validate(old, old_contract=old_contract)
        move(self.state, "ACCEPTED")
        self.validate(code=1)

    def profile(self, role, keys):
        return dict(task_id="fixture", role=role, session="current", skills=[],
                    capabilities={k: dict(result="PASS", evidence="probe log") for k in keys.split()})

    def preflight(self, profile, *args, code=0):
        return self.cli("preflight.py", self.write("profile.json", profile), "--project", self.project, *args, code=code)

    def test_role_capabilities(self):
        for role, fields in (("Orchestrator", "workflow git domain coordination"),
                             ("Implementer", "contract domain standards tools"),
                             ("Reviewer", "contract scope independence budget"), ("Engineer / Owner", "authority acceptance")):
            with self.subTest(role=role):
                profile = self.profile(role, fields)
                self.preflight(profile)
                profile["capabilities"].pop(fields.split()[0])
                self.preflight(profile, code=1)

    def test_installed_missing_conflict_and_session_evidence(self):
        profile = self.profile("Reviewer", "contract scope independence budget")
        spec = dict(name=NAME, version="0.1.2", required_levels=["INSTALLED"], archive=str(self.archive),
                    sha256=hashlib.sha256(self.payload).hexdigest())
        profile["skills"] = [spec]
        self.assertIn("DISCOVERED NOT CONFIRMED", self.preflight(profile))
        spec["required_levels"].append("DISCOVERED")
        self.preflight(profile, code=1)
        spec["evidence"] = {"DISCOVERED": dict(result="PASS", version="0.1.2", path=str(self.package),
                                               session="current", reference="fixture session inventory")}
        self.preflight(profile)
        spec["evidence"]["DISCOVERED"]["session"] = "earlier"
        self.preflight(profile, code=1)
        other = self.root / "user"
        candidate = other / NAME
        candidate.mkdir(parents=True)
        current = (self.package / "SKILL.md").read_text(encoding="utf-8")
        (candidate / "SKILL.md").write_text(current.replace("0.1.2", "1.0.0"), encoding="utf-8")
        report = self.preflight(profile, "--visible-skills", other, code=1)
        self.assertIn("1.0.0", report)
        self.assertIn("conflicting", report)
        spec["name"] = "required-domain"
        self.assertIn("missing required Skill", self.preflight(profile, code=1))
