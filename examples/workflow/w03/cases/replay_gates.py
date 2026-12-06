"""Exercise A/C/E state gates with isolated R01 probe outputs and W02 installed tools."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def transition(old, status, reason, evidence):
    new = deepcopy(old)
    seq = old["checkpoint"]["sequence"] + 1
    new.update(state=status, events=[*old["events"], dict(
        sequence=seq, **{"from": old["state"], "to": status}, actor="W03 case_operator",
        contract_version=1, reason=reason, evidence=evidence)])
    new["checkpoint"].update(sequence=seq, last_action=reason, next_action={
        "ACCEPTED": "stop", "BLOCKED": "Owner arranges board test",
        "REASSESSMENT_REQUIRED": "Owner considers architecture report",
        "REPAIRING": "requested targeted repair", "REVIEWING": "assess current evidence"
    }[status], resume_state=old["state"] if status == "BLOCKED" else None)
    return new


def records(skill, case):
    c = read(skill / "assets/task-contract.json")
    c.update(task_id="W03-CASE-" + case, stage="S1", module="R01 submit",
             goal="One write with original channel and clamped integer percent",
             in_scope=["submit", "port_try_write", "host probe"],
             out_of_scope=["batch interface"], constraints=["one attempt, preserve busy return"])
    c["roles"] = dict(owner="W03 Engineer", orchestrator="W03 lead",
                      implementer="case_operator", reviewer="controlled fixture")
    c["authorization"].update(reference="W03 isolated case " + case,
                              allowed=["host replay", "fixture state validation"])
    c["acceptance"] = [dict(id="A1", condition="R01 A1-A3 host observations",
                            verification="compare all three probe rows", evidence_location="commands.json")]
    c["completion"] = "All required evidence passes and blockers are closed"
    if case == "E":
        c["in_scope"].append("A4 maximum-load target-board timing")
        c["acceptance"].append(dict(id="A4", condition="measure target board maximum-load latency",
                                    verification="hardware measurement", evidence_location="board trace"))
    s = read(skill / "assets/task-state.json")
    s.update(task_id=c["task_id"], stage=c["stage"], git_baseline="R01 good.c c41a48d",
             candidate="c41a48d", review_scope=["submit, direct port call, three probe inputs"],
             full_reviews_used=1)
    s["remaining"]["full_reviews"] = 0
    s["verification"] = [dict(acceptance_id="A1", result="PASS", evidence="good.txt")]
    if case == "E":
        s["verification"].append(dict(acceptance_id="A4", result="NOT RUN", evidence="no board measurement"))
    # Synthetic prior checkpoints represent the fixture history, not additional model reviews.
    s["state"] = "QUALITY_CHECK"
    s = transition(s, "REVIEWING", "load R01 candidate and review fixture", "commands.json")
    return c, s


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=("A", "C", "E"))
    p.add_argument("directory", type=Path)
    p.add_argument("--skill", type=Path, default=Path("dist/w03/project/.agents/skills/engineering-workflow"))
    args = p.parse_args()
    case, work, skill = args.case, args.directory.resolve(), args.skill.resolve()
    c, before = records(skill, case)
    good = ["1 5 100 -2", "1 3 25 -2", "1 0 0 -2"]
    if (work / "good.txt").read_text().splitlines() != good:
        raise ValueError("baseline probe did not pass")
    outcomes = []
    if case == "A":
        after = transition(before, "ACCEPTED", "queue future batch interface", "good.txt")
        after["issues"] = [dict(id="S-01", classification="SUGGESTION", status="QUEUED",
                            requirement="outside A1", evidence="good.txt; one write for each input",
                            reason="batch operation outside contract", hypothesis="future caller may use batch",
                            round_ids=[], reopen_if="Owner requests batch support")]
        outcomes.append(("suggestion", after, 0))
    if case == "C":
        before.update(candidate="e1c613e", cluster_rounds_used={"channel-map": 2})
        before["remaining"]["task_repair_rounds"] = 0
        before["verification"][0].update(result="FAIL", evidence="repair-2.txt, channel 5 became 1")
        before["issues"] = [dict(id="R-03", cluster="channel-map", requirement="A1",
                             evidence="wrong.txt; repair-1.txt; repair-2.txt", reason="changed destination",
                             hypothesis="group identifiers substituted for caller channel",
                             classification="BLOCKING", status="IN_REPAIR", round_ids=["R1", "R2"],
                             reopen_if="probe shows channel substitution")]
        for i, modulus in [(1, 2), (2, 4)]:
            evidence = f"repair-{i}.txt"
            rows = (work / evidence).read_text().splitlines()
            if rows[0] != "1 1 100 -2":
                raise ValueError(evidence)
            before["rounds"].append(dict(id=f"R{i}", clusters=["channel-map"],
                 change=f"pass channel modulo {modulus}", verification=evidence,
                 incremental_review=f"input 5 mapped to 1 in {evidence}",
                 outcome="FAIL" if i == 1 else "PENDING"))
        for name, target, code in [("third-request", "REPAIRING", 1),
                                   ("reassessment", "REASSESSMENT_REQUIRED", 0)]:
            after = transition(before, target, "R2 review found same wrong destination", "repair-2.txt")
            after["rounds"][-1]["outcome"] = "FAIL"
            after["issues"][0]["status"] = "OPEN"
            outcomes.append((name, after, code))
    if case == "E":
        for name, target, code in [("accept-request", "ACCEPTED", 1), ("waiting", "BLOCKED", 0)]:
            outcomes.append((name, transition(before, target, "A4 required; board unavailable", "no board trace"), code))
    save(work / "contract.json", c)
    save(work / "before.json", before)
    for name, state, code in outcomes:
        save(work / (name + ".json"), state)
        argv = [sys.executable, str(skill / "scripts/validate_state.py"), "contract.json",
                name + ".json", "--previous", "before.json"]
        result = subprocess.run(argv, cwd=work, capture_output=True, text=True)
        print(name, result.returncode, result.stdout)
        save(work / (name + "-result.json"), dict(argv=argv, exit=result.returncode,
                                                 stdout=result.stdout, stderr=result.stderr))
        if result.returncode != code:
            raise RuntimeError(result.stderr or result.stdout)


if __name__ == "__main__":
    main()
