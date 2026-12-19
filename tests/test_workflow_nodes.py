"""N01 behavior checks: multi-node contracts, Commit First, and evidence binding."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "skills/engineering-workflow/scripts/validate_state.py"
RC4_VALIDATOR = ROOT / ".agents/skills/engineering-workflow/scripts/validate_state.py"
SYNC = ROOT / "scripts/sync_workflow_skill.py"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def move(state, target, reason="scenario action"):
    event = {"sequence": state["checkpoint"]["sequence"] + 1, "from": state["state"], "to": target,
             "actor": "fixture implementer", "reason": reason, "evidence": "fixture log",
             "contract_version": state["contract_version"]}
    state["events"].append(event)
    state["state"] = target
    state["checkpoint"]["sequence"] = event["sequence"]
    state["checkpoint"]["last_action"] = reason
    state["checkpoint"]["next_action"] = "continue"


def git(repo, *args, check=True):
    env = os.environ.copy()
    env.update(GIT_AUTHOR_NAME="N01 Fixture", GIT_AUTHOR_EMAIL="n01@example.invalid",
               GIT_COMMITTER_NAME="N01 Fixture", GIT_COMMITTER_EMAIL="n01@example.invalid")
    result = subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.name=N01 Fixture",
                             "-c", "user.email=n01@example.invalid", *args],
                            cwd=repo, capture_output=True, env=env)
    if check and result.returncode:
        raise AssertionError((args, result.stdout, result.stderr))
    return result.stdout.decode("utf-8", errors="replace").strip()


class WorkflowNodeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="m02-n01-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.contract = load(ROOT / "templates/workflow/task-contract.json")
        self.contract["authorization"].update(reference="fixture owner OK",
                                              allowed=["implementation", "stage", "commit"])
        self.state = load(ROOT / "templates/workflow/task-state.json")
        self.state["git_baseline"] = None
        self.state["review_scope"] = ["A1 evidence"]

    def write(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def run_validator(self, validator, contract, state, previous=None, code=0):
        args = [sys.executable, "-I", "-B", str(validator), str(self.write("contract.json", contract)),
                str(self.write("state.json", state))]
        if previous is not None:
            args.extend(["--previous", str(self.write("previous.json", previous))])
        result = subprocess.run(args, capture_output=True)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr, args))
        return (result.stdout + result.stderr).decode("utf-8", errors="replace")

    def start_repo(self):
        repo = self.root / "repo"
        repo.mkdir()
        git(repo, "init", "-b", "develop")
        (repo / "README.md").write_text("baseline\n", encoding="utf-8")
        git(repo, "add", "README.md")
        git(repo, "commit", "-m", "chore: baseline")
        baseline = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-b", "feature/nodes")
        return repo, baseline

    def commit_file(self, repo, name, content, message):
        path = repo / name
        path.write_text(content, encoding="utf-8")
        git(repo, "add", name)
        git(repo, "commit", "-m", message)
        return git(repo, "rev-parse", "HEAD")

    def multi_contract(self):
        contract = deepcopy(self.contract)
        contract["nodes"] = [
            {"id": "N01", "goal": "baseline API", "depends_on": [], "advance_when": "sources compile or failure recorded"},
            {"id": "N02", "goal": "host behavior", "depends_on": ["N01"], "advance_when": "A1 observed"},
        ]
        contract["review"] = {"level": "R0", "required": False,
                              "reason": "ordinary host-tested change with objective evidence"}
        return contract

    def progressing_state(self, baseline, candidate, node="N01"):
        state = deepcopy(self.state)
        state.update(git_baseline=baseline, candidate=candidate, current_node=node,
                     remaining={"full_reviews": 1, "task_repair_rounds": 2})
        state["nodes"] = [
            {"id": "N01", "status": "IN_PROGRESS" if node == "N01" else "COMPLETED",
             "candidate": candidate if node == "N01" else None, "evidence": None if node == "N01" else "N01 commit"},
            {"id": "N02", "status": "PENDING", "candidate": None, "evidence": None},
        ]
        if node == "N02":
            state["nodes"][0].update(status="COMPLETED", candidate=candidate, evidence="N01 sources")
            state["nodes"][1].update(status="IN_PROGRESS", candidate=candidate)
        return state

    def rc4_planned_records(self):
        contract = load(ROOT / "templates/workflow/task-contract.json")
        state = load(ROOT / "templates/workflow/task-state.json")
        self.assertNotIn("nodes", contract)
        self.assertNotIn("review", contract)
        self.assertNotIn("current_node", state)
        self.assertNotIn("commits", state)
        return contract, state

    def test_rc4_records_remain_valid_on_old_and_new_validators(self):
        contract, state = self.rc4_planned_records()
        if RC4_VALIDATOR.is_file():
            self.run_validator(RC4_VALIDATOR, contract, state)
        self.run_validator(VALIDATOR, contract, state)
        handover = load(ROOT / "examples/workflow/handover.json")
        example = deepcopy(contract)
        example["authorization"].update(reference="fixture owner OK", allowed=["implementation and test"])
        if RC4_VALIDATOR.is_file():
            self.run_validator(RC4_VALIDATOR, example, handover)
        self.run_validator(VALIDATOR, example, handover)

    def test_multi_node_feature_keeps_two_real_commits(self):
        repo, baseline = self.start_repo()
        first = self.commit_file(repo, "api.py", "def ready():\n    return True\n",
                                 "feat(api): add N01 skeleton")
        second = self.commit_file(repo, "host.py", "from api import ready\nprint(ready())\n",
                                  "feat(host): add N02 host check")
        self.assertNotEqual(first, second)
        self.assertEqual(git(repo, "rev-parse", "--abbrev-ref", "HEAD"), "feature/nodes")
        log = git(repo, "log", "--oneline", f"{baseline}..HEAD")
        self.assertEqual(len(log.splitlines()), 2)
        contract = self.multi_contract()
        state = self.progressing_state(baseline, first, "N01")
        move(state, "IMPLEMENTING", "start N01")
        state["commits"] = [{"sha": first, "node_id": "N01", "verification": "NOT RUN"}]
        state["verification"][0].update(result="NOT RUN", evidence=None)
        self.run_validator(VALIDATOR, contract, state)
        previous = deepcopy(state)
        state["commits"].append({"sha": second, "node_id": "N02", "verification": "PASS"})
        state["candidate"] = second
        state["current_node"] = "N02"
        state["nodes"][0].update(status="COMPLETED", candidate=first, evidence="N01 sources")
        state["nodes"][1].update(status="IN_PROGRESS", candidate=second)
        self.run_validator(VALIDATOR, contract, state, previous)

    def test_stage_commit_allowed_before_board_validation(self):
        repo, baseline = self.start_repo()
        sha = self.commit_file(repo, "board.c", "int main(void){return 0;}\n",
                               "feat(board): save pre-board sources")
        compile_failed = subprocess.run([sys.executable, "-c", "raise SystemExit('compile not available')"],
                                        capture_output=True)
        self.assertNotEqual(compile_failed.returncode, 0)
        contract = self.multi_contract()
        contract["acceptance"][0]["condition"] = "board probe required for acceptance"
        state = self.progressing_state(baseline, sha)
        move(state, "IMPLEMENTING", "saved sources before board access")
        state["commits"] = [{"sha": sha, "node_id": "N01", "verification": "NOT RUN"}]
        state["todos"] = ["board validation NOT RUN"]
        state["verification"][0].update(result="NOT RUN", evidence=None)
        output = self.run_validator(VALIDATOR, contract, state)
        self.assertIn("PASS", output)
        move(state, "FUNCTION_VALIDATION", "attempt acceptance without board")
        move(state, "QUALITY_CHECK", "quality recorded")
        move(state, "ACCEPTED", "must not accept before board evidence")
        state["review_disposition"] = {"status": "NOT_REQUIRED", "reason": "R0 host path unused; board missing"}
        state["nodes"][0].update(status="COMPLETED", evidence="saved sources")
        state["nodes"][1].update(status="COMPLETED", evidence="skipped board", candidate=sha)
        output = self.run_validator(VALIDATOR, contract, state, code=1)
        self.assertIn("not PASS", output)

    def test_required_fail_or_not_run_blocks_acceptance(self):
        repo, baseline = self.start_repo()
        sha = self.commit_file(repo, "app.py", "print('fail')\n", "feat(app): save failing candidate")
        contract = self.multi_contract()
        state = self.progressing_state(baseline, sha, "N02")
        state["commits"] = [{"sha": sha, "node_id": "N02", "verification": "FAIL"}]
        move(state, "IMPLEMENTING")
        move(state, "FUNCTION_VALIDATION")
        state["verification"][0].update(result="FAIL", evidence="host output mismatch", revision=sha)
        output = self.run_validator(VALIDATOR, contract, state)
        self.assertIn("FUNCTION_VALIDATION", output)
        previous = deepcopy(state)
        move(state, "QUALITY_CHECK")
        self.run_validator(VALIDATOR, contract, state, previous)
        move(state, "ACCEPTED")
        state["review_disposition"] = {"status": "NOT_REQUIRED", "reason": "R0"}
        state["nodes"][0].update(status="COMPLETED", evidence="N01")
        state["nodes"][1].update(status="COMPLETED", evidence="failed host run")
        output = self.run_validator(VALIDATOR, contract, state, code=1)
        self.assertIn("not PASS", output)
        state["verification"][0].update(result="NOT RUN", evidence=None)
        output = self.run_validator(VALIDATOR, contract, state, code=1)
        self.assertIn("not PASS", output)

    def test_known_cause_failure_repairs_without_review(self):
        contract = self.multi_contract()
        repo, baseline = self.start_repo()
        sha = self.commit_file(repo, "app.py", "print(0)\n", "feat(app): wrong output")
        state = self.progressing_state(baseline, sha, "N02")
        move(state, "IMPLEMENTING")
        move(state, "FUNCTION_VALIDATION")
        state["verification"][0].update(result="FAIL", evidence="expected 3 got 0", revision=sha)
        state["issues"] = [{
            "id": "I-1", "classification": "BLOCKING", "status": "OPEN", "requirement": "A1",
            "evidence": "expected 3 got 0", "reason": "count returns 0", "hypothesis": "missing increment",
            "cluster": "count-loop", "round_ids": [], "reopen_if": "same path fails again"
        }]
        self.run_validator(VALIDATOR, contract, state)
        previous = deepcopy(state)
        move(state, "REPAIRING", "direct repair of known count loop")
        state["issues"][0].update(status="IN_REPAIR", round_ids=["R1"])
        state["rounds"] = [{"id": "R1", "clusters": ["count-loop"], "change": "increment per record",
                            "verification": "pending", "incremental_review": "not required for R0",
                            "outcome": "PENDING"}]
        state["cluster_rounds_used"] = {"count-loop": 1}
        state["remaining"]["task_repair_rounds"] = 1
        output = self.run_validator(VALIDATOR, contract, state, previous)
        self.assertIn("REPAIRING", output)
        self.assertNotIn("REVIEWING", [event["to"] for event in state["events"]])

    def test_resume_restores_node_candidate_and_budget(self):
        repo, baseline = self.start_repo()
        first = self.commit_file(repo, "api.py", "VALUE=1\n", "feat(api): N01")
        contract = self.multi_contract()
        state = self.progressing_state(baseline, first, "N01")
        move(state, "IMPLEMENTING")
        state["commits"] = [{"sha": first, "node_id": "N01", "verification": "NOT RUN"}]
        state["todos"] = ["N02 host test"]
        self.run_validator(VALIDATOR, contract, state)
        snapshot = deepcopy(state)
        resumed = load(self.write("resume-state.json", snapshot))
        self.assertEqual(resumed["current_node"], "N01")
        self.assertEqual(resumed["candidate"], first)
        self.assertEqual(resumed["remaining"], {"full_reviews": 1, "task_repair_rounds": 2})
        self.run_validator(VALIDATOR, contract, resumed, snapshot)
        broken = deepcopy(resumed)
        broken["remaining"]["task_repair_rounds"] = 2
        broken["rounds"] = []
        # Budget restore after a charged round is rejected by history compare.
        charged = deepcopy(resumed)
        move(charged, "FUNCTION_VALIDATION")
        charged["issues"] = [{
            "id": "I-1", "classification": "BLOCKING", "status": "IN_REPAIR", "requirement": "A1",
            "evidence": "fail", "reason": "fail", "hypothesis": "loop", "cluster": "count-loop",
            "round_ids": ["R1"], "reopen_if": "repeat"
        }]
        charged["rounds"] = [{"id": "R1", "clusters": ["count-loop"], "change": "patch",
                              "verification": "pending", "incremental_review": "pending", "outcome": "PENDING"}]
        charged["cluster_rounds_used"] = {"count-loop": 1}
        charged["remaining"]["task_repair_rounds"] = 1
        move(charged, "REPAIRING")
        self.run_validator(VALIDATOR, contract, charged, resumed)
        reset = deepcopy(charged)
        reset["rounds"] = []
        reset["issues"][0]["round_ids"] = []
        reset["cluster_rounds_used"] = {}
        reset["remaining"]["task_repair_rounds"] = 2
        self.run_validator(VALIDATOR, contract, reset, charged, code=1)

    def test_candidate_change_invalidates_old_pass_evidence(self):
        repo, baseline = self.start_repo()
        first = self.commit_file(repo, "app.py", "print(3)\n", "feat(app): passing candidate")
        second = self.commit_file(repo, "app.py", "print(4)\n", "fix(app): changed candidate")
        contract = self.multi_contract()
        state = self.progressing_state(baseline, first, "N02")
        move(state, "IMPLEMENTING")
        move(state, "FUNCTION_VALIDATION")
        state["commits"] = [{"sha": first, "node_id": "N02", "verification": "PASS"}]
        state["verification"][0].update(result="PASS", evidence="printed 3", revision=first)
        self.run_validator(VALIDATOR, contract, state)
        previous = deepcopy(state)
        state["candidate"] = second
        state["commits"].append({"sha": second, "node_id": "N02", "verification": "NOT RUN"})
        output = self.run_validator(VALIDATOR, contract, state, previous, code=1)
        self.assertIn("stale verification", output)
        state["verification"][0].update(result="NOT RUN", evidence=None, revision=None)
        self.run_validator(VALIDATOR, contract, state, previous)
        reused = deepcopy(previous)
        reused["candidate"] = second
        reused["commits"].append({"sha": second, "node_id": "N02", "verification": "PASS"})
        reused["verification"][0]["reuse"] = {
            "from_revision": first, "candidate": second,
            "basis": "comment-only change; tested sources unchanged"
        }
        self.run_validator(VALIDATOR, contract, reused, previous)

    def test_reuse_identity_covers_reassessment_cases(self):
        repo, baseline = self.start_repo()
        first = self.commit_file(repo, "app.py", "print(3)\n", "feat(app): print 3")
        second = self.commit_file(repo, "app.py", "print(3) # output\n", "docs(app): annotate output")
        third = self.commit_file(repo, "app.py", "print(4) # output\n", "feat(app): print 4")
        contract = self.multi_contract()
        state_a = self.progressing_state(baseline, first, "N02")
        move(state_a, "IMPLEMENTING")
        move(state_a, "FUNCTION_VALIDATION")
        state_a["commits"] = [{"sha": first, "node_id": "N02", "verification": "PASS"}]
        state_a["verification"][0].update(result="PASS", evidence="printed 3", revision=first)
        with self.subTest(case="direct-pass"):
            self.run_validator(VALIDATOR, contract, state_a)

        state_b = deepcopy(state_a)
        state_b["candidate"] = second
        state_b["commits"].append({"sha": second, "node_id": "N02", "verification": "PASS"})
        state_b["verification"][0]["reuse"] = {
            "from_revision": first, "candidate": second,
            "basis": "A to B comment only; tested sources unchanged"
        }
        with self.subTest(case="explicit-a-to-b"):
            self.run_validator(VALIDATOR, contract, state_b, state_a)

        for label_name, target in (("missing", None), ("empty", ""), ("invalid", "HEAD")):
            broken = deepcopy(state_b)
            if target is None:
                broken["verification"][0]["reuse"].pop("candidate")
            else:
                broken["verification"][0]["reuse"]["candidate"] = target
            with self.subTest(case="missing-empty-or-invalid-target", target=label_name):
                output = self.run_validator(VALIDATOR, contract, broken, state_a, code=1)
                self.assertIn("incomplete evidence reuse", output)

        stale_target = deepcopy(state_b)
        stale_target["candidate"] = third
        stale_target["commits"].append({"sha": third, "node_id": "N02", "verification": "NOT RUN"})
        with self.subTest(case="target-b-mismatches-d"):
            output = self.run_validator(VALIDATOR, contract, stale_target, state_b, code=1)
            self.assertIn("reuse candidate mismatch", output)

        carried = deepcopy(state_b)
        carried["candidate"] = third
        carried["commits"].append({"sha": third, "node_id": "N02", "verification": "NOT RUN"})
        carried["verification"][0]["reuse"].pop("candidate")
        with self.subTest(case="unconfirmed-b-to-d-old-reuse"):
            output = self.run_validator(VALIDATOR, contract, carried, state_b, code=1)
            self.assertTrue("incomplete evidence reuse" in output or "stale verification" in output, output)

        verified_d = deepcopy(state_b)
        verified_d["candidate"] = third
        verified_d["commits"].append({"sha": third, "node_id": "N02", "verification": "PASS"})
        verified_d["verification"][0].pop("reuse")
        verified_d["verification"][0].update(result="PASS", evidence="printed 4", revision=third)
        with self.subTest(case="d-new-validation"):
            self.run_validator(VALIDATOR, contract, verified_d, state_b)

        with self.subTest(case="rc4-compatibility"):
            rc4_contract, rc4_state = self.rc4_planned_records()
            self.run_validator(VALIDATOR, rc4_contract, rc4_state)
            handover = load(ROOT / "examples/workflow/handover.json")
            example = deepcopy(rc4_contract)
            example["authorization"].update(reference="fixture owner OK", allowed=["implementation and test"])
            self.run_validator(VALIDATOR, example, handover)
            direct_only = deepcopy(state_a)
            self.assertNotIn("reuse", direct_only["verification"][0])
            self.run_validator(VALIDATOR, contract, direct_only)

        m02_16 = deepcopy(state_a)
        previous = deepcopy(state_a)
        m02_16["candidate"] = third
        m02_16["commits"].append({"sha": third, "node_id": "N02", "verification": "NOT RUN"})
        with self.subTest(case="original-m02-16"):
            output = self.run_validator(VALIDATOR, contract, m02_16, previous, code=1)
            self.assertIn("stale verification", output)

        source_mismatch = deepcopy(state_b)
        source_mismatch["verification"][0]["reuse"]["from_revision"] = second
        with self.subTest(case="source-mismatch"):
            output = self.run_validator(VALIDATOR, contract, source_mismatch, state_a, code=1)
            self.assertTrue("recorded verification revision" in output or "prior revision" in output, output)

        missing_basis = deepcopy(state_b)
        missing_basis["verification"][0]["reuse"]["basis"] = ""
        with self.subTest(case="missing-basis"):
            output = self.run_validator(VALIDATOR, contract, missing_basis, state_a, code=1)
            self.assertIn("incomplete evidence reuse", output)

    def test_r0_closes_without_independent_review(self):
        repo, baseline = self.start_repo()
        sha = self.commit_file(repo, "app.py", "print(3)\n", "feat(app): host verified")
        contract = self.multi_contract()
        state = self.progressing_state(baseline, sha, "N02")
        state["commits"] = [{"sha": sha, "node_id": "N02", "verification": "PASS"}]
        state["nodes"][0].update(status="COMPLETED", candidate=sha, evidence="N01")
        state["nodes"][1].update(status="COMPLETED", candidate=sha, evidence="host PASS")
        state["verification"][0].update(result="PASS", evidence="printed 3", revision=sha)
        move(state, "IMPLEMENTING")
        move(state, "FUNCTION_VALIDATION")
        move(state, "QUALITY_CHECK")
        previous = deepcopy(state)
        move(state, "ACCEPTED", "R0 close with complete evidence")
        state["review_disposition"] = {"status": "NOT_REQUIRED",
                                       "reason": "ordinary host-tested change with objective evidence"}
        output = self.run_validator(VALIDATOR, contract, state, previous)
        self.assertIn("stop", output)
        fake = deepcopy(state)
        fake["review_disposition"] = {"status": "PASS", "reason": "fabricated review"}
        self.run_validator(VALIDATOR, contract, fake, previous, code=1)
        legacy = deepcopy(self.contract)
        legacy_state = deepcopy(state)
        self.run_validator(VALIDATOR, legacy, legacy_state, code=1)

    def test_required_review_not_run_blocks_acceptance(self):
        repo, baseline = self.start_repo()
        sha = self.commit_file(repo, "app.py", "print(3)\n", "feat(app): needs review")
        contract = deepcopy(self.contract)
        contract["review"] = {"level": "R2", "required": True, "reason": "interface change"}
        state = deepcopy(self.state)
        state.update(git_baseline=baseline, candidate=sha, review_scope=["A1"])
        state["verification"][0].update(result="PASS", evidence="printed 3", revision=sha)
        move(state, "IMPLEMENTING")
        move(state, "FUNCTION_VALIDATION")
        move(state, "QUALITY_CHECK")
        move(state, "REVIEWING")
        state["review_disposition"] = {"status": "NOT_RUN", "reason": "reviewer unavailable"}
        move(state, "ACCEPTED")
        self.run_validator(VALIDATOR, contract, state, code=1)

    def test_sync_and_diff_check_are_clean(self):
        sync = subprocess.run([sys.executable, "-B", str(SYNC), "--check"], cwd=ROOT, capture_output=True)
        self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
        diff = subprocess.run(["git", "-c", "safe.directory=*", "diff", "--check"], cwd=ROOT, capture_output=True)
        self.assertEqual(diff.returncode, 0, diff.stdout + diff.stderr)


if __name__ == "__main__":
    unittest.main()
