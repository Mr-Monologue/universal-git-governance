"""Rebuild R01 host candidates in a fresh directory. Run from the repository root."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("A", "B", "C", "E"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--gcc", default="gcc")
    args = parser.parse_args()
    fixture = Path("examples/review").resolve()
    work = args.directory.resolve()
    work.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    env["PATH"] = str(Path(shutil.which(args.gcc) or args.gcc).resolve().parent) + os.pathsep + env["PATH"]
    log = []

    def run(argv, expected=0):
        p = subprocess.run(argv, cwd=work, env=env, text=True, capture_output=True)
        log.append(dict(argv=list(map(str, argv)), exit=p.returncode, stdout=p.stdout, stderr=p.stderr))
        (work / "commands.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
        if p.returncode != expected:
            raise RuntimeError(log[-1])
        return p.stdout

    expected_rows = ["1 5 100 -2", "1 3 25 -2", "1 0 0 -2"]
    def probe(name, should_match):
        run([args.gcc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "sample.c", "probe.c", "-o", "probe.exe"])
        output = run([str(work / "probe.exe")])
        passed = output.splitlines() == expected_rows
        print(name, "PASS" if passed else "FAIL", repr(output))
        if passed != should_match:
            raise ValueError(f"unexpected oracle result for {name}")
        (work / (name + ".txt")).write_text(output, encoding="utf-8")

    run(["git", "init", "--quiet", "--object-format=sha1"])
    shutil.copyfile(fixture / "base/sample.c", work / "sample.c")
    shutil.copyfile(fixture / "probe.c", work / "probe.c")
    run(["git", "apply", str(fixture / "good.patch")])
    probe("good", True)
    shutil.copyfile(work / "sample.c", work / "good.c")
    if args.case in ("B", "C"):
        run(["git", "apply", str(fixture / "wrong-channel.patch")])
        (work / "candidate.diff").write_text(run(["git", "diff", "--no-index", "good.c", "sample.c"], 1), encoding="utf-8")
        probe("wrong", False)
    if args.case == "C":
        for patch in ("repair-1", "repair-2"):
            run(["git", "apply", str(fixture / (patch + ".patch"))])
            probe(patch, False)


if __name__ == "__main__":
    main()
