"""Replay M02 against the candidate package. Only temporary repositories, no network or board."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from scripts import skill_dist_support as dist


def run(*args, cwd, expected=0):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=60)
    if result.returncode != expected:
        raise RuntimeError((args, result.returncode, result.stdout, result.stderr))
    return result.stdout.strip()


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def exercise(root):
    repo = root / "work"
    repo.mkdir()
    remote = root / "mirror.git"
    branch = "feature/count"
    package = dist.archive(dist.package("engineering-workflow"))
    dist.validate_archive(package, "engineering-workflow")
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        z.extractall(root / "skills")
    skill = root / "skills/engineering-workflow"
    print("Workflow ZIP", hashlib.sha256(package).hexdigest())
    contract, state = [json.loads((skill / f"assets/task-{kind}.json").read_text(encoding="utf8"))
                       for kind in ("contract", "state")]
    contract.update(nodes=[dict(id="api", goal="count lines"), dict(id="cli", goal="host probe", depends_on=["api"])],
                    review=dict(level="R0", reason="host probe and compiler diagnostics"),
                    required_artifacts=["counter.hex"], completion="host probe + clean build + artifact",
                    stop="stop at local feature delivery")
    contract["authorization"].update(reference="temporary fixture", allowed=["implement", "stage", "commit"])
    contract["acceptance"][0].update(condition="count two records", verification="host executable exit 0")
    contract["acceptance"].append(dict(id="A2", condition="warnings clean", verification="gcc -Werror",
                                       evidence_location="build result"))
    state["verification"].append(dict(acceptance_id="A2", result="NOT RUN", evidence=None))
    state.update(current_node="api", commits=[], nodes=[dict(id="api", status="IN_PROGRESS"),
                                                      dict(id="cli", status="PENDING")])
    c, now, prev = [root / (x + ".json") for x in ("contract", "state", "previous")]
    c.write_text(json.dumps(contract), encoding="utf8")

    def validate(code=0, *extra):
        now.write_text(json.dumps(state), encoding="utf8")
        history = ["--previous", prev] if prev.exists() else []
        output = run(sys.executable, "-I", "-B", skill / "scripts/validate_state.py",
                     c, now, *history, *extra, cwd=root, expected=code)
        print(state["state"], state["candidate"], output.splitlines()[-1])
        if not code:
            shutil.copyfile(now, prev)
        return output

    def move(target):
        seq = len(state["events"]) + 1
        state["events"].append({"from": state["state"], "to": target, "sequence": seq,
                                "actor": "fixture", "contract_version": 1, "reason": "count probe",
                                "evidence": state["candidate"]})
        state["checkpoint"].update(sequence=seq, last_action=target, next_action="stop" if target == "ACCEPTED" else "check")
        state["state"] = target

    def git(*args, expected=0):
        return run("git", "-c", "user.name=Fixture", "-c", "user.email=m02@example.invalid",
                   "-c", "protocol.allow=never", "-c", "protocol.file.allow=always",
                   *args, cwd=repo, expected=expected)

    def commit(body, message):
        (repo / "counter.c").write_text(body, encoding="utf8")
        git("add", "--", "counter.c")
        git("diff", "--cached", "--check")
        git("commit", "-m", message)
        sha = git("rev-parse", "HEAD")
        state.update(candidate=sha)
        state["commits"].append(dict(sha=sha, node_id=state["current_node"]))
        return sha

    git("init", "-b", "develop")
    git("commit", "--allow-empty", "-m", "test: 初始化隔离仓库")
    base = state["git_baseline"] = git("rev-parse", "HEAD")
    git("init", "--bare", str(remote))
    git("remote", "add", "origin", str(remote))
    git("push", "origin", "develop")
    git("switch", "-c", branch)
    api = "int count(const char *s){int n=0; for(;*s;s++) n+=(*s=='\\n'); return n;}\n"
    main = 'int main(void){return count("a\\nb") == 2 ? 0 : 1;}\n'
    cc = ["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror"]
    build = root / "out"
    build.mkdir()
    exe = build / "host.exe"
    first = commit(api, "feat(count): 保存计数接口")
    move("IMPLEMENTING")
    run(*cc, "-c", "counter.c", "-o", build / "counter.o", cwd=repo)
    state["nodes"][0].update(status="COMPLETED", candidate=first, evidence="gcc -c")
    state["nodes"][1].update(status="IN_PROGRESS")
    state.update(current_node="cli", todos=["run host probe"])
    validate()
    broken = commit(api + main, "test(count): 保存可复现的末行失败")
    move("FUNCTION_VALIDATION")
    run(*cc, "counter.c", "-o", exe, cwd=repo)
    run(exe, cwd=build, expected=1)
    v, quality = state["verification"]
    v.update(revision=broken, result="FAIL", evidence="host exit 1")
    quality.update(revision=broken, result="PASS", evidence="gcc -Werror")
    state["issues"] = [dict(id="F", classification="BLOCKING", status="OPEN", requirement="A1",
                            evidence="host exit 1", hypothesis="missing final line", reason="wrong count",
                            cluster="tail", round_ids=[], reopen_if="host mismatch")]
    validate()
    move("REPAIRING")
    state["issues"][0].update(status="IN_REPAIR", round_ids=["R1"])
    state["remaining"]["task_repair_rounds"] -= 1
    state["cluster_rounds_used"]["tail"] = 1
    fixed_api = """int count(const char *s) {
    int n = 0;
    for (; *s; ++s) {
        if (*s == '\\n' || s[1] == 0) ++n;
    }
    return n;
}
"""
    fixed = commit(fixed_api + main, "fix(count): 计入无换行末行")
    state["rounds"].append(dict(id="R1", clusters=["tail"], baseline=broken, change=fixed,
                                verification="pending", incremental_review="pending", outcome="PENDING"))
    check("stale verification" in validate(1), "old PASS unexpectedly usable")
    for item in state["verification"]:
        item.update(result="NOT RUN", revision=fixed, evidence=None)
    validate()
    move("FUNCTION_VALIDATION")
    check(not git("status", "--porcelain") and git("rev-parse", "HEAD") == fixed, "source drift")
    run(*cc, "counter.c", "-o", exe, cwd=repo)
    run(exe, cwd=build)
    v.update(result="PASS", evidence="host exit 0")
    state["rounds"][0].update(outcome="PASS", verification=v["evidence"], incremental_review="R0 probe repeated")
    state["issues"][0]["status"] = "CLOSED"
    state["nodes"][1].update(status="COMPLETED", candidate=fixed, evidence=v["evidence"])
    state["todos"] = []
    validate()
    move("QUALITY_CHECK")
    run(*cc, "-c", "counter.c", "-o", build / "counter.o", cwd=repo)
    run("objcopy", "-O", "ihex", "counter.o", "counter.hex", cwd=build)
    digest = hashlib.sha256((build / "counter.hex").read_bytes()).hexdigest()
    artifact = dict(branch=git("branch", "--show-current"), revision=fixed, path="counter.hex",
                    toolchain=run("gcc", "--version", cwd=repo).splitlines()[0], configuration="host object",
                    command=" ".join(cc) + " -c counter.c -o ../out/counter.o && cd ../out && objcopy -O ihex counter.o counter.hex",
                    source_matches_commit=True, build="PASS", evidence="gcc and objcopy exit 0", sha256=digest)
    state.update(artifacts=[artifact], review_disposition=dict(status="NOT_REQUIRED", reason="R0 host only"))
    print("HEX", digest)
    validate(0, "--artifact-root", build)
    move("ACCEPTED")
    check("not PASS" in validate(1), "required check skipped")
    # Negative control, separate from the measured compiler result.
    quality.update(result="FAIL", evidence="injected quality failure")
    check("not PASS" in validate(1), "mandatory quality failure accepted")
    quality.update(result="PASS", evidence="gcc -Werror exit 0")
    artifact["source_matches_commit"] = False
    check("rebuild" in validate(1, "--artifact-root", build), "missing provenance accepted")
    artifact["source_matches_commit"] = True
    check("next: stop" in validate(0, "--artifact-root", build), "missing stop")
    check("REVIEWING" not in [e["to"] for e in state["events"]], "unexpected review")
    check(git("rev-parse", "develop") == base, "premature integration")
    # Separate fixture-only integration authorization, never a real project remote.
    git("push", "origin", branch)
    check(git("ls-remote", "origin", "refs/heads/" + branch).split()[0] == fixed, "feature missing")
    check(git("ls-remote", "origin", "refs/heads/develop").split()[0] == base, "develop moved too soon")
    print("feature only", fixed, "develop", base)
    git("switch", "develop")
    git("merge", "--squash", branch)
    git("commit", "-m", "feat(count): 集成已验证夹具")
    git("push", "origin", "develop")
    integrated = git("ls-remote", "origin", "refs/heads/develop").split()[0]
    check(git("rev-parse", integrated + "^{tree}") == git("rev-parse", fixed + "^{tree}"), "tree mismatch")
    check(git("rev-parse", branch + "^") == broken and git("rev-parse", broken + "^") == first, "history lost")
    print("integrated", integrated, "tree", git("rev-parse", fixed + "^{tree}"))
    git("switch", "-c", "feature/next", integrated)
    check(git("rev-parse", "HEAD") == integrated and git("branch", "--show-current") == "feature/next",
          "wrong source on task switch")
    print("PASS: feature/next based on verified develop", integrated)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="m02-") as work:
        exercise(Path(work))
