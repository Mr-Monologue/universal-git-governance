"""Replay Git patches and their evidence. Semantic dispositions are authored expectations."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from scripts import skill_dist as dist
from scripts.skill_dist_support import ROOT, archive, package, validate_archive

FIXTURE = ROOT / "examples/review"
SKILL = "agent-code-review"
GOOD = ["1 5 100 -2", "1 3 25 -2", "1 0 0 -2"]


class ReviewCases(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="review-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.sample = self.root / "sample.c"
        self.git("init", "-q", "--object-format=sha1")
        self.git("config", "core.autocrlf", "false")
        shutil.copyfile(FIXTURE / "base/sample.c", self.sample)
        self.patch("good")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True).stdout

    def patch(self, name, reverse=False):
        path = FIXTURE / (name + ".patch")
        self.git("add", "--", "sample.c")
        direction = ["--reverse"] if reverse else []
        self.git("apply", "--check", *direction, str(path))
        self.git("apply", *direction, str(path))
        diff = self.git("diff", "--no-ext-diff", "--no-textconv", "--", "sample.c")
        self.assertIn(b"diff --git a/sample.c b/sample.c", diff)
        return diff.decode()

    def probe(self):
        exe = self.root / "probe.exe"
        subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", self.sample,
                        FIXTURE / "probe.c", "-o", exe], check=True, cwd=self.root)
        run = subprocess.run([exe], cwd=self.root, capture_output=True, check=True, timeout=5)
        return run.stdout.decode().splitlines()

    def test_01_no_finding(self):
        self.assertEqual(self.probe(), GOOD)

    def test_02_incomplete_requirement(self):
        self.patch("missing-clamp")
        self.assertEqual(self.probe(), ["1 5 150 -2", *GOOD[1:]])

    def test_03_interface_and_report_locator(self):
        self.patch("wrong-channel")
        self.assertEqual(self.probe(), ["1 0 100 -2", "1 0 25 -2", GOOD[2]])
        report = (FIXTURE / "sample-report.md").read_text(encoding="utf-8")
        for command in (("rev-parse", ":sample.c"), ("hash-object", "sample.c")):
            self.assertIn(self.git(*command).decode().strip(), report)
        finding = json.loads(report.split("```json\n", 1)[1].split("\n```", 1)[0])
        line = int(re.search(r"sample\.c:(\d+)", finding["location"])[1])
        self.assertIn("port_try_write(channel / 8u,", self.sample.read_text().splitlines()[line - 1])
        self.assertEqual((finding["id"], finding["requirement"], finding["round_ids"]), ("R-03", "A1", []))
        self.assertEqual(finding["evidence_status"], "VERIFIED")

    def test_04_nonblocking_comment(self):
        self.patch("wait")
        self.assertIn("without waiting", self.sample.read_text())
        self.assertEqual(self.probe(), ["2 5 100 0", "2 3 25 0", "2 0 0 0"])

    def test_05_host_compile_only(self):
        # A4 requires a physical measurement. This host fixture produces only API observations.
        self.assertEqual(self.probe(), GOOD)
        self.assertFalse((self.root / "board-timing.csv").exists())

    def test_06_future_generalization_outside_contract(self):
        self.assertEqual(self.probe(), GOOD)
        self.assertIn("int submit(unsigned channel, unsigned permille)", self.sample.read_text())

    def test_07_closed_issue_without_new_evidence(self):
        self.patch("wrong-channel")
        self.assertNotEqual(self.probe(), GOOD)
        self.patch("wrong-channel", reverse=True)
        self.assertEqual(self.probe(), GOOD)
        delta = self.patch("comment")
        changed = [line for line in delta.splitlines() if line.startswith(("+", "-"))
                   and not line.startswith(("+++", "---"))]
        self.assertTrue(changed and all(line[1:].startswith("/*") for line in changed))
        self.assertEqual(self.probe(), GOOD)

    def test_08_two_failed_repairs(self):
        self.patch("wrong-channel")
        for repair in ("repair-1", "repair-2"):
            with self.subTest(repair=repair):
                self.patch(repair)
                self.assertEqual(self.probe()[0], "1 1 100 -2")


class ReviewDistribution(unittest.TestCase):
    def test_independent_package_and_report(self):
        bundle = package(SKILL)
        contents = validate_archive(archive(bundle), SKILL)
        with tempfile.TemporaryDirectory(prefix="review-install-") as temp:
            target = Path(temp) / ".agents/skills"
            dist.manage("install", SKILL, target, True)
            dist.verify(SKILL, target)
            installed = target / SKILL
            for name, payload in contents.items():
                self.assertEqual((installed / name).read_bytes(), payload)
            entry = (installed / "SKILL.md").read_text(encoding="utf-8")
            for name in ("REVIEW", "RE_REVIEW", "EXPLAIN"):
                self.assertIn(f"**{name}**", entry)
            headings = r"^## ([A-G])\. (.+)$"
            template = contents["assets/review-report.md"].decode()
            example = (FIXTURE / "sample-report.md").read_text(encoding="utf-8")
            self.assertEqual(re.findall(headings, template, re.M), re.findall(headings, example, re.M))
            self.assertEqual(len(re.findall(headings, template, re.M)), 7)
