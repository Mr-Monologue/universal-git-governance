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
#include "measure.h"
/** @brief Double a sample count. */
static int twice(int n) { return n + n; }
/** @brief Read one sample into the caller buffer. */
int measure_read(measure_id id, int *value) {
    (void)id;
    *value = twice(1);
    return 0;
}
/** @brief Stop the sampler. */
void measure_stop(void) {}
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

    def check(self, mode, code, message, *args, timeout=None):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = subprocess.run([sys.executable, "-I", "-S", "-B", self.script, mode,
                                 "--root", self.root, "--input", ".", *args],
                                cwd=self.root, capture_output=True, encoding="utf-8", errors="replace",
                                timeout=timeout)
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
        self.header.write_text(HEADER, encoding="utf-8")

    @unittest.skipUnless(shutil.which("doxygen"), "NOT RUN: Doxygen unavailable")
    def test_function_definition_coverage_cases(self):
        source = self.root / "measure.c"
        generated = self.root / "generated"
        generated.mkdir()
        (generated / "vendor.c").write_text("void ignore_me(void) {}\n", encoding="utf-8")
        vendor = self.root / "vendor"
        vendor.mkdir()
        (vendor / "legacy.c").write_text("int undocumented(void) { return 0; }\n", encoding="utf-8")

        self.check("docs", 0, "coverage definitions=3 documented=3 missing=0 unclear=0",
                   "--exclude", "generated", "--exclude", "vendor")

        source.write_text(SOURCE.replace("/** @brief Read one sample into the caller buffer. */\n", ""),
                          encoding="utf-8")
        self.check("docs", 1, "measure_read DOC_DEF", "--exclude", "generated", "--exclude", "vendor")
        self.check("docs", 1, "measure.c", "--exclude", "generated", "--exclude", "vendor")
        self.check("docs", 1, "missing=1", "--exclude", "generated", "--exclude", "vendor")

        source.write_text(SOURCE.replace("/** @brief Double a sample count. */\n", "/* Double a sample count. */\n"),
                          encoding="utf-8")
        self.check("docs", 1, "twice DOC_DEF", "--exclude", "generated", "--exclude", "vendor")

        source.write_text(SOURCE + "\n#if 0\nint hidden(void) { return 1; }\n#endif\n", encoding="utf-8")
        self.check("docs", 0, "PASS", "--exclude", "generated", "--exclude", "vendor")

        source.write_text(SOURCE + "\n#ifdef ENABLE_MEASURE\n"
                          "/** @brief Feature helper. */\n"
                          "int feature_on(void) { return 0; }\n#endif\n", encoding="utf-8")
        cfg = self.root / "Doxyfile"
        cfg.write_text("PREDEFINED = ENABLE_MEASURE\n", encoding="utf-8")
        self.check("docs", 0, "definitions=4", "--exclude", "generated", "--exclude", "vendor",
                   "--doxyfile", "Doxyfile")
        source.write_text(SOURCE + "\n#ifdef ENABLE_MEASURE\nint feature_on(void) { return 0; }\n#endif\n",
                          encoding="utf-8")
        self.check("docs", 1, "feature_on DOC_DEF", "--exclude", "generated", "--exclude", "vendor",
                   "--doxyfile", "Doxyfile")

        source.write_text(SOURCE + "\n#if FEATURE_LEVEL > 1\nint complex_if(void) { return 0; }\n#endif\n",
                          encoding="utf-8")
        self.check("docs", 1, "DOC_COVERAGE", "--exclude", "generated", "--exclude", "vendor")

        header = HEADER + """
/** @brief Clamp a non-negative count.
 * @param[in] n Sample count.
 * @return Clamped count.
 */
static inline int measure_clamp(int n) { return n < 0 ? 0 : n; }
"""
        self.header.write_text(header, encoding="utf-8")
        source.write_text(SOURCE, encoding="utf-8")
        self.check("docs", 0, "definitions=4", "--exclude", "generated", "--exclude", "vendor")
        self.header.write_text(header.replace("/** @brief Clamp a non-negative count.\n * @param[in] n Sample count.\n * @return Clamped count.\n */\n", ""),
                               encoding="utf-8")
        self.check("docs", 1, "measure_clamp", "--exclude", "generated", "--exclude", "vendor")

    @unittest.skipUnless(shutil.which("doxygen"), "NOT RUN: Doxygen unavailable")
    def test_r2_definition_binding_and_coverage(self):
        source = self.root / "measure.c"
        header_file = "/** @file measure.h\n * @brief Sample interface.\n */\n"
        source_file = "/** @file measure.c\n * @brief Private calculations.\n */\n"

        source.write_text(source_file + "static int state; /**< @brief Current state. */\n"
                          "static void reset(void) {}\n", encoding="utf-8")
        self.check("docs", 1, "reset DOC_DEF")
        source.write_text(source_file + "/** @brief Enable flag. */\n#define FLAG 1\n"
                          "static void reset(void) {}\n", encoding="utf-8")
        self.check("docs", 1, "reset DOC_DEF")
        source.write_text(source_file + "#define FLAG 1 /**< @brief Enable flag. */\n"
                          "static void reset(void) {}\n", encoding="utf-8")
        self.check("docs", 1, "reset DOC_DEF")

        self.header.write_text(header_file + "/** @brief Read. */\nint read_value(int x);\n",
                               encoding="utf-8")
        source.write_text(source_file + "#include \"measure.h\"\n"
                          "/** @brief Read one value.\n * @param[in] x Input.\n * @return The value.\n */\n"
                          "int read_value(int x) { return x; }\n", encoding="utf-8")
        self.check("docs", 1, "DOC_PARAM")
        self.header.write_text(header_file + "/** @brief Read.\n * @param[in] x Input.\n"
                               " * @return The value.\n */\nint read_value(int x);\n", encoding="utf-8")
        source.write_text(source_file + "#include \"measure.h\"\n"
                          "/** @brief Read one value. */\nint read_value(int x) { return x; }\n",
                          encoding="utf-8")
        self.check("docs", 0, "PASS")

        self.header.write_text(header_file + "/** @brief Status. */\ntypedef int status_t;\n"
                               "/** @brief Callback.\n * @param[in] x Sample.\n * @return Status.\n */\n"
                               "typedef status_t (*callback_t)(int x);\n", encoding="utf-8")
        source.write_text(source_file + "/** @brief Keep a documented helper. */\n"
                          "static int helper(void) { return 0; }\n", encoding="utf-8")
        self.check("docs", 0, "PASS", timeout=3)
        self.header.write_text(header_file + "/** @brief Consume a borrowed sample.\n"
                               " * @param[in] sample Borrowed sample.\n */\n"
                               "typedef void (*measure_callback)(int sample);\n", encoding="utf-8")
        source.write_text(source_file + "/** @brief Run the callback. */\n"
                          "static void invoke(\n    void (*cb)(int),\n    int sample)\n{\n"
                          "    cb(sample);\n}\n", encoding="utf-8")
        self.check("docs", 0, "definitions=1", timeout=3)

        branch = (source_file + "#if !ENABLE\nstatic void reset(void) {}\n#else\n"
                  "/** @brief Reset the module. */\nstatic void reset(void) {}\n#endif\n")
        source.write_text(branch, encoding="utf-8")
        cfg = self.root / "Doxyfile"
        cfg.write_text("PREDEFINED = ENABLE=0\n", encoding="utf-8")
        self.check("docs", 1, "reset DOC_DEF", "--doxyfile", "Doxyfile")
        source.write_text(source_file + "#define ENABLE 0\n#if !ENABLE\nstatic void reset(void) {}\n#else\n"
                          "/** @brief Reset the module. */\nstatic void reset(void) {}\n#endif\n",
                          encoding="utf-8")
        self.check("docs", 1, "reset DOC_DEF")
        source.write_text(source_file + "#define ENABLE 0\n#ifdef ENABLE\n"
                          "/** @brief Reset the module. */\nstatic void reset(void) {}\n#endif\n",
                          encoding="utf-8")
        self.check("docs", 0, "PASS")

        source.write_text(source_file + "#define HANDLER(n) static void n(void) {}\nHANDLER(reset)\n",
                          encoding="utf-8")
        self.check("docs", 1, "DOC_COVERAGE")

        source.write_text(source_file + "/** @brief Return the module name. */\n"
                          "static const char *get_name(void) { return \"abc\"; }\n", encoding="utf-8")
        self.check("docs", 0, "definitions=1")
        source.write_text(source_file + "static const char *get_name(void) { return \"abc\"; }\n",
                          encoding="utf-8")
        self.check("docs", 1, "get_name DOC_DEF")

        self.header.write_text(HEADER, encoding="utf-8")
        source.write_text(source_file + "/** @brief Current state. */ static int state;\n"
                          "static void reset(void) {}\n", encoding="utf-8")
        self.check("docs", 1, "reset DOC_DEF")
        source.write_text(source_file + "/** @brief Reset the module. */ static void reset(void) {}\n",
                          encoding="utf-8")
        self.check("docs", 0, "definitions=1")
        self.header.write_text(header_file + "/** @brief Call function.\n"
                               " * @param[in] cb The callback.\n */\n"
                               "void invoke(void (*cb)(int sample));\n", encoding="utf-8")
        source.write_text(source_file + "/** @brief Keep a documented helper. */\n"
                          "static int helper(void) { return 0; }\n", encoding="utf-8")
        self.check("docs", 0, "PASS")
        self.header.write_text(header_file + "/** @brief Call function. */\n"
                               "void invoke(void (*cb)(int sample));\n", encoding="utf-8")
        self.check("docs", 1, "missing=['cb']")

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
