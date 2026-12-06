"""Inspect recorded role capabilities and visible packages. No installs or Git actions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import zipfile


ROLES = {
    "Orchestrator": ("workflow", "git", "domain", "coordination"),
    "Implementer": ("contract", "domain", "standards", "tools"),
    "Reviewer": ("contract", "scope", "independence", "budget"),
    "Engineer / Owner": ("authority", "acceptance"),
}
LEVELS = ("INSTALLED", "DISCOVERED", "INVOKED", "FUNCTIONALLY_VERIFIED")


def identity(path):
    # Read the simple block mapping used by Engineering System distribution metadata.
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None, None
    name = version = None
    metadata = False
    for line in lines[1:lines.index("---", 1)]:
        if line and not line[0].isspace():
            metadata = line.rstrip() == "metadata:"
        match = re.fullmatch(r"""name:\s*['"]?([a-z0-9-]+)['"]?\s*""", line)
        if match:
            name = match[1]
        if metadata:
            match = re.fullmatch(r"""  version:\s*['"]?(\d+\.\d+\.\d+)['"]?\s*""", line)
            if match:
                version = match[1]
    return name, version


def is_link(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def contents_match(directory, archive, digest):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        return False
    with zipfile.ZipFile(archive) as bundle:
        expected = {}
        for item in bundle.infolist():
            parts = item.filename.split("/")
            if item.is_dir():
                continue
            if parts[0] != directory.name or len(parts) < 2:
                return False
            key = "/".join(parts[1:])
            if key in expected:
                return False
            expected[key] = bundle.read(item)
    actual = {}
    pending = [directory]
    while pending:
        parent = pending.pop()
        if is_link(parent):
            return False
        for path in parent.iterdir():
            if is_link(path):
                return False
            if path.is_dir():
                pending.append(path)
            elif path.is_file():
                actual[path.relative_to(directory).as_posix()] = path.read_bytes()
            else:
                return False
    return expected == actual


def check(profile, project, extra):
    role = profile["role"]
    if role not in ROLES or not project.is_dir() or not profile["task_id"]:
        raise ValueError("unknown role, project or task")
    print("task", profile["task_id"], "role", role, "project", project, "cwd", Path.cwd())
    gaps = []
    capabilities = profile["capabilities"]
    for name in dict.fromkeys((*ROLES[role], *capabilities)):
        item = capabilities.get(name, {})
        if item.get("result") != "PASS" or not item.get("evidence"):
            if name in {"git", "domain"} and item.get("result") == "N/A" and item.get("reason"):
                continue
            gaps.append(f"capability {name}: supply relevant probe or evidence")
    roots = list(dict.fromkeys([project / ".agents" / "skills", *extra]))
    candidates = []
    for root in roots:
        print("scope", root)
        if root.is_dir():
            for entry in sorted(root.iterdir()):
                path = entry / "SKILL.md"
                if path.is_file():
                    name, version = identity(path)
                    candidates.append((name, version, entry))
    if not isinstance(profile["skills"], list):
        raise ValueError("skills must be an explicit list")
    for spec in profile["skills"]:
        name, version = spec["name"], spec["version"]
        matches = [(v, p) for n, v, p in candidates if n == name or p.name == name]
        for v, p in matches:
            print("candidate", name, v, p)
        if len(matches) != 1:
            gaps.append(f"{name}: conflicting visible instances" if matches else f"{name}: missing required Skill")
            continue
        found_version, directory = matches[0]
        if found_version != version or identity(directory / "SKILL.md")[0] != name:
            gaps.append(f"{name}: required identity/version {version}")
            continue
        levels = spec["required_levels"]
        if not isinstance(levels, list) or "INSTALLED" not in levels or set(levels) - set(LEVELS):
            raise ValueError("invalid required_levels")
        archive = spec.get("archive")
        verified = bool(archive and spec.get("sha256") and contents_match(
            directory, Path(archive), spec["sha256"]))
        for level in LEVELS:
            if level == "INSTALLED":
                result = verified
            else:
                record = spec.get("evidence", {}).get(level, {})
                result = (record.get("result") == "PASS" and record.get("reference")
                          and record.get("session") and record["session"] == profile.get("session")
                          and record.get("path") and Path(record["path"]).resolve() == directory.resolve()
                          and record.get("version") == version)
            print(name, level, ("PASS (recorded)" if result else "NOT CONFIRMED"))
            if level in levels and not result:
                gaps.append(f"{name}: verify {level} for this instance")
    for gap in gaps:
        print("GAP", gap)
    return not gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--visible-skills", action="append", default=[], type=Path,
                        help="explicit additional visible Skill root, including user scope")
    args = parser.parse_args()
    try:
        profile = json.loads(args.profile.read_text(encoding="utf-8-sig"))
        ready = check(profile, args.project.resolve(), [p.resolve() for p in args.visible_skills])
    except (KeyError, TypeError, AttributeError, OSError, ValueError, zipfile.BadZipFile) as error:
        print("NOT RUN: check profile, package or path:", error)
        return 2
    print("PASS: required capabilities accounted for" if ready else "FAIL: resolve gaps before dependent work")
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
