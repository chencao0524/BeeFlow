import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from lecture_plan_check import check


def valid_plan():
    return {
        "groups": ["第一句。", "第二句。"],
        "sections": [{"first": 0, "last": 1}],
        "pages": [{"n": 1, "role": "open", "heading": "课程导入", "first": 0, "last": 1, "builds": [{"at": 0}]}],
        "shots": [
            {"index": 0, "page": 1, "start": 0.0, "end": 1.0, "spoken": "第一句。"},
            {"index": 1, "page": 1, "start": 1.0, "end": 2.0, "spoken": "第二句。"}
        ]
    }


class LecturePlanCheckTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check(valid_plan()), [])

    def test_page_gap(self):
        plan = valid_plan()
        plan["pages"][0]["last"] = 0
        self.assertTrue(any("pages" in x for x in check(plan)))

    def test_build_outside_page(self):
        plan = valid_plan()
        plan["pages"][0]["builds"][0]["at"] = 2
        self.assertTrue(any("builds" in x for x in check(plan)))

    def test_shot_index_gap(self):
        plan = valid_plan()
        plan["shots"][1]["index"] = 0
        self.assertTrue(any("index" in x for x in check(plan)))

    def test_shot_text_must_match_group(self):
        plan = valid_plan()
        plan["shots"][1]["spoken"] = "改过的第二句。"
        self.assertTrue(any("spoken" in x for x in check(plan)))
