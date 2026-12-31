import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import execution_dashboard


class ExecutionDashboardTests(unittest.TestCase):
    def test_snapshot_exposes_planning_content_only(self):
        batch = Path("workspace/batches/20261231-douyin-hot-topic-03")
        self.assertTrue(batch.is_dir())
        with patch.object(execution_dashboard, "SPACE", Path("workspace")):
            data = execution_dashboard.snapshot(batch.name)
        video = next(x for x in data["videos"] if x["id"] == "video-01")
        content = {x["stage"]: x["content"] for x in video["stages"]}
        for stage in ("topic_evidence", "creative", "visual_study", "script", "preflight"):
            self.assertIsInstance(content[stage], dict)
            self.assertTrue(content[stage]["items"])
        for stage in ("audio_generate", "audio_review", "pilot", "render", "technical_qa", "package", "archive"):
            self.assertIsNone(content[stage])

    def test_batch_list_omits_scaffolds(self):
        with patch.object(execution_dashboard, "SPACE", Path("workspace")):
            rows = execution_dashboard.batch_list_snapshot()
        ids = {x["batch_id"] for x in rows}
        self.assertIn("20261231-douyin-hot-topic-03", ids)
        self.assertNotIn("current", ids)
        self.assertNotIn("batch", ids)

    def test_legacy_delivery_is_visible_as_video_entries(self):
        with patch.object(execution_dashboard, "SPACE", Path("workspace")):
            data = execution_dashboard.snapshot("20261230-multi-lecture-02")
        self.assertTrue(data["videos"])
        self.assertTrue(data["videos"][0]["deliverables"])

    def test_snapshot_exposes_model_decision_and_reference_breakdown(self):
        with patch.object(execution_dashboard, "SPACE", Path("workspace")):
            data = execution_dashboard.snapshot("20261231-douyin-hot-topic-03")
        video = next(x for x in data["videos"] if x["id"] == "video-01")
        plan = video["production_plan"]
        self.assertIn("信息图", plan["format"])
        self.assertIn("青禾", plan["format"])
        self.assertIn("LTX", plan["gpu_generation"])
        self.assertTrue(plan["analysis_trace"])
        self.assertTrue(plan["reference_breakdown"])

    def test_snapshot_marks_method_binding_and_downstream_gates(self):
        with patch.object(execution_dashboard, "SPACE", Path("workspace")):
            data = execution_dashboard.snapshot("20261231-douyin-hot-topic-03")
        video = next(x for x in data["videos"] if x["id"] == "video-01")
        self.assertTrue(video["production_plan"]["method_runtime_bound"])
        statuses = {x["stage"]: x["status"] for x in video["stages"]}
        self.assertEqual(statuses["render"], "pass")
        self.assertEqual(statuses["package"], "pass")
        self.assertEqual(statuses["archive"], "pass")


if __name__ == "__main__":
    unittest.main()
