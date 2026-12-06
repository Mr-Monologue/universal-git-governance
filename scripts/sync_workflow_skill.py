"""Generate portable copies of the W01 rule source and execution templates."""
import argparse
import sys

if __package__:
    from .skill_dist_support import ROOT, safe_path
else:
    from skill_dist_support import ROOT, safe_path

SKILL = "skills/engineering-workflow"
STANDARDS = ("ENGINEERING_WORKFLOW_STANDARD.md", "TASK_CONTRACT.md", "AGENT_ROLE_PROTOCOL.md",
             "CONVERGENCE_PROTOCOL.md", "ROLE_SKILL_DEPLOYMENT.md")
TEMPLATES = ("task-contract.md", "task-contract.json", "task-state.json", "backlog.md",
             "architecture-reassessment.md")


def copies(root):
    sources = {"LICENSE": "LICENSE"}
    sources.update({f"references/{n}": f"standards/workflow/{n}" for n in STANDARDS})
    sources.update({f"assets/{n}": f"templates/workflow/{n}" for n in TEMPLATES})
    handbook = "https://github.com/Mr-Monologue/universal-git-governance/blob/v3.1.0-rc.2/handbook/"
    for destination, origin in sources.items():
        content = safe_path(root / origin).read_bytes()
        for prefix, portable in (("../../templates/workflow/", "../assets/"),
                                 ("../../standards/workflow/", "../references/"), ("../../handbook/", handbook)):
            content = content.replace(("](" + prefix).encode(), ("](" + portable).encode())
        yield destination, content


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for destination, content in copies(ROOT):
        path = safe_path(ROOT / SKILL / destination)
        if path.is_file() and path.read_bytes() == content:
            continue
        if args.check:
            print("FAIL: distribution copy differs:", destination)
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    print("PASS: workflow references, templates and license synchronized")
    return 0


if __name__ == "__main__":
    sys.exit(main())
