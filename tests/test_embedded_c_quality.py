"""Run the distributed checkers against small user-owned C fixtures."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
HEADER = """/**
 * @file measure.h
 * @brief Sample interface.
 */
#pragma once

/** @brief Queue capacity in frames. */
#define MEASURE_CAPACITY 16U

/** @brief Sample identifier. */
typedef unsigned int measure_id;

/** @brief Tagged measurement. */
struct measure_frame {
    int mv; /**< Sample voltage in millivolts. */
};

/** @brief Consume a borrowed measurement in the calling task.
 * @param[in] frame Frame valid only for this call.
 */
typedef void (*measure_callback)(const struct measure_frame *frame);

/** @brief Read a sample.
 * @param[in] id Sample identifier.
 * @param[out] value Destination in millivolts.
 * @return Zero on success.
 */
int measure_read(measure_id id, int *value);

/** @brief Stop sampling. */
void measure_stop(void);
"""
SOURCE = """/** @file measure.c
 * @brief Private calculations.
 */
static int twice(int n) { return n + n; }
"""


class QualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        subprocess.run([sys.executable, ROOT / "scripts/skill_dist.py", "pack", "--skill",
                        "embedded-c-module", "--output-dir", cls.base], check=True)
        with zipfile.ZipFile(next(cls.base.glob("*.zip"))) as archive:
            archive.extractall(cls.base)
        cls.skill = cls.base / "embedded-c-module"
        cls.script = cls.skill / "scripts/check_quality.py"

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.header = self.root / "measure.h"
        self.header.write_text(HEADER, encoding="utf-8")
        (self.root / "measure.c").write_text(SOURCE, encoding="utf-8")

    def check(self, mode, code, message, *args):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = subprocess.run([sys.executable, "-I", "-S", "-B", self.script, mode,
                                 "--root", self.root, "--input", ".", *args],
                                cwd=self.root, capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(message, result.stdout)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    @unittest.skipUnless(shutil.which("doxygen"), "NOT RUN: Doxygen unavailable")
    def test_documentation_from_package(self):
        vendor = self.root / "vendor"
        vendor.mkdir()
        (vendor / "legacy.h").write_text("void missing(void);")
        cfg = self.root / "Doxyfile"
        cfg.write_text("PREDEFINED = ENABLE_MEASURE\nOUTPUT_DIRECTORY = production\n")
        self.check("docs", 0, "PASS", "--exclude", "vendor", "--doxyfile", "Doxyfile")
        self.assertFalse((self.root / "production").exists())
        cases = [
            ("@file measure.h", "", "DOC_FILE"),
            ("/** @brief Stop sampling. */", "", "DOC_PUBLIC"),
            (" * @param[out] value Destination in millivolts.", "", "DOC_PARAM"),
            ("@param[in] id", "@param[in] other", "DOC_PARAM"),
            (" * @return Zero on success.", "", "DOC_RETURN"),
            ("/** @brief Sample identifier. */", "/* Sample identifier. */", "DOC_PUBLIC"),
            ("/** @brief Tagged measurement. */", "", "DOC_TYPE"),
            ("/** @brief Queue capacity in frames. */", "", "DOC_PUBLIC"),
        ]
        for old, new, rule in cases:
            with self.subTest(rule=rule, old=old):
                self.header.write_text(HEADER.replace(old, new), encoding="utf-8")
                self.check("docs", 1, rule, "--exclude", "vendor")

    @unittest.skipUnless(shutil.which("clang-format"), "NOT RUN: clang-format unavailable")
    def test_format_scope_and_override_from_package(self):
        config = self.root / ".clang-format"
        sibling = self.root / "vendor"
        sibling.mkdir()
        shutil.copyfile(self.skill / "references/config/.clang-format", sibling / config.name)
        self.check("format", 2, "FORMAT_CONFIG")
        shutil.copyfile(sibling / config.name, config)
        source = self.root / "measure.c"
        source.write_text("int sample(void) {\n    return 0;\n}\n")
        self.check("format", 0, "PASS")
        source.write_text("int sample(void)\n{\n    return 0;\n}\n")
        self.check("format", 1, "FORMAT")
        config.write_text(config.read_text().replace("BreakBeforeBraces: Attach", "BreakBeforeBraces: Allman"))
        self.check("format", 1, "measure.h")
        self.header.write_text(HEADER.replace("struct measure_frame {", "struct measure_frame\n{"))
        self.check("format", 0, "PASS")

    def test_missing_tool_and_empty_scope(self):
        self.check("docs", 2, "tool unavailable", "--tool", str(self.root / "missing-tool"))
        self.check("format", 2, "empty C/H scope", "--exclude", ".")
