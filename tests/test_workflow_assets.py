"""Structural smoke checks for the W01 documents and example data."""
import json
from pathlib import Path
import unittest

from scripts.validate_embedded_c import check_document

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates/workflow"
EXAMPLES = ROOT / "examples/workflow"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class WorkflowAssetsTests(unittest.TestCase):
    def test_links_and_fences(self):
        for directory in (ROOT / "standards/workflow", TEMPLATES, EXAMPLES):
            for path in directory.glob("*.md"):
                with self.subTest(path=path.name):
                    self.assertEqual(check_document(path, ROOT, path.read_text(encoding="utf-8")), [])

    def test_template_and_handover_refer_to_same_contract(self):
        contract = load(TEMPLATES / "task-contract.json")
        acceptance = {item["id"] for item in contract["acceptance"]}
        for path in (TEMPLATES / "task-state.json", EXAMPLES / "handover.json"):
            with self.subTest(path=path.name):
                state = load(path)
                for key in ("task_id", "contract_version", "stage"):
                    self.assertEqual(state[key], contract[key])
                self.assertEqual({v["acceptance_id"] for v in state["verification"]}, acceptance)
                self.assertEqual(len(state["rounds"]) + state["remaining"]["task_repair_rounds"],
                                 contract["budget"]["task_repair_rounds"])
                self.assertEqual(state["full_reviews_used"] + state["remaining"]["full_reviews"],
                                 contract["budget"]["full_reviews"])

    def test_eight_tabletop_cases_and_resume_checkpoint(self):
        cases = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        for index in range(1, 9):
            self.assertEqual(cases.count(f"| Case {index:02} "), 1)
        state = load(EXAMPLES / "handover.json")
        self.assertEqual(state["events"][-1]["to"], state["state"])
        self.assertEqual(state["events"][-1]["sequence"], state["checkpoint"]["sequence"])
        self.assertEqual(state["issues"][0]["round_ids"], [state["rounds"][0]["id"]])
