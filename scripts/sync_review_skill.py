"""Synchronize the review standard and templates. --check is read-only."""
import argparse
from pathlib import Path
import sys

if __package__:
    from .skill_dist_support import ROOT, safe_path
else:
    from skill_dist_support import ROOT, safe_path

SKILL = Path("skills/agent-code-review")
COPIES = {
    Path("standards/review") / name: SKILL / "references" / name
    for name in ("CODE_REVIEW_STANDARD.md", "EMBEDDED_REVIEW.md")
}
COPIES.update({Path("templates/review") / name: SKILL / "assets" / name
               for name in ("REVIEW.md", "review-report.md")})
COPIES[Path("LICENSE")] = SKILL / "LICENSE"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for origin, destination in COPIES.items():
        content = safe_path(ROOT / origin).read_bytes()
        path = safe_path(ROOT / destination)
        if path.is_file() and path.read_bytes() == content:
            continue
        if args.check:
            print(f"FAIL: missing or drifting copy: {destination}")
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    print(f"PASS: {len(COPIES)} review distribution copies")
    return 0


if __name__ == "__main__":
    sys.exit(main())
